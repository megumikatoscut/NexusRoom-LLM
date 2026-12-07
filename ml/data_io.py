"""Shared I/O for the canonical model conversations."""
import json
from pathlib import Path


DATA = Path(__file__).resolve().parent / "data"


def read_rows(data, split):
    with (data / f"{split}.jsonl").open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def load_tools(data):
    return json.loads((data / "tools.json").read_text(encoding="utf-8"))


def tools_for(catalogs, row, all_tools=False):
    names = catalogs[row["target"]] if all_tools else row["tool_names"]
    return [catalogs[row["target"]][name] for name in names]


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
