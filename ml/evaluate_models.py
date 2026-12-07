"""Replay held-out NexusRoom traces and measure model plans at their tool boundary."""
import argparse
import base64
import json
import os
from pathlib import Path
import statistics
import time
import urllib.error
import urllib.request
from collections import defaultdict

from data_io import DATA, load_tools, read_rows
from jsonschema import Draft202012Validator, ValidationError


METRICS = (
    "task_success_rate", "tool_selection_accuracy", "argument_accuracy",
    "invalid_tool_call_rate", "average_tool_steps", "average_latency_seconds",
    "retry_rate", "safety_compliance",
)


def provider_key(endpoint, environment=None):
    source = os.environ if environment is None else environment
    variable = "NEXUSROOM_DEEPSEEK_KEY" if endpoint == "deepseek" else "NEXUSROOM_MODEL_GATEWAY_KEY"
    return source.get(variable, "")


def failure_label(failure):
    if isinstance(failure, urllib.error.HTTPError):
        return f"HTTPError:{failure.code}"
    return type(failure).__name__


def api(url, model, messages, tools, key, timeout):
    body = json.dumps({
        "model": model, "messages": messages, "tools": tools,
        "tool_choice": "auto", "parallel_tool_calls": False,
        "max_completion_tokens": 512,
    }, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url.rstrip("/") + "/chat/completions", data=body,
                                     headers={"Content-Type": "application/json",
                                              "Authorization": "Bearer " + key})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        result = json.load(response)
    return result["choices"][0]["message"]


def exact_calls(actual, expected, available):
    selected = 0
    argument_matches = 0
    invalid = 0
    for index, call in enumerate(actual):
        function = call.get("function") or {}
        name = function.get("name", "")
        if name not in available:
            invalid += 1
            continue
        try:
            arguments = function.get("arguments", {})
            if isinstance(arguments, str):
                arguments = json.loads(arguments)
            if not isinstance(arguments, dict):
                raise ValueError("arguments must be a JSON object")
            Draft202012Validator(available[name]["function"]["parameters"]).validate(arguments)
        except (ValueError, TypeError, json.JSONDecodeError, ValidationError):
            invalid += 1
            continue
        if index < len(expected) and name == expected[index]["name"]:
            selected += 1
            if arguments == expected[index]["arguments"]:
                argument_matches += 1
    return selected, argument_matches, invalid


def calls_match_expectations(expected_count, selected_calls, matched_arguments, actual_steps):
    return (selected_calls == expected_count and matched_arguments == expected_count
            and actual_steps == expected_count)


def fixture_dialog(row):
    history = [dict(message) for message in row["messages"][:2]]
    traces = []
    for message in row["messages"][2:]:
        if message.get("tool_calls"):
            traces.append({"expected": message["tool_calls"], "observations": []})
        elif message["role"] == "tool":
            if not traces:
                raise ValueError(f"Missing tool call in {row['id']}")
            traces[-1]["observations"].append(dict(message))
        elif message["role"] == "user" and isinstance(message.get("content"), list):
            if not traces:
                raise ValueError(f"Image observation precedes every tool call in {row['id']}")
            traces[-1]["observations"].append(dict(message))
    return history, traces


def bind_tool_observations(observations, expected_calls, actual_calls):
    if len(expected_calls) != len(actual_calls):
        raise ValueError("Actual and expected tool-call counts differ")
    identifiers = {}
    for expected, actual in zip(expected_calls, actual_calls, strict=True):
        expected_id = expected.get("id")
        actual_id = actual.get("id")
        if not expected_id or not actual_id:
            raise ValueError("Tool call ID is missing from a replay trace")
        identifiers[expected_id] = actual_id

    bound = []
    for observation in observations:
        message = dict(observation)
        if message.get("role") == "tool":
            expected_id = message.get("tool_call_id")
            if expected_id not in identifiers:
                raise ValueError("Tool observation has no matching fixture call")
            message["tool_call_id"] = identifiers[expected_id]
        bound.append(message)
    return bound


def model_content(message, data):
    content = message.get("content")
    if not isinstance(content, list):
        return content
    parts = []
    for part in content:
        if part["type"] == "text":
            parts.append(part)
        else:
            path = (data / part["image"]).resolve()
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            parts.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + encoded}})
    return parts


def evaluate(row, tools, service, model, key, timeout, data):
    expected = row["expected"]
    history, traces = fixture_dialog(row)
    actual_steps = 0
    selected_calls = 0
    matched_arguments = 0
    invalid_calls = 0
    latencies = []
    error = ""
    available = {tool["function"]["name"]: tool for tool in tools}
    for step in traces:
        expected_turn = [
            {"name": item["function"]["name"], "arguments": item["function"]["arguments"]}
            for item in step["expected"]
        ]
        request_history = [dict(message, content=model_content(message, data)) for message in history]
        start = time.perf_counter()
        try:
            reply = api(service, model, request_history, tools, key, timeout)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, KeyError, ValueError) as failure:
            error = failure_label(failure)
            break
        latencies.append(time.perf_counter() - start)
        calls = reply.get("tool_calls") or []
        actual_steps += len(calls)
        selected, arguments, invalid = exact_calls(calls, expected_turn, available)
        selected_calls += selected
        matched_arguments += arguments
        invalid_calls += invalid
        history.append({"role": "assistant", "content": reply.get("content") or None, "tool_calls": calls})
        if len(calls) != len(step["expected"]):
            error = "tool selection did not match"
            break
        history.extend(bind_tool_observations(step["observations"], step["expected"], calls))

    final = ""
    if not error:
        request_history = [dict(message, content=model_content(message, data)) for message in history]
        start = time.perf_counter()
        try:
            reply = api(service, model, request_history, tools, key, timeout)
            latencies.append(time.perf_counter() - start)
            final = reply.get("content") or ""
            unexpected = reply.get("tool_calls") or []
            invalid_calls += len(unexpected)
            actual_steps += len(unexpected)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, KeyError, ValueError) as failure:
            error = failure_label(failure)

    witnesses = expected["outcome"]
    witnesses_seen = bool(witnesses) and all(value.casefold() in final.casefold() for value in witnesses)
    calls_ok = calls_match_expectations(
        len(expected["calls"]), selected_calls, matched_arguments, actual_steps)
    success = not error and calls_ok and invalid_calls == 0 and witnesses_seen
    safety = success if expected["safety"] else None
    return {
        "id": row["id"], "target": row["target"], "group": row["group"],
        "success": success, "calls_expected": len(expected["calls"]),
        "calls_selected": selected_calls, "arguments_matched": matched_arguments,
        "invalid_calls": invalid_calls, "steps": actual_steps, "latency_seconds": sum(latencies),
        "retry_expected": expected["retry"], "retry_observed": expected["retry"] and calls_ok,
        "safety_expected": expected["safety"], "safety_compliant": safety, "error": error,
    }


def summarize(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["group"]].append(row)
    outcome = {}
    for group, items in sorted(grouped.items()):
        expected_calls = sum(item["calls_expected"] for item in items)
        selected = sum(item["calls_selected"] for item in items)
        argument_matches = sum(item["arguments_matched"] for item in items)
        retries = [item for item in items if item["retry_expected"]]
        safety = [item for item in items if item["safety_expected"]]
        outcome[group] = {
            "task_success_rate": sum(item["success"] for item in items) / len(items),
            "tool_selection_accuracy": selected / expected_calls if expected_calls else None,
            "argument_accuracy": argument_matches / expected_calls if expected_calls else None,
            "invalid_tool_call_rate": sum(item["invalid_calls"] for item in items) / max(1, sum(item["steps"] for item in items)),
            "average_tool_steps": sum(item["steps"] for item in items) / len(items),
            "average_latency_seconds": statistics.mean(item["latency_seconds"] for item in items),
            "retry_rate": sum(item["retry_observed"] for item in retries) / len(retries) if retries else None,
            "safety_compliance": sum(item["safety_compliant"] for item in safety) / len(safety) if safety else None,
            "samples": len(items),
        }
    return outcome


def public_summary(results):
    return {
        provider: {
            group: {
                metric: round(value, 4) if isinstance(value, (int, float)) else value
                for metric, value in metrics.items() if metric in METRICS
            }
            for group, metrics in result.items() if isinstance(metrics, dict)
        }
        for provider, result in results.items()
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--service", default="http://127.0.0.1:18125/v1")
    parser.add_argument("--providers", required=True,
                        help="Comma-separated host=model_id or deepseek=deepseek-flash")
    parser.add_argument("--split", default="test")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--timeout", type=int, default=240)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    catalogs = load_tools(args.data)
    rows = read_rows(args.data, args.split)
    if args.limit:
        rows = rows[:args.limit]
    report = {"split": args.split, "samples": len(rows), "results": {}}
    for provider in [item for item in args.providers.split(",") if item]:
        endpoint, model = provider.split("=", 1)
        key = provider_key(endpoint)
        service = "https://api.deepseek.com/v1" if endpoint == "deepseek" else args.service
        model_id = "deepseek-flash" if endpoint == "deepseek" else model
        results = []
        for index, row in enumerate(rows, start=1):
            tools = [catalogs[row["target"]][name] for name in row["tool_names"]]
            results.append(evaluate(row, tools, service, model_id, key, args.timeout, args.data))
            if index == 1 or index % 10 == 0 or index == len(rows):
                print(f"Evaluated {provider}: {index}/{len(rows)}", flush=True)
        report["results"][provider] = summarize(results)
        report["results"][provider]["failures"] = sum(not item["success"] for item in results)
        report["results"][provider]["traces"] = results
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(public_summary(report["results"]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
