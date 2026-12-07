"""Create a loopback-only, bearer-protected model service for a trained adapter."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import urllib.request


ML = Path(__file__).resolve().parent
ROOT = ML.parent


def base_model_path(scale):
    return ROOT / "models" / f"Qwen3.5-{scale.upper()}"


def model_list_contains(payload, model_id):
    try:
        value = json.loads(payload)
        return any(item.get("id") == model_id for item in value.get("data", []) if isinstance(item, dict))
    except (TypeError, ValueError, AttributeError):
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scale", choices=("4b", "9b"), required=True)
    parser.add_argument("--adapter", type=Path)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--port", type=int, default=18123)
    parser.add_argument("--context", type=int, default=65536)
    parser.add_argument("--foreground", action="store_true")
    parser.add_argument("--prepare-key", action="store_true")
    args = parser.parse_args()
    directory = ROOT / "service"
    directory.mkdir(mode=0o700, exist_ok=True)
    key_file = directory / "gateway.env"
    if key_file.is_file():
        setting = key_file.read_text(encoding="ascii").strip()
        prefix = "NEXUSROOM_MODEL_GATEWAY_KEY="
        if not setting.startswith(prefix) or len(setting.splitlines()) != 1:
            raise ValueError("Existing gateway environment file has an invalid format")
        key = setting[len(prefix):]
    else:
        key = secrets.token_urlsafe(48)
        fd = os.open(key_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            stream.write("NEXUSROOM_MODEL_GATEWAY_KEY=" + key + "\n")
    if args.prepare_key:
        print("Private gateway credential is ready.")
        return
    base = base_model_path(args.scale)
    adapter = args.adapter.resolve() if args.adapter else None
    if not (base / "config.json").is_file():
        raise FileNotFoundError(base)
    if adapter and not (adapter / "adapter_model.safetensors").is_file():
        raise FileNotFoundError(adapter / "adapter_model.safetensors")
    os.environ["CUDA_VISIBLE_DEVICES"] = "0"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    os.environ["NEXUSROOM_MODEL_GATEWAY_KEY"] = key
    command = [
        sys.executable, "-u", str(ML / "serve.py"), "--base", str(base),
        "--model-id", args.model_id, "--port", str(args.port), "--context", str(args.context),
    ]
    if adapter:
        command.extend(["--adapter", str(adapter)])
    log = (directory / (args.model_id + ".log")).open("ab", buffering=0)
    if args.foreground:
        os.execvpe(command[0], command, os.environ)
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                               start_new_session=True, close_fds=True, env=os.environ)
    (directory / (args.model_id + ".pid")).write_text(str(process.pid), encoding="ascii")
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Model service exited with code {process.returncode}; inspect its private log.")
        try:
            import urllib.request

            request = urllib.request.Request(
                f"http://127.0.0.1:{args.port}/v1/models",
                headers={"Authorization": "Bearer " + key})
            with urllib.request.urlopen(request, timeout=3) as response:
                if response.status == 200 and model_list_contains(response.read(), args.model_id):
                    print(f"{args.model_id} ready on 127.0.0.1:{args.port}")
                    return
        except OSError:
            time.sleep(2)
    process.terminate()
    raise TimeoutError("Model service did not finish loading before the startup deadline.")


if __name__ == "__main__":
    main()
