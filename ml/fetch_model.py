"""Download revision-pinned Qwen3.5 weights from the official ModelScope mirror."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.parse import quote


def fetch(scale, root):
    model = f"Qwen3.5-{scale}"
    base = f"https://modelscope.cn/models/Qwen/{model}"
    listing = f"https://modelscope.cn/api/v1/models/Qwen/{model}/repo/files?Revision=master&Recursive=true"
    target = root / model
    target.mkdir(parents=True, exist_ok=True)
    manifest = target / "modelscope-manifest.json"
    if not manifest.exists():
        result = subprocess.run(["curl", "-fsSL", "--retry", "5", "--max-time", "60", listing],
                                check=True, capture_output=True, text=True)
        manifest.write_text(result.stdout, encoding="utf-8")
    files = json.loads(manifest.read_text(encoding="utf-8"))["Data"]["Files"]
    total = 0
    verified = 0
    for item in sorted(files, key=lambda entry: entry["Size"]):
        name = item["Path"]
        if item["Type"] != "blob" or "/" in name or name.startswith("."):
            continue
        verified += 1
        path = target / name
        if path.is_file() and path.stat().st_size == item["Size"]:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest == item["Sha256"]:
                total += item["Size"]
                continue
        partial = target / (name + ".partial")
        subprocess.run([
            "curl", "-fsSL", "--retry", "8", "--retry-delay", "2",
            "--connect-timeout", "15", "--max-time", "3600", "-C", "-", "-o", str(partial),
            f"{base}/resolve/{item['Revision']}/{quote(name)}",
        ], check=True)
        if partial.stat().st_size != item["Size"]:
            raise ValueError(f"Wrong size for {name}")
        digest = hashlib.sha256(partial.read_bytes()).hexdigest()
        if digest != item["Sha256"]:
            raise ValueError(f"SHA-256 mismatch for {name}")
        partial.replace(path)
        total += item["Size"]
    print(f"Verified {verified} files, {total} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("scale", choices=("4B", "9B", "4b", "9b"), nargs="?", default="9B")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1] / "models")
    args = parser.parse_args()
    fetch(args.scale.upper(), args.root.resolve())
