# NexusRoom Qwen3.5-9B Cross-Device v3 Adapter / 9B 跨设备扩展 v3 Adapter

| Setting / 参数 | Value / 值 |
| --- | --- |
| Base model / 基础模型 | Qwen3.5-9B |
| Training rows / 训练条数 | 930 |
| Epoch and optimizer steps / 轮次与步数 | 1 / 233 |
| LoRA rank / alpha / dropout | 16 / 32 / 0.05 |
| Learning rate / 学习率 | 5e-5 |
| Adapter weights / 权重大小 | 160,492,456 bytes |
| Model ID / 模型 ID | `nexusroom-qwen3.5-9b-cross` |
| Upstream license / 上游许可 | [Apache 2.0](LICENSE) |

The exported adapter matches the lowest-validation-loss checkpoint at step 78 of the expanded run. Supply compatible Qwen3.5-9B base weights when loading the adapter. See [recorded digests](../SHA256SUMS.txt).

导出的 Adapter 对应扩展续训中验证损失最低的第 78 步。加载时提供兼容的 Qwen3.5-9B 基础权重。见 [权重摘要](../SHA256SUMS.txt)。
