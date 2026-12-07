"""Check every LLaMA-Factory screenshot example against Qwen3.5 visual features."""
import json
from pathlib import Path
from types import SimpleNamespace

from llamafactory.data.converter import SharegptDatasetConverter
from llamafactory.data.parser import DatasetAttr
from llamafactory.data.template import get_template_and_fix_tokenizer
from transformers import AutoProcessor


root = Path("/opt/nexusroom-ml")
directory = root / "runs/4b-vision-bounded-data"
manifest = json.loads((directory / "dataset_info.json").read_text())
filename = manifest["nexusroom_validation"]["file_name"]
rows = json.loads((directory / filename).read_text())
rows = [sample for sample in rows if sample["images"]]
attribute = DatasetAttr("file", "inspection")
for name, value in {
    "formatting": "sharegpt", "messages": "conversations", "system": "system", "tools": "tools",
    "images": "images", "role_tag": "from", "content_tag": "value", "user_tag": "human",
    "assistant_tag": "gpt", "observation_tag": "observation", "function_tag": "function_call",
    "system_tag": "system",
}.items():
    setattr(attribute, name, value)
converter = SharegptDatasetConverter(attribute,
    SimpleNamespace(train_on_prompt=False, media_dir=str(directory)))
processor = AutoProcessor.from_pretrained(root / "models/Qwen3.5-4B", local_files_only=True)
template = get_template_and_fix_tokenizer(processor.tokenizer,
    SimpleNamespace(template="qwen3_5_nothink", train_on_prompt=False, tool_format=None,
                    default_system=None, enable_thinking=False, preserve_thinking=False))
template.mm_plugin.expand_mm_tokens = True
maximum = 0

for row in rows:
    converted = converter(row)
    messages = template.mm_plugin.process_messages(
        converted["_prompt"] + converted["_response"], converted["_images"], [], [], processor)
    turns = template.encode_multiturn(
        processor.tokenizer, messages, converted["_system"], converted["_tools"])
    input_ids = [token for turn in turns for section in turn for token in section]
    image_inputs = template.mm_plugin.get_mm_inputs(
        converted["_images"], [], [], [len(converted["_images"])], [0], [0],
        [input_ids], processor)
    image_tokens = input_ids.count(processor.tokenizer.convert_tokens_to_ids("<|image_pad|>"))
    grid = image_inputs["image_grid_thw"]
    image_features = int((grid.prod(dim=1) // processor.image_processor.merge_size**2).sum())
    maximum = max(maximum, len(input_ids))
    if len(input_ids) > 3072 or image_tokens != image_features:
        raise ValueError(
            f"Invalid screenshot sample. context={len(input_ids)}, image_tokens={image_tokens}, image_features={image_features}"
        )
    print(json.dumps({"scenario": row.get("scenario"), "tools": len(json.loads(converted["_tools"])),
                      "context_tokens": len(input_ids), "image_tokens": image_tokens,
                      "image_features": image_features}, ensure_ascii=False))

print(json.dumps({"screenshot_samples": len(rows), "max_context_tokens": maximum}))
