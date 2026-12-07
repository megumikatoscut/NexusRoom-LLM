"""Qwen3.5 XML tool calls at the OpenAI Chat Completions boundary."""
import json
import re
from uuid import uuid4

from jsonschema import Draft202012Validator


TOOL = re.compile(r"<tool_call>\s*<function=([A-Za-z0-9_.:-]+)>(.*?)</function>\s*</tool_call>", re.DOTALL)
PARAMETER = re.compile(r"<parameter=([A-Za-z0-9_.:-]+)>\r?\n?(.*?)\r?\n?</parameter>", re.DOTALL)
CONTROL = ("<tool_call>", "<think>", "</think>", "<|im_end|>", "<|endoftext|>")


def visible_text(raw, final):
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).lstrip()
    if text.startswith("</think>"):
        text = text[len("</think>"):].lstrip()
    for marker in CONTROL:
        if marker in text:
            text = text.split(marker, 1)[0]
    if final:
        return text.rstrip()
    for size in range(1, min(len(text), max(map(len, CONTROL))) + 1):
        if any(marker.startswith(text[-size:]) for marker in CONTROL):
            return text[:-size]
    return text.rstrip()


def parse_completion(raw, tools):
    text = visible_text(raw, True)
    schemas = {tool["function"]["name"]: tool["function"]["parameters"] for tool in tools}
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)
    calls = []
    for match in TOOL.finditer(cleaned):
        name, body = match.groups()
        if name not in schemas:
            raise ValueError(f"Model requested an unregistered {name} tool")
        args = {}
        schema = schemas[name]
        fields = schema.get("properties", {})
        for key, value in PARAMETER.findall(body):
            if key in args:
                raise ValueError("Repeated model tool parameter")
            if fields.get(key, {}).get("type") == "string":
                args[key] = value
            else:
                try:
                    args[key] = json.loads(value)
                except json.JSONDecodeError:
                    args[key] = value
        if PARAMETER.sub("", body).strip():
            raise ValueError("Malformed Qwen tool arguments")
        errors = list(Draft202012Validator(schema).iter_errors(args))
        if errors:
            raise ValueError(f"Invalid {name} tool arguments: {errors[0].message[:140]}")
        calls.append({"id": "call_" + uuid4().hex, "type": "function",
                      "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}})
    if "<tool_call>" in TOOL.sub("", cleaned):
        raise ValueError("Incomplete Qwen tool call")
    return text, calls


def tool_retry_instruction(expected_tool, error):
    if not isinstance(error, ValueError):
        return None
    if str(error) == "Incomplete Qwen tool call":
        if expected_tool:
            return ("Your previous function call was incomplete. Return one complete call to "
                    f"{expected_tool} using its registered schema and include every required parameter.")
        return ("Your previous function call was incomplete. Make one more attempt and return a complete "
                "function call with every argument and all closing tokens. Use the registered tool schema. "
                "If you cannot complete the task, explain that clearly.")
    if expected_tool and str(error).startswith("Model requested an unregistered "):
        return ("The previous function name was not registered for this step. Call exactly "
                f"{expected_tool} using its registered schema. Do not call any other function.")
    return None


def registered_tool_call(name, arguments, tools):
    schemas = {tool["function"]["name"]: tool["function"]["parameters"]
               for tool in tools if isinstance(tool, dict)
               and isinstance(tool.get("function"), dict)
               and isinstance(tool["function"].get("name"), str)
               and isinstance(tool["function"].get("parameters"), dict)}
    if name not in schemas:
        raise ValueError(f"Model requested an unregistered {name} tool")
    if not isinstance(arguments, dict):
        raise ValueError("Tool call arguments must be a JSON object")
    errors = list(Draft202012Validator(schemas[name]).iter_errors(arguments))
    if errors:
        raise ValueError(f"Invalid {name} tool arguments: {errors[0].message[:140]}")
    return {"id": "call_" + uuid4().hex, "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)}}


def native_tool_call(call):
    function = call["function"]
    arguments = function.get("arguments", {})
    if isinstance(arguments, str):
        arguments = json.loads(arguments)
    if not isinstance(arguments, dict):
        raise ValueError("Tool call arguments must be a JSON object")
    return {"type": "function", "id": call.get("id"),
            "function": {"name": function["name"], "arguments": arguments}}
