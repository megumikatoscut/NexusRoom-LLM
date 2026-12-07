# NexusRoom Qwen3.5-4B Full Epoch Adapter / 4B 完整轮次 Adapter

| Setting / 参数 | Value / 值 |
| --- | --- |
| Base model / 基础模型 | Qwen3.5-4B |
| Training rows / 训练条数 | 624 |
| Epoch and optimizer steps / 轮次与步数 | 1 / 312 |
| LoRA rank / alpha / dropout | 8 / 16 / 0.05 |
| Learning rate / 学习率 | 1.5e-4 |
| Adapter weights / 权重大小 | 61,007,912 bytes |
| Upstream license / 上游许可 | [Apache 2.0](LICENSE) |

The evaluated weights match the final checkpoint at step 312. The lowest validation loss was at step 40, which was pruned by checkpoint retention. Supply compatible Qwen3.5-4B base weights when loading the adapter. See [recorded digests](../SHA256SUMS.txt).

参与评估的权重对应最终第 312 步。验证损失在第 40 步最低，该检查点已按保留策略清理。加载时提供兼容的 Qwen3.5-4B 基础权重。见 [权重摘要](../SHA256SUMS.txt)。
