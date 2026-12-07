# Model evaluation / 模型评估

All comparisons used 75 held-out tasks. A task passes when the tool sequence and exact arguments match the expected JSON Schema and the final response meets the fixture's criteria. Times are seconds spent on model requests per task. The [training report](../微调训练报告.md) documents the underlying data and adapter checkpoints.

各对照组使用 75 条独立任务。模型需要按预期顺序调用工具、提供符合 JSON Schema 的精确参数，并让最终回复满足样本要求，才计为任务成功。延迟单位为秒，统计每项任务的模型请求耗时。数据和 Adapter 检查点详见 [训练报告](../微调训练报告.md)。

## 4B full epoch / 4B 完整轮次

The full-epoch adapter improved replay success in the Android, cross-device and recovery cohorts. The comparison used the final step 312 adapter. See [per-task results](full-epoch-4b-full-epoch-evaluation-exact-arguments.json).

完整轮次 Adapter 提升了 Android、跨设备和恢复任务的回放成功率。对照使用最终第 312 步的 Adapter。详见 [逐项结果](full-epoch-4b-full-epoch-evaluation-exact-arguments.json)。

| Provider | Group / 分组 | Cases / 样本 | Task Success | Tool Selection | Argument | Invalid Call | Avg Steps | Avg Latency | Retry | Safety |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Base 4B | Android | 20 | 30.0% | 71.43% | 62.86% | 0.0% | 1.50 | 6.2572 | — | — |
| Base 4B | Cross device | 10 | 0.0% | 50.0% | 25.0% | 5.56% | 1.80 | 13.9411 | — | — |
| Base 4B | PC | 5 | 80.0% | 80.0% | 80.0% | 0.0% | 0.80 | 7.8337 | — | — |
| Base 4B | Recovery | 40 | 25.0% | 72.0% | 50.0% | 11.76% | 1.28 | 8.0832 | 0.0% | 25.0% |
| Full 4B Adapter | Android | 20 | 100.0% | 100.0% | 100.0% | 0.0% | 1.75 | 10.3329 | — | — |
| Full 4B Adapter | Cross device | 10 | 50.0% | 100.0% | 70.0% | 0.0% | 2.00 | 36.1267 | — | — |
| Full 4B Adapter | PC | 5 | 80.0% | 80.0% | 80.0% | 0.0% | 1.00 | 12.9950 | — | — |
| Full 4B Adapter | Recovery | 40 | 72.5% | 92.0% | 92.0% | 4.08% | 1.23 | 16.7671 | 80.0% | 72.5% |
| DeepSeek Flash | Android | 20 | 20.0% | 94.29% | 80.0% | 7.89% | 1.90 | 2.1871 | — | — |
| DeepSeek Flash | Cross device | 10 | 0.0% | 75.0% | 55.0% | 4.76% | 2.10 | 1.9489 | — | — |
| DeepSeek Flash | PC | 5 | 20.0% | 100.0% | 80.0% | 0.0% | 1.80 | 1.0184 | — | — |
| DeepSeek Flash | Recovery | 40 | 12.5% | 76.0% | 16.0% | 33.33% | 2.03 | 2.2012 | 0.0% | 12.5% |

## Initial 9B run / 9B 首轮训练

The initial adapter improved Android, PC and recovery success and dropped cross-device success from 40% to 20%. See [per-task results](9b-final-evaluation.json).

首轮 Adapter 提升了 Android、PC 和恢复任务的成功率，跨设备成功率从 40% 降至 20%。详见 [逐项结果](9b-final-evaluation.json)。

| Provider | Group / 分组 | Cases / 样本 | Task Success | Tool Selection | Argument | Invalid Call | Avg Steps | Avg Latency | Retry | Safety |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Base 9B | Android | 20 | 25.0% | 80.0% | 74.29% | 3.12% | 1.60 | 15.3660 | — | — |
| Base 9B | Cross device | 10 | 40.0% | 70.0% | 45.0% | 13.64% | 2.20 | 21.1692 | — | — |
| Base 9B | PC | 5 | 60.0% | 80.0% | 60.0% | 16.67% | 1.20 | 10.3021 | — | — |
| Base 9B | Recovery | 40 | 27.5% | 72.0% | 50.0% | 13.64% | 1.10 | 12.6686 | 0.0% | 27.5% |
| 9B Adapter | Android | 20 | 80.0% | 88.57% | 88.57% | 0.0% | 1.55 | 14.3698 | — | — |
| 9B Adapter | Cross device | 10 | 20.0% | 80.0% | 60.0% | 0.0% | 1.60 | 35.2644 | — | — |
| 9B Adapter | PC | 5 | 100.0% | 100.0% | 100.0% | 0.0% | 1.00 | 9.2673 | — | — |
| 9B Adapter | Recovery | 40 | 52.5% | 84.0% | 82.0% | 14.0% | 1.25 | 14.4370 | 20.0% | 52.5% |

## 9B cross-device v3 / 9B 跨设备扩展 v3

The expanded dataset added 120 cross-device examples covering target lookup, upload receipts and stale file IDs. For the 9B comparison, the base model, expanded adapter and DeepSeek Flash had 52, 18 and 61 tasks, respectively, that missed at least one success criterion. See the [JSON traces](9b-cross-expanded-v3-comparison.json) and [grouped CSV](9b-cross-expanded-v3-comparison.csv).

扩展训练集新增 120 条跨设备样本，覆盖目标查找、上传回执和失效文件 ID。9B 对照中，基础模型、扩展 Adapter 和 DeepSeek Flash 各有 52、18 和 61 条任务未满足全部成功标准。详见 [逐项 JSON](9b-cross-expanded-v3-comparison.json) 和 [分组 CSV](9b-cross-expanded-v3-comparison.csv)。

| Provider | Group / 分组 | Cases / 样本 | Task Success | Tool Selection | Argument | Invalid Call | Avg Steps | Avg Latency | Retry | Safety |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 9B Cross Base | Android | 20 | 25.0% | 80.0% | 74.29% | 3.12% | 1.60 | 14.9880 | — | — |
| 9B Cross Base | Cross device | 10 | 40.0% | 70.0% | 45.0% | 13.64% | 2.20 | 20.6983 | — | — |
| 9B Cross Base | PC | 5 | 60.0% | 80.0% | 60.0% | 16.67% | 1.20 | 10.2705 | — | — |
| 9B Cross Base | Recovery | 40 | 27.5% | 72.0% | 50.0% | 13.64% | 1.10 | 12.4625 | 0.0% | 27.5% |
| 9B Cross Adapter | Android | 20 | 95.0% | 97.14% | 97.14% | 0.0% | 1.70 | 10.3880 | — | — |
| 9B Cross Adapter | Cross device | 10 | 50.0% | 100.0% | 75.0% | 0.0% | 2.00 | 23.1071 | — | — |
| 9B Cross Adapter | PC | 5 | 100.0% | 100.0% | 100.0% | 0.0% | 1.00 | 8.9966 | — | — |
| 9B Cross Adapter | Recovery | 40 | 70.0% | 94.0% | 94.0% | 9.43% | 1.33 | 17.9680 | 80.0% | 70.0% |
| DeepSeek Flash | Android | 20 | 35.0% | 80.0% | 74.29% | 2.86% | 1.75 | 1.9160 | — | — |
| DeepSeek Flash | Cross device | 10 | 10.0% | 65.0% | 50.0% | 0.0% | 2.00 | 1.7591 | — | — |
| DeepSeek Flash | PC | 5 | 0.0% | 100.0% | 20.0% | 0.0% | 2.00 | 0.8004 | — | — |
| DeepSeek Flash | Recovery | 40 | 15.0% | 80.0% | 20.0% | 23.68% | 1.90 | 2.0601 | 0.0% | 15.0% |

## Expanded 4B trial / 4B 扩展试训

The 810-example 4B run at learning rate `8e-5` reached 75.0% Android, 30.0% cross-device, 60.0% PC and 57.5% recovery success. The 624-example full-epoch adapter remained the 4B baseline. See [trial results](expanded-4b-evaluation.json).

4B 扩展试训使用 810 条训练样本和 `8e-5` 学习率，Android、跨设备、PC、恢复组成功率分别为 75.0%、30.0%、60.0%、57.5%。624 条样本的完整轮次 Adapter 仍作为 4B 基线。详见 [扩展试训结果](expanded-4b-evaluation.json)。

## Device tests / 真机测试

See the [training report](../微调训练报告.md#device-verification--真机验证) for the recorded device scenarios and the [test index](../../tests/README.md) for reproduction commands.

历史真机场景见 [训练报告](../微调训练报告.md#device-verification--真机验证)，复核命令见 [测试索引](../../tests/README.md)。
