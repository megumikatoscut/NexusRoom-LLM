# LoRA adapter metadata / LoRA Adapter 元数据

This directory records PEFT configuration, Qwen3.5 chat templates, upstream licenses and the SHA-256 values of the evaluated adapter files. To load either adapter, supply the matching `adapter_model.safetensors` and the compatible base model. The checked-in files document the historical experiments.

本目录记录 PEFT 配置、Qwen3.5 对话模板、上游许可证及参与评估的 Adapter 文件 SHA-256。加载时需要准备对应的 `adapter_model.safetensors` 和兼容的基础模型。本目录中的文件用于记录历史实验。

| Adapter | Base model / 基础模型 | Weights / 权重大小 | Checkpoint / 检查点 |
| --- | --- | ---: | --- |
| [4B full epoch / 完整轮次](Qwen3.5-4B-full-epoch/README.md) | Qwen3.5-4B | 61,007,912 bytes | 312 |
| [9B cross-device v3 / 跨设备扩展 v3](Qwen3.5-9B-cross-expanded-v3/README.md) | Qwen3.5-9B | 160,492,456 bytes | 78 |

Use [SHA256SUMS.txt](SHA256SUMS.txt) to check weights copied from an existing training run. When serving, pass the actual local base model path. See [training and serving](../README.md).

从已有训练结果复制权重时可用 [SHA256SUMS.txt](SHA256SUMS.txt) 核对。启动推理服务时传入基础模型的实际路径。见 [训练与部署指南](../README.md)。
