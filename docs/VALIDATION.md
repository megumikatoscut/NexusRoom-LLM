# Release validation / 发布验证

NexusRoom LLM v1.0.0 publishes a Windows x64 EXE and an Android APK. The application version is **1.0.0** on both clients and Android versionCode is **15**. The [release record](releases/v1.0.0/README.md) contains the downloads, signing identity and checksums.

NexusRoom LLM v1.0.0 发布 Windows x64 EXE 与 Android APK。双端应用版本均为 **1.0.0**，Android versionCode 为 **15**。[发布记录](releases/v1.0.0/README.md) 提供下载、签名身份与校验值。

## Build and verification / 构建与验证

Prepare the [toolchain](SETUP.md) and run the [build](BUILDING.md) and verification scripts from the repository root. Downloaded release artifacts are checked against the Git-tracked SHA-256 manifest.

按 [环境指南](SETUP.md) 准备工具链，在仓库根目录执行 [构建](BUILDING.md) 与验证脚本。下载到本地的发布包按 Git 跟踪的 SHA-256 清单验证。

~~~powershell
./scripts/build.ps1 -SkipPackage -SkipTests
./scripts/download-release.ps1
./scripts/check-github.ps1 -VerifyArtifacts
./scripts/verify.ps1
~~~

| Check / 检查项 | Scope / 范围 |
| --- | --- |
| Fresh source build / 源码构建 | TypeScript/Vite, locked NuGet and .NET build, Android Debug/Release and lint / TypeScript/Vite、锁定的 NuGet 与 .NET、Android Debug/Release 和 lint |
| Source integrity / 源码完整性 | Cross-client versions, Markdown links, pinned Harness source and eight offline voice resources / 双端版本、Markdown 链接、固定 Harness 源码与 8 个离线语音资源 |
| Protocol and UI regressions / 协议与界面回归 | Isolated room and authentication state, Agent contracts, file/voice/media fixtures, and Android JVM checks / 隔离房间和认证状态、Agent 协议、文件语音媒体夹具与 Android JVM 检查 |
| Model tooling / 模型工具 | Dataset consistency, tool schemas, replay metrics, and adapter checkpoint handling / 数据集一致性、工具 Schema、回放指标及 Adapter 检查点处理 |
| Release packaging / 发布打包 | APK version and signing certificate, identical embedded APK, EXE version resources and bundled runtime smoke tests / APK 版本与签名证书、内嵌 APK 一致性、EXE 版本与内置运行时冒烟测试 |

## v1.0.0 results / v1.0.0 验证结果

The December 7, 2026 run (Asia/Shanghai) passed the Web and .NET builds, Android Debug/Release assembly and lint, 41 integration checks, 13 Host regressions, 10 PC Agent contracts, 13 PC file-bridge contracts, Android JVM regressions and 47 ML tests. Packaging verified 15,091 Harness file digests and exercised Chromium, Cua, Office conversion and a fresh packaged Host. The Android package passed signature and offline voice asset verification.

2026 年 12 月 7 日（Asia/Shanghai）验证通过 Web 和 .NET 构建、Android Debug/Release 编译与 lint、41 项集成检查、13 项主机回归、10 项 PC Agent 协议测试、13 项 PC 文件桥接协议测试、Android JVM 回归及 47 项 ML 单测。打包阶段验证了 15,091 个 Harness 文件摘要，并测试 Chromium、Cua、Office 转换和全新打包主机的启动。Android 安装包通过签名及离线语音资源校验。

## Device and model evidence / 设备与模型证据

Use the [test index](../tests/README.md) for physical-device and real-provider tests. They require authorized devices and an active model service. The [ML report](../ml/微调训练报告.md) records earlier training and held-out replay results. Release checks use their own build and artifact hashes.

实体设备与真实模型服务测试见 [测试索引](../tests/README.md)，需提供已授权设备及可用模型服务。[ML 报告](../ml/微调训练报告.md) 记录既有训练及独立测试集回放。发布验证按本次构建及产物哈希记录。
