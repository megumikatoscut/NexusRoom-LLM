"""Run LLaMA-Factory with its native Qwen3.5 image expansion."""
import sys

from llamafactory.data.template import TEMPLATES


template = TEMPLATES["qwen3_5_nothink"]
if not hasattr(template.mm_plugin, "expand_mm_tokens"):
    raise RuntimeError("LLaMA-Factory Qwen3.5 image plugin changed without a compatibility review")
# The Qwen3.5 processor encodes one pad token per merged visual feature. Keep
# tool schemas within the training context so those expanded image IDs survive
# LLaMA-Factory truncation and align with the collator's pixel features.
template.mm_plugin.expand_mm_tokens = True

sys.argv = ["llamafactory-cli", *sys.argv[1:]]
from llamafactory.cli import main

main()
