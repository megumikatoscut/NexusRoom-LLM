# Initial 9B data snapshot / 9B 首轮训练数据快照

This ShareGPT snapshot contains 810 training and 60 validation conversations used in the initial 9B QLoRA run. It preserves the conversations, tool schemas, observations and synthetic image bytes. Image paths are relative to this directory.

该 ShareGPT 快照对应首轮 9B QLoRA 的 810 条训练与 60 条验证对话，保留对话、工具 Schema、观察结果与合成图像原始字节。图片路径相对于本目录。

| Path / 路径 | Contents / 内容 |
| --- | --- |
| `nexusroom_train.json` | 810 training conversations / 810 条训练对话 |
| `nexusroom_validation.json` | 60 validation conversations / 60 条验证对话 |
| `dataset_info.json` | LLaMA-Factory role and field mappings / LLaMA-Factory 角色与字段配置 |
| `images/` | Image fixtures referenced by examples / 样本引用的图片 |

From the GPU server's checkout, prepare the environment and model as described in the [model guide](../../../README.md). Run the first 9B training configuration against this snapshot.

在 GPU 服务器的仓库目录按 [模型指南](../../../README.md) 准备环境和模型，再使用本快照运行首轮 9B 配置。

~~~bash
train-env/bin/python ml/llamafactory_entrypoint.py train ml/configs/9b.yaml \
  model_name_or_path="$PWD/models/Qwen3.5-9B" \
  dataset_dir="$PWD/ml/data/archive/9b-final-prepared" \
  media_dir="$PWD/ml/data/archive/9b-final-prepared" \
  output_dir="$PWD/runs/9b-final-reproduction" \
  dataset=nexusroom_train eval_dataset=nexusroom_validation \
  num_train_epochs=1 max_steps=-1
~~~
