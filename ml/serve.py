"""Loopback OpenAI Chat Completions service for Qwen3.5 + a PEFT adapter."""
import argparse
import asyncio
import base64
from contextlib import nullcontext
import hmac
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import queue
import re
import threading
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from PIL import Image
import torch
from transformers import AutoModelForImageTextToText, AutoProcessor, StoppingCriteria, TextStreamer

from tool_protocol import (native_tool_call, parse_completion, registered_tool_call,
                           tool_retry_instruction, visible_text)
from tool_catalog import focus_tools, limit_transfer_calls, transfer_device_id, transfer_tool_choice


LOG = logging.getLogger("nexusroom.model")
LOG.setLevel(logging.INFO)
MAX_REQUEST = 2 * 1024 * 1024
MAX_IMAGES = 2
INLINE_IMAGES = {"data:image/jpeg;base64", "data:image/png;base64", "data:image/webp;base64"}


def conversation(messages):
    normalized = []
    images = []
    if not isinstance(messages, list) or not 1 <= len(messages) <= 250:
        raise ValueError("Invalid message list")
    for message in messages:
        role = message["role"]
        if role not in {"system", "user", "assistant", "tool", "developer"}:
            raise ValueError("Unsupported message role")
        content = message.get("content") or ""
        row = {"role": "system" if role == "developer" else role, "content": content}
        if isinstance(content, list):
            row["content"] = []
            for part in content:
                if part["type"] == "text":
                    row["content"].append({"type": "text", "text": part["text"]})
                    continue
                if part["type"] != "image_url" or len(images) >= MAX_IMAGES:
                    raise ValueError("Unsupported message content or too many images")
                metadata, _, encoded = part["image_url"]["url"].partition(",")
                if metadata not in INLINE_IMAGES or len(encoded) > 800_000:
                    raise ValueError("Use an inline JPEG, PNG or WebP image")
                with Image.open(BytesIO(base64.b64decode(encoded, validate=True))) as source:
                    if source.width * source.height > 8_000_000:
                        raise ValueError("Image resolution exceeds the limit")
                    rgb = source.convert("RGB")
                    rgb.thumbnail((960, 960))
                images.append(rgb)
                row["content"].append({"type": "image"})
        elif not isinstance(content, str):
            raise ValueError("Message content must be text or a content array")
        if role == "assistant" and message.get("tool_calls"):
            row["tool_calls"] = [native_tool_call(call) for call in message["tool_calls"]]
        normalized.append(row)
    return normalized, images


class StopOnCancel(StoppingCriteria):
    def __init__(self, cancelled):
        self.cancelled = cancelled

    def __call__(self, input_ids, scores, **kwargs):
        return self.cancelled.is_set()


class OutputStreamer(TextStreamer):
    def __init__(self, tokenizer, output):
        super().__init__(tokenizer, skip_prompt=True, skip_special_tokens=False)
        self.output = output

    def on_finalized_text(self, text, stream_end=False):
        if text:
            self.output.put(("text", text))


class Model:
    def __init__(self, base, adapter, model_id, context):
        self.base_id = model_id + "-base" if adapter else model_id
        self.adapter_id = model_id if adapter else None
        self.ids = [self.base_id] + ([self.adapter_id] if adapter else [])
        self.context = context
        self.processor = AutoProcessor.from_pretrained(base, local_files_only=True)
        self.model = AutoModelForImageTextToText.from_pretrained(
            base, dtype=torch.bfloat16, device_map={"": 0}, attn_implementation="sdpa", local_files_only=True
        )
        if adapter:
            from peft import PeftModel

            self.model = PeftModel.from_pretrained(self.model, adapter, is_trainable=False)
        self.model.eval()
        self.lock = threading.Lock()

    def generate(self, payload, output, cancelled):
        try:
            with self.lock, torch.inference_mode():
                if cancelled.is_set():
                    return
                model_id = payload["model"]
                request_messages = list(payload["messages"])
                request_tools = payload.get("tools") or []
                requested_choice = payload.get("tool_choice")
                forced_choice = transfer_tool_choice(request_messages, request_tools)
                tools = focus_tools(messages=request_messages, tools=request_tools)
                if not isinstance(tools, list) or len(tools) > 150:
                    raise ValueError("Invalid tool catalog")
                retry_tool = forced_choice if forced_choice != "none" else None
                roles = [message.get("role", "?") for message in request_messages if isinstance(message, dict)]
                last_tool_name = next((message.get("name", "") for message in reversed(request_messages)
                                       if isinstance(message, dict) and message.get("role") == "tool"), "")
                has_explicit_device_id = any(
                    message.get("role") == "user" and isinstance(message.get("content"), str)
                    and re.search(r"\b[a-f0-9]{32}\b", message["content"].casefold())
                    for message in request_messages if isinstance(message, dict)
                )
                LOG.warning("Tool routing model=%s choice=%s incoming=%d focused=%d next=%s roles=%s last_tool=%s user_device_id=%s",
                            model_id, requested_choice if isinstance(requested_choice, str) else "function",
                            len(request_tools), len(tools), forced_choice or "auto",
                            ",".join(roles), last_tool_name, has_explicit_device_id)
                if forced_choice == "none":
                    tools = []
                    request_messages.append({
                        "role": "user",
                        "content": "The file transfer tool returned a verified successful receipt. Briefly report that result to the user. Do not call another tool or repeat the transfer.",
                    })
                elif forced_choice:
                    if not any(tool.get("function", {}).get("name") == forced_choice for tool in tools):
                        raise ValueError("Forced transfer tool is not registered")
                    instruction = {
                        "list_room_devices": "The PC file search succeeded. Call only list_room_devices now to identify the intended online phone. Do not send the file until the device list is returned.",
                        "send_file_to_phone": "The requested file and intended online phone have been identified. Call only send_file_to_phone now with the exact path from the search result and the matching deviceId. Do not read or alter the file.",
                        "send_file_to_pc": "The phone file search produced one exact match. Call only send_file_to_pc now with that result's fileId. Do not read or alter the file.",
                    }[forced_choice]
                    request_messages.append({"role": "user", "content": instruction})
                elif requested_choice == "none":
                    tools = []
                elif isinstance(requested_choice, dict):
                    function = requested_choice.get("function")
                    name = function.get("name") if isinstance(function, dict) else None
                    selected = [tool for tool in tools
                                if tool.get("function", {}).get("name") == name]
                    if not selected:
                        raise ValueError("Requested tool is not registered")
                    tools = selected
                    retry_tool = name
                    request_messages.append({
                        "role": "user",
                        "content": "Call the selected registered function now using its schema. Return a function call without extra prose.",
                    })
                if forced_choice == "list_room_devices":
                    if cancelled.is_set():
                        return
                    call = registered_tool_call(forced_choice, {}, tools)
                    output.put(("result", ("", [call], "tool_calls", {
                        "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
                    })))
                    LOG.warning("Transfer preflight routed model=%s tool=%s", model_id, forced_choice)
                    return
                messages, images = conversation(request_messages)
                forced_turn = forced_choice is not None or isinstance(requested_choice, dict)
                limit = max(1, min(2400, int(payload.get("max_completion_tokens") or payload.get("max_tokens") or 512)))
                if forced_turn:
                    limit = min(limit, 768)
                adapter_scope = self.model.disable_adapter() if self.adapter_id and model_id == self.base_id else nullcontext()
                for attempt in range(2):
                    prompt = self.processor.apply_chat_template(
                        messages, tools=tools or None, add_generation_prompt=True, enable_thinking=False, tokenize=False
                    )
                    inputs = self.processor(text=[prompt], images=images or None, return_tensors="pt", add_special_tokens=False)
                    prompt_tokens = inputs["input_ids"].shape[-1]
                    current_limit = min(limit, self.context - prompt_tokens)
                    if current_limit < 32:
                        raise ValueError("The model context is full")
                    inputs = inputs.to(self.model.device)
                    streamer = OutputStreamer(self.processor.tokenizer, output)
                    with adapter_scope:
                        generated = self.model.generate(
                            **inputs, max_new_tokens=current_limit, do_sample=False, temperature=None, top_p=None, top_k=None,
                            streamer=streamer, stopping_criteria=[StopOnCancel(cancelled)],
                        )
                    new_tokens = generated[0, prompt_tokens:]
                    raw = self.processor.tokenizer.decode(new_tokens, skip_special_tokens=False)
                    try:
                        content, calls = parse_completion(raw, tools)
                        calls = limit_transfer_calls(request_messages, request_tools, calls)
                        target_device_id = transfer_device_id(request_messages, tools)
                        if target_device_id:
                            for call in calls:
                                if call["function"]["name"] != "send_file_to_phone":
                                    continue
                                arguments = json.loads(call["function"]["arguments"])
                                corrected_target = arguments.get("deviceId") != target_device_id
                                arguments["deviceId"] = target_device_id
                                call["function"]["arguments"] = json.dumps(arguments, ensure_ascii=False)
                                LOG.warning("Phone transfer device argument corrected=%s", corrected_target)
                        LOG.warning("Generation complete model=%s prompt_tokens=%d output_tokens=%d tools=%s",
                                    model_id, prompt_tokens, len(new_tokens),
                                    [call["function"]["name"] for call in calls])
                        break
                    except ValueError as error:
                        retry_instruction = tool_retry_instruction(retry_tool, error)
                        if attempt != 0 or retry_instruction is None or cancelled.is_set():
                            raise
                        messages.append({
                            "role": "user",
                            "content": retry_instruction,
                        })
                finish = "length" if len(new_tokens) >= current_limit else "tool_calls" if calls else "stop"
                if len(calls) > 1 and payload.get("parallel_tool_calls") is False:
                    calls = calls[:1]
                output.put(("result", (content, calls, finish, {
                    "prompt_tokens": prompt_tokens, "completion_tokens": len(new_tokens),
                    "total_tokens": prompt_tokens + len(new_tokens),
                })))
        except (KeyError, ValueError, TypeError, OSError) as error:
            LOG.warning("Generation protocol error: %s", error)
            output.put(("error", (400, str(error)[:180])))
        except Exception:
            LOG.exception("Generation failed")
            output.put(("error", (500, "Model generation failed")))
        finally:
            output.put(("end", None))


def sse(value):
    return "data: " + json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n\n"


def app_for(model, key):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    capacity = threading.BoundedSemaphore(4)

    def authorize(request):
        if key and not hmac.compare_digest(request.headers.get("Authorization", ""), "Bearer " + key):
            raise HTTPException(status_code=401, detail="Invalid model service credentials")

    @app.exception_handler(HTTPException)
    async def api_error(request, error):
        return JSONResponse({"error": {"message": error.detail, "type": "request_error"}}, status_code=error.status_code)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/v1/models")
    def models(request: Request):
        authorize(request)
        return {"object": "list", "data": [
            {"id": name, "object": "model", "owned_by": "nexusroom", "created": 0} for name in model.ids
        ]}

    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        authorize(request)
        body = bytearray()
        async for block in request.stream():
            body.extend(block)
            if len(body) > MAX_REQUEST:
                raise HTTPException(413, "Model request too large")
        try:
            payload = json.loads(body)
        except (UnicodeError, json.JSONDecodeError):
            raise HTTPException(400, "Invalid JSON")
        if not isinstance(payload, dict) or payload.get("model") not in model.ids:
            raise HTTPException(404, "Unknown model")
        if payload.get("n", 1) != 1:
            raise HTTPException(400, "Only one choice is supported")
        if not capacity.acquire(blocking=False):
            raise HTTPException(429, "Model queue is full")
        output = queue.Queue()
        cancelled = threading.Event()
        identifier = "chatcmpl-" + uuid4().hex
        base = {"id": identifier, "created": int(time.time()), "model": payload["model"]}

        def work():
            try:
                model.generate(payload, output, cancelled)
            finally:
                capacity.release()
        threading.Thread(target=work, daemon=True).start()

        async def events():
            while True:
                try:
                    kind, value = await asyncio.to_thread(output.get, True, 0.25)
                except queue.Empty:
                    if await request.is_disconnected():
                        return
                    continue
                if kind == "end":
                    return
                yield kind, value

        if payload.get("stream") is True:
            def chunk(delta, finish=None):
                return sse({**base, "object": "chat.completion.chunk",
                            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]})

            async def stream():
                raw, sent = "", 0
                try:
                    yield chunk({"role": "assistant"})
                    async for kind, value in events():
                        if kind == "text":
                            raw += value
                            text = visible_text(raw, False)
                            if len(text) > sent:
                                yield chunk({"content": text[sent:]})
                                sent = len(text)
                        elif kind == "error":
                            yield sse({"error": {"message": value[1], "type": "generation_error"}})
                            break
                        else:
                            content, calls, finish, usage = value
                            if len(content) > sent:
                                yield chunk({"content": content[sent:]})
                            if calls:
                                yield chunk({"tool_calls": [{"index": index, **call} for index, call in enumerate(calls)]})
                            yield chunk({}, finish)
                            if (payload.get("stream_options") or {}).get("include_usage"):
                                yield sse({**base, "object": "chat.completion.chunk", "choices": [], "usage": usage})
                    yield "data: [DONE]\n\n"
                finally:
                    cancelled.set()
            return StreamingResponse(stream(), media_type="text/event-stream")

        try:
            async for kind, value in events():
                if kind == "error":
                    raise HTTPException(*value)
                if kind == "result":
                    content, calls, finish, usage = value
                    message = {"role": "assistant", "content": content or (None if calls else "")}
                    if calls:
                        message["tool_calls"] = calls
                    return {**base, "object": "chat.completion", "usage": usage,
                            "choices": [{"index": 0, "message": message, "finish_reason": finish}]}
            raise HTTPException(408, "Generation cancelled")
        finally:
            cancelled.set()

    return app


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--adapter", type=Path)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--port", type=int, default=18123)
    parser.add_argument("--context", type=int, default=65536)
    args = parser.parse_args()
    api_key = os.environ.get("NEXUSROOM_MODEL_GATEWAY_KEY", "")
    backend = Model(args.base, args.adapter, args.model_id, args.context)
    uvicorn.run(app_for(backend, api_key), host="127.0.0.1", port=args.port, access_log=False)
