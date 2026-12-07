#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
PYTHON_BIN="$ROOT/train-env/bin/python"
if [ ! -x "$ROOT/uv" ]; then
  curl -fsSL --retry 5 https://astral.sh/uv/install.sh | UV_INSTALL_DIR="$ROOT" sh
fi
if [ ! -x "$PYTHON_BIN" ]; then
  export UV_PYTHON_INSTALL_DIR="$ROOT/pythons"
  "$ROOT/uv" python install 3.11.15
  "$ROOT/uv" venv --python 3.11.15 "$ROOT/train-env"
fi

export UV_PYTHON_INSTALL_DIR="$ROOT/pythons"
export UV_HTTP_TIMEOUT=600
export UV_CONCURRENT_DOWNLOADS=14
"$ROOT/uv" pip install --index-strategy unsafe-best-match --python "$PYTHON_BIN" \
  --extra-index-url https://download.pytorch.org/whl/cu128 \
  'torch==2.8.0+cu128' 'torchvision==0.23.0+cu128' 'torchaudio==2.8.0+cu128'
"$ROOT/uv" pip install --index-strategy unsafe-best-match --python "$PYTHON_BIN" \
  --extra-index-url https://download.pytorch.org/whl/cu128 \
  'llamafactory==0.9.5' 'torch==2.8.0+cu128' 'torchvision==0.23.0+cu128' \
  'torchaudio==2.8.0+cu128' 'transformers==5.6.0' 'peft==0.18.1' \
  'accelerate==1.11.0' 'bitsandbytes==0.49.2' 'modelscope==1.35.1' \
  'pillow>=11,<13' 'jsonschema==4.26.0' 'safetensors>=0.7,<1' \
  'fastapi==0.135.4' 'uvicorn==0.55.0' 'matplotlib>=3.10,<4'
"$PYTHON_BIN" -c 'import torch,transformers,peft,bitsandbytes,llamafactory,fastapi,uvicorn; assert torch.__version__.startswith("2.8."); assert torch.cuda.is_available(); print(torch.__version__,torch.version.cuda,torch.cuda.get_device_name(),torch.cuda.is_bf16_supported(),transformers.__version__,peft.__version__,bitsandbytes.__version__,llamafactory.__version__,fastapi.__version__,uvicorn.__version__)'
"$ROOT/uv" pip freeze --python "$PYTHON_BIN" > environment.freeze.txt
date -u +%FT%TZ > environment.checked-at.txt
