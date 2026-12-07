"""Copy a LoRA checkpoint for a continuation with a fresh optimizer schedule."""
import argparse
import json
from pathlib import Path
import shutil


OPTIMIZER_STATE = "optimizer.pt"
SCHEDULER_STATE = "scheduler.pt"


def prepare_resume(source, destination, fresh_epoch=False):
    source = Path(source).resolve()
    destination = Path(destination).resolve()
    if not (source / "adapter_model.safetensors").is_file():
        raise FileNotFoundError(source / "adapter_model.safetensors")
    trainer_state = source / "trainer_state.json"
    if not trainer_state.is_file():
        raise FileNotFoundError(trainer_state)
    if destination.exists():
        raise FileExistsError(destination)

    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns(
        OPTIMIZER_STATE, SCHEDULER_STATE))
    state_path = destination / "trainer_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    if (destination / OPTIMIZER_STATE).exists() or (destination / SCHEDULER_STATE).exists():
        raise RuntimeError("Optimizer state unexpectedly remained in the fresh-schedule checkpoint")
    if fresh_epoch:
        state.update(global_step=0, epoch=0.0, best_global_step=0,
                     best_metric=None, best_model_checkpoint=None, log_history=[])
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return {"source": str(source), "destination": str(destination),
            "global_step": state["global_step"], "optimizer_reset": True,
            "fresh_epoch": fresh_epoch}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--fresh-epoch", action="store_true",
                        help="Restart epoch counters and best-metric tracking while retaining adapter weights")
    args = parser.parse_args()
    print(json.dumps(prepare_resume(args.source, args.destination, args.fresh_epoch), indent=2))


if __name__ == "__main__":
    main()
