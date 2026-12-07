"""Run the 4B trial or 9B QLoRA training with LLaMA-Factory."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys

from data_io import DATA, save_json
from prepare_training import prepare


def training_overrides(smoke, max_steps, epochs, learning_rate):
    if learning_rate is not None and (not math.isfinite(learning_rate) or learning_rate <= 0):
        raise ValueError("learning_rate must be a finite positive number")
    if max_steps is not None and max_steps < 1:
        raise ValueError("max_steps must be positive")
    if epochs is not None and epochs <= 0:
        raise ValueError("epochs must be positive")
    if max_steps is not None and epochs is not None:
        raise ValueError("Choose either max_steps or epochs")
    if smoke and epochs is not None:
        raise ValueError("Smoke runs use a fixed step limit")
    if epochs is not None:
        overrides = [f"num_train_epochs={epochs}", "max_steps=-1"]
    elif max_steps is not None:
        overrides = [f"max_steps={max_steps}"]
    elif smoke:
        overrides = ["max_steps=10"]
    else:
        overrides = []
    if learning_rate is not None:
        overrides.append(f"learning_rate={learning_rate:.8g}")
    return overrides


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scale", choices=("4b", "9b"))
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--max-steps", type=int)
    parser.add_argument("--epochs", type=float)
    parser.add_argument("--learning-rate", type=float)
    args = parser.parse_args()
    model, output = args.model.resolve(), args.output.resolve()
    config = json.loads((model / "config.json").read_text(encoding="utf-8"))
    if config["model_type"] != "qwen3_5" or "Qwen3_5ForConditionalGeneration" not in config["architectures"]:
        raise ValueError("Expected a vision-capable Qwen3.5 dense checkpoint")
    if not (model / "model.safetensors.index.json").exists():
        raise FileNotFoundError("Model weights are missing")
    index = json.loads((model / "model.safetensors.index.json").read_text(encoding="utf-8"))
    for shard in set(index["weight_map"].values()):
        if not (model / shard).is_file():
            raise FileNotFoundError(model / shard)
    if (output / "adapter_model.safetensors").exists() and not args.resume:
        raise FileExistsError("Choose a new output directory for a separate training run")
    dataset = output.parent / (output.name + "-data")
    prepare(args.data.resolve(), dataset, smoke=args.smoke)
    configure = [
        f"model_name_or_path={model}", f"dataset_dir={dataset}", f"output_dir={output}",
        "dataset=nexusroom_train", "eval_dataset=nexusroom_validation",
    ]
    configure.extend(training_overrides(args.smoke, args.max_steps, args.epochs, args.learning_rate))
    if args.resume:
        configure.append(f"resume_from_checkpoint={args.resume.resolve()}")
    config_path = Path(__file__).resolve().parent / "configs" / f"{args.scale}.yaml"
    save_json(output.parent / (output.name + "-run.json"),
              {"scale": args.scale, "model": str(model), "config": config_path.read_text(encoding="utf-8"),
               "dataset_dir": str(dataset), "overrides": configure})
    launcher = Path(__file__).resolve().parent / "llamafactory_entrypoint.py"
    subprocess.run([sys.executable, str(launcher), "train", str(config_path), *configure], check=True)
    if not (output / "adapter_model.safetensors").is_file():
        raise RuntimeError("Training returned without saving a LoRA adapter")


if __name__ == "__main__":
    main()
