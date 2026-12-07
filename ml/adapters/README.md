# LoRA adapter downloads / LoRA Adapter 下载

Each release ZIP includes the evaluated `adapter_model.safetensors`, its PEFT configuration, the Qwen3.5 chat template, the upstream license and an internal checksum manifest. Extract the selected ZIP and load the adapter with the matching base model.

每份发布 ZIP 均包含参与评估的 `adapter_model.safetensors`、PEFT 配置、Qwen3.5 对话模板、上游许可证和包内校验清单。解压所选 ZIP 后，搭配对应的基础模型加载。

| Adapter | Base model / 基础模型 | Weight size / 权重大小 | Checkpoint / 检查点 |
| --- | --- | ---: | ---: |
| [4B full epoch / 完整轮次 ZIP](https://github.com/megumikatoscut/NexusRoom-LLM/releases/download/v1.0.0/NexusRoom-Qwen3.5-4B-Full-Epoch-LoRA-v1.0.0.zip) | [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) | 61,007,912 bytes | 312 |
| [9B cross-device v3 / 跨设备扩展 v3 ZIP](https://github.com/megumikatoscut/NexusRoom-LLM/releases/download/v1.0.0/NexusRoom-Qwen3.5-9B-Cross-Expanded-v3-LoRA-v1.0.0.zip) | [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B) | 160,492,456 bytes | 78 |

Check downloaded ZIPs against the [release model checksums](../../docs/releases/v1.0.0/MODEL_SHA256SUMS.txt). The [checkpoint manifest](SHA256SUMS.txt) identifies the extracted weight files. For deployment, pass the extracted adapter directory and keep the base weights in the corresponding `models/Qwen3.5-4B` or `models/Qwen3.5-9B` directory. See [training and serving](../README.md#model-gateway--模型网关).

下载后可按 [发布包校验清单](../../docs/releases/v1.0.0/MODEL_SHA256SUMS.txt) 核对 ZIP，[检查点清单](SHA256SUMS.txt) 记录解压后的权重摘要。部署时传入解压后的 Adapter 目录，并将基础权重置于对应的 `models/Qwen3.5-4B` 或 `models/Qwen3.5-9B` 目录。见 [模型服务指南](../README.md#model-gateway--模型网关)。

See the archived checkpoint details for the [4B adapter](Qwen3.5-4B-full-epoch/README.md) and [9B adapter](Qwen3.5-9B-cross-expanded-v3/README.md). / 检查点详情见 [4B Adapter](Qwen3.5-4B-full-epoch/README.md) 与 [9B Adapter](Qwen3.5-9B-cross-expanded-v3/README.md)。
