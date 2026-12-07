# NexusRoom LLM v1.0.0

First NexusRoom LLM release for Windows x64 and Android, built from the source tagged `v1.0.0`. Both application versions are **1.0.0**. Android uses **versionCode 15** and package ID `com.nexusroom.android`.

NexusRoom LLM 首次发布，适用于 Windows x64 和 Android。双端由 `v1.0.0` 标签对应的源码构建，应用版本均为 **1.0.0**。Android 使用 **versionCode 15** 和包名 `com.nexusroom.android`。

## Downloads / 下载

| Artifact / 产物 | Platform / 平台 |
| --- | --- |
| [NexusRoom-Windows-x64-1.0.0.exe](https://github.com/megumikatoscut/NexusRoom-LLM/releases/download/v1.0.0/NexusRoom-Windows-x64-1.0.0.exe) | Windows 10/11 x64 |
| [NexusRoom-Android-1.0.0.apk](https://github.com/megumikatoscut/NexusRoom-LLM/releases/download/v1.0.0/NexusRoom-Android-1.0.0.apk) | Android 10 / API 29+ with ARM64, ARMv7 or x86_64 |
| [SHA256SUMS.txt](https://github.com/megumikatoscut/NexusRoom-LLM/releases/download/v1.0.0/SHA256SUMS.txt) | SHA-256 for both installers / 双端校验值 |

Compare the computed hashes against the [versioned checksum manifest](SHA256SUMS.txt).

计算本地文件哈希，并与 [版本校验清单](SHA256SUMS.txt) 比对。

~~~powershell
Get-FileHash ./NexusRoom-Windows-x64-1.0.0.exe -Algorithm SHA256
Get-FileHash ./NexusRoom-Android-1.0.0.apk -Algorithm SHA256
~~~

## Model assets / 模型资料

| Asset / 附件 | Contents / 内容 |
| --- | --- |
| [Qwen3.5-4B LoRA ZIP](https://github.com/megumikatoscut/NexusRoom-LLM/releases/download/v1.0.0/NexusRoom-Qwen3.5-4B-Full-Epoch-LoRA-v1.0.0.zip) | Full-epoch step 312 weights, PEFT configuration, template and license / 完整轮次第 312 步权重、PEFT 配置、模板与许可 |
| [Qwen3.5-9B LoRA ZIP](https://github.com/megumikatoscut/NexusRoom-LLM/releases/download/v1.0.0/NexusRoom-Qwen3.5-9B-Cross-Expanded-v3-LoRA-v1.0.0.zip) | Cross-device expanded v3 step 78 weights, PEFT configuration, template and license / 跨设备扩展 v3 第 78 步权重、PEFT 配置、模板与许可 |
| [Model analysis ZIP / 模型分析资料包](https://github.com/megumikatoscut/NexusRoom-LLM/releases/download/v1.0.0/NexusRoom-Model-Analysis-v1.0.0.zip) | Bilingual training and evaluation reports, tool replay traces, plots and training logs / 双语训练与评估报告、工具回放轨迹、图表与训练日志 |
| [MODEL_SHA256SUMS.txt](https://github.com/megumikatoscut/NexusRoom-LLM/releases/download/v1.0.0/MODEL_SHA256SUMS.txt) | SHA-256 values for the three model archives / 三个模型资料压缩包的 SHA-256 |

Load the adapters with the corresponding Qwen base models. The [adapter guide](../../../ml/adapters/README.md) links to the official base weights and deployment instructions. A Git-tracked copy is available in the [model checksum manifest](MODEL_SHA256SUMS.txt).

Adapter 需搭配对应的 Qwen 基础模型使用。[Adapter 指南](../../../ml/adapters/README.md) 提供官方基础权重链接和部署步骤。Git 中也保存了 [模型资料校验清单](MODEL_SHA256SUMS.txt)。

## What's included / 发布内容

- LAN rooms, invitation and discovery, bidirectional remote control, file transfer, clipboard, and WebRTC calls and meetings. / 局域网房间、邀请与发现、双向远程控制、文件传输、剪贴板、WebRTC 通话与会议。
- Windows Harness and Android-local agents with a task-scoped Host model gateway and support for compatible HTTPS providers. / Windows Harness 和 Android 本地 Agent，支持任务级主机模型网关与兼容的 HTTPS 服务。
- Offline bilingual speech recognition and optional wake-to-Agent. / 离线中英语音识别与可选语音唤醒 Agent。
- Qwen3.5 4B and 9B fine-tuning code, synthetic datasets, evaluation results and adapter metadata in the source repository. / 源码仓库提供 Qwen3.5 4B 与 9B 微调代码、合成数据集、评估结果与 Adapter 元数据。

Launch the EXE, install the APK and connect both devices to a reachable LAN. Allow about 2 GB of Windows cache space. Create a room on Windows, join from Android and verify the certificate fingerprint. For Agent tasks, configure a compatible HTTPS model provider or the self-hosted model gateway. See [installation](../../RUNNING.md) and [model setup](../../../ml/README.md#model-gateway--模型网关).

启动 EXE、安装 APK，并让两端连接可互通的局域网。Windows 首次运行请预留约 2 GB 缓存。在 Windows 创建房间，从 Android 加入并核对证书指纹。使用 Agent 时配置兼容的 HTTPS 模型服务或自建模型网关。详见 [运行指南](../../RUNNING.md) 与 [模型配置](../../../ml/README.md#model-gateway--模型网关)。

## Signing and provenance / 签名与来源

The standalone APK and the APK embedded in the EXE are byte-identical. Android is signed with the NexusRoom production certificate, SHA-256 `164eb0a66eb42b0791e1f8f52c81ec2388134e6fb29bc7e7272ccb1a3f0210a0`. Windows FileVersion and ProductVersion are `1.0.0.0`. The Windows EXE is unsigned. See [release metadata](../../../release.json) and [validation](../../VALIDATION.md).

独立 APK 与 EXE 内嵌 APK 字节一致。Android 使用 NexusRoom 正式证书签名，证书 SHA-256 为 `164eb0a66eb42b0791e1f8f52c81ec2388134e6fb29bc7e7272ccb1a3f0210a0`。Windows 的 FileVersion 和 ProductVersion 均为 `1.0.0.0`，EXE 未进行 Authenticode 签名。见 [发布元数据](../../../release.json) 与 [验证记录](../../VALIDATION.md)。
