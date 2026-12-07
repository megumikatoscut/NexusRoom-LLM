"""Convert canonical NexusRoom traces to LLaMA-Factory's ShareGPT format."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from data_io import DATA, load_tools, read_rows, save_json, tools_for


def convert(row, data, specs):
    turns = []
    images = []
    for message in row["messages"][1:]:
        role = message["role"]
        content = message["content"]
        if role == "assistant" and message.get("tool_calls"):
            turns.append({"from": "function_call", "value": json.dumps(
                [call["function"] for call in message["tool_calls"]], ensure_ascii=False)})
        elif role == "user" and isinstance(content, list):
            # ShareGPT requires alternating assistant/user roles. The Android
            # screenshot attachment and its tool metadata form a single observation.
            if not turns or turns[-1]["from"] != "observation":
                raise ValueError(f"{row['id']} has an image without its screenshot result")
            for part in content:
                if part["type"] == "image":
                    image = (data / part["image"]).resolve()
                    if not image.is_file():
                        raise FileNotFoundError(image)
                    images.append(str(image))
                    turns[-1]["value"] += "\n<image>"
                elif part["type"] == "text":
                    turns[-1]["value"] += "\n" + part["text"]
        else:
            turns.append({"from": {"user": "human", "assistant": "gpt", "tool": "observation"}[role],
                          "value": content})
    for index, turn in enumerate(turns):
        allowed = {"human", "observation"} if index % 2 == 0 else {"gpt", "function_call"}
        if turn["from"] not in allowed:
            raise ValueError(f"{row['id']} has non-alternating training messages")
    return {"conversations": turns, "system": row["messages"][0]["content"],
            "tools": json.dumps(specs, ensure_ascii=False), "images": images}


def stratified(rows, count):
    buckets = defaultdict(list)
    for row in rows:
        buckets[row["scenario"]].append(row)
    sampled = []
    while len(sampled) < min(count, len(rows)):
        for intents in buckets.values():
            if intents:
                sampled.append(intents.pop())
                if len(sampled) == count:
                    break
    return sampled


def prepare(data, output, smoke=False):
    catalogs = load_tools(data)
    info = {}
    for split, limit in (("train", 88), ("validation", 12)):
        rows = read_rows(data, split)
        if smoke:
            rows = stratified(rows, limit)
            if not any(row["scenario"] == "android_vision" for row in rows):
                rows[-1] = next(row for row in read_rows(data, split) if row["scenario"] == "android_vision")
        key = "nexusroom_" + split
        filename = key + ".json"
        save_json(output / filename, [convert(row, data, tools_for(catalogs, row)) for row in rows])
        info[key] = {"file_name": filename, "formatting": "sharegpt",
                     "columns": {"messages": "conversations", "system": "system", "tools": "tools", "images": "images"},
                     "tags": {"role_tag": "from", "content_tag": "value", "user_tag": "human",
                              "assistant_tag": "gpt", "observation_tag": "observation",
                              "function_tag": "function_call", "system_tag": "system"}}
        print(f"{key} {len(rows)} samples")
    save_json(output / "dataset_info.json", info)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    prepare(args.data, args.output, args.smoke)
