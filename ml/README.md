# Model fine-tuning and serving / 模型微调与部署

NexusRoom fine-tunes Qwen3.5 4B and 9B for tool selection, argument generation and multi-turn recovery in PC and Android tasks. Windows runs tools through DeepSeek Harness and its room plugins. Android runs its native tools through AgentEngine. Inference can use the same self-hosted model gateway on both clients.

NexusRoom 对 Qwen3.5 4B 和 9B 做领域微调，使模型能为 PC、Android 及跨设备任务选择工具、生成参数并处理多轮异常。Windows 通过 DeepSeek Harness 与房间插件执行工具，Android 通过 AgentEngine 执行原生工具。双端可共用自建模型网关进行推理。

| Resource / 资源 | Contents / 内容 |
| --- | --- |
| [`data/`](data/) | Synthetic conversations, image fixtures, tool schemas and archived splits / 合成对话、图片样本、工具 Schema 与历史划分 |
| [`configs/`](configs/) | Pinned QLoRA recipes for 4B and 9B / 4B 与 9B 的 QLoRA 配置 |
| [Training report / 训练报告](微调训练报告.md) | Dataset composition, checkpoints, training curves and task metrics / 数据组成、检查点、训练曲线与任务指标 |
| [Evaluation / 评估](results/EXPERIMENT_REPORT.md) | Per-group replay metrics and raw results / 分组回放指标与原始结果 |
| [Adapter downloads / Adapter 下载](adapters/README.md) | Trained weights, compatible base models and package checksums / 训练权重、匹配的基础模型与包校验值 |
| [Analysis archive / 分析资料包](https://github.com/megumikatoscut/NexusRoom-LLM/releases/download/v1.0.0/NexusRoom-Model-Analysis-v1.0.0.zip) | Bilingual reports, evaluation traces and training curves / 双语报告、评估轨迹与训练曲线 |

The Windows and Android packages include the offline voice models. For Qwen inference, prepare the matching base weights on a GPU server, then supply a published LoRA adapter or train your own. The release archives include the PEFT configuration and chat template for each checkpoint. See [adapter downloads](adapters/README.md).

Windows 和 Android 安装包均内置离线语音模型。运行 Qwen 推理时，在 GPU 服务器准备匹配的基础权重，然后加载已发布的 LoRA Adapter 或自行训练。发布包附有对应检查点的 PEFT 配置与对话模板。见 [Adapter 下载](adapters/README.md)。

## Dataset / 数据集

The generator extracts Android schemas from `AgentTools.java`, desktop file and communication schemas from the live Harness plugins, and the remaining PC tools from the pinned Harness inventory and `ToolService.cs`. It checks JSON Schema, call IDs, tool visibility and overlap across splits. Each example exposes up to 12 relevant tool definitions to preserve image tokens during preprocessing. Images are generated with Pillow.

生成器从 `AgentTools.java` 提取 Android 工具，从实际运行的 Harness 插件提取桌面文件和通信工具，并读取固定版本 Harness 清单与 `ToolService.cs` 获取其余 PC 工具。它检查 JSON Schema、调用 ID、工具可见范围及集合间重复。每条样本最多提供 12 项相关工具定义，让预处理保留图像 token。图像由 Pillow 生成。

| Current 9B split / 当前 9B 划分 | Total / 总数 | PC | Android | Cross-device / 跨设备 | Recovery and safety / 恢复与安全 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Training / 训练 | 930 | 120 | 300 | 300 | 210 |
| Validation / 验证 | 60 | 6 | 12 | 24 | 18 |
| Held-out test / 独立测试 | 75 | 5 | 20 | 10 | 40 |

From the repository root, install the data dependencies, regenerate the synthetic data from the checked-in schemas, and run the local tests. With Node and the PC build prerequisites available, add `--refresh-tools` to extract fresh schemas from the source.

在仓库根目录安装数据依赖，从仓库中的 Schema 重新生成合成样本并运行本地测试。准备 Node 和 Windows 构建依赖后，可附加 `--refresh-tools`，从当前源码刷新 Schema。

~~~powershell
py -3.11 -m pip install -r ml/requirements-data.txt
py -3.11 ml/build_dataset.py
$env:PYTHONPATH = (Resolve-Path ml).Path
py -3.11 -m unittest discover -s ml/tests
~~~

## GPU training / GPU 训练

The recorded runs used an NVIDIA L20 with 45 GiB of VRAM, Ubuntu 22.04.5, Python 3.11.15, PyTorch 2.8.0+cu128, Transformers 5.6.0, LLaMA-Factory 0.9.5, PEFT 0.18.1 and BitsAndBytes 0.49.2. The bootstrap script installs the pinned environment. The model fetcher uses the official Qwen ModelScope mirrors and validates downloads against upstream metadata. See the [4B](configs/4b.yaml) and [9B](configs/9b.yaml) recipes.

已记录的训练使用 NVIDIA L20 45 GiB、Ubuntu 22.04.5、Python 3.11.15、PyTorch 2.8.0+cu128、Transformers 5.6.0、LLaMA-Factory 0.9.5、PEFT 0.18.1 和 BitsAndBytes 0.49.2。引导脚本安装固定版本的环境。下载脚本使用 Qwen 官方 ModelScope 镜像并按上游元数据校验。详见 [4B](configs/4b.yaml) 与 [9B](configs/9b.yaml) 配置。

~~~bash
bash ml/bootstrap.sh
train-env/bin/python ml/fetch_model.py 4b
train-env/bin/python ml/fetch_model.py 9b

train-env/bin/python ml/train.py 4b --model models/Qwen3.5-4B \
  --output runs/4b-smoke --smoke
train-env/bin/python ml/train.py 4b --model models/Qwen3.5-4B \
  --data ml/data/archive/4b-full-epoch --output runs/4b-full-epoch --epochs 1
~~~

Use the [prepared 810-example snapshot](data/archive/9b-final-prepared/README.md) to reproduce the first 9B run. Then initialize a fresh epoch from the first run's step 78 adapter and train on the current 930-example dataset.

首轮 9B 使用 [已预处理的 810 条训练样本](data/archive/9b-final-prepared/README.md)。之后以首轮第 78 步的 Adapter 初始化新轮次，用当前 930 条训练样本完成跨设备续训。

~~~bash
train-env/bin/python ml/prepare_resume.py runs/9b-final-reproduction/checkpoint-78 \
  runs/9b-cross-start --fresh-epoch
train-env/bin/python ml/train.py 9b --model models/Qwen3.5-9B \
  --output runs/9b-cross-expanded-v3 --resume runs/9b-cross-start \
  --epochs 1 --learning-rate 0.00005
~~~

## Model gateway / 模型网关

Run the service on the GPU server. The service listens on `127.0.0.1:18123` and requires a bearer key. `deploy_model.py` provisions `service/gateway.env` with mode `0600` and accepts an adapter directory containing `adapter_model.safetensors`. For a service managed by systemd, adapt [the example unit](model-gateway.service) to the GPU server's checkout, service account and model paths.

在 GPU 服务器启动模型服务。服务监听 `127.0.0.1:18123`，使用 Bearer 认证。`deploy_model.py` 生成权限为 `0600` 的 `service/gateway.env`，并接受包含 `adapter_model.safetensors` 的 Adapter 目录。如由 systemd 管理服务，请按 GPU 服务器的仓库目录、服务账号和模型路径调整 [示例单元](model-gateway.service)。

~~~bash
train-env/bin/python ml/deploy_model.py --scale 9b \
  --adapter runs/9b-cross-expanded-v3 --model-id nexusroom-qwen3.5-9b-cross --foreground
~~~

Configure Windows OpenSSH with the alias `nexusroom-gpu` for your own GPU server, including its hostname, SSH user, port and identity. Verify the server's host key before starting the tunnel. Set the following variables in the process that launches NexusRoom. This example uses PowerShell 7.

在 Windows OpenSSH 中为自己的 GPU 服务器配置 `nexusroom-gpu` 别名，指定主机地址、SSH 用户、端口与密钥。启动隧道前核验服务器主机密钥。在启动 NexusRoom 的同一个进程环境中设置以下变量。示例使用 PowerShell 7。

~~~powershell
$env:NEXUSROOM_MODEL_GATEWAY_SSH_HOSTS = 'nexusroom-gpu'
$env:NEXUSROOM_MODEL_GATEWAY_URL = 'http://127.0.0.1:18125/v1'
$env:NEXUSROOM_MODEL_GATEWAY_KEY = Read-Host 'Model gateway bearer key' -MaskInput
& ./artifacts/NexusRoom-Windows-x64-1.0.0.exe
~~~

You may provide multiple SSH aliases separated by commas for failover, or set `NEXUSROOM_MODEL_GATEWAY_SSH_KEY` to override the identity file. For a manually managed loopback forward, leave `NEXUSROOM_MODEL_GATEWAY_SSH_HOSTS` unset. The Host gateway accepts an HTTP loopback `/v1` URL. Android submits inference over the room's certificate-pinned HTTPS connection. The Host validates the active device task and its budget before forwarding. In NexusRoom Settings choose **Host 模型网关** and enter the deployed model ID. The model test checks connectivity and credentials.

可用逗号分隔多个 SSH 别名作为故障转移目标，也可设置 `NEXUSROOM_MODEL_GATEWAY_SSH_KEY` 覆盖密钥路径。如自行管理回环端口转发，保持 `NEXUSROOM_MODEL_GATEWAY_SSH_HOSTS` 未设置。主机网关接受 HTTP 回环 `/v1` 地址。Android 经房间证书绑定的 HTTPS 请求推理，主机检查活动设备任务与调用预算后再转发。在 NexusRoom 设置中选择 **Host 模型网关**，填入部署的模型 ID，并运行模型测试验证连接与凭据。

## Evaluation / 评估

Replay uses 75 held-out tasks and compares tool order, exact arguments and final response criteria with fixture expectations. Grouped latency measures the model requests in each task. Device-side effects can be validated through the physical-device scripts in the [test index](../tests/README.md). See the [recorded replay metrics](results/EXPERIMENT_REPORT.md) and [training curves](results/training-curves/).

回放使用 75 条独立任务，将模型产生的工具顺序、精确参数和最终回复与 fixture 的预期相比较。分组延迟统计完成每项任务所需的模型请求时间。设备上是否真正执行操作，可通过 [测试索引](../tests/README.md) 中的真机脚本验证。另见 [回放指标](results/EXPERIMENT_REPORT.md) 与 [训练曲线](results/training-curves/)。
