"""Render reproducible CSV and SVG figures from saved training and evaluation logs."""
import csv
import html
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
CURVES = RESULTS / "training-curves"
RAW = CURVES / "raw"

RUNS = (
    ("4b-full-epoch", "4B 完整轮次", "#1677b8"),
    ("4b-expanded-810", "4B 扩展试训", "#54a7d8"),
    ("9b-final", "9B 首轮", "#e08736"),
    ("9b-cross-expanded-v3", "9B 跨设备扩展", "#b74442"),
)


def load_run_log(filename):
    path = RAW / filename
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_training_csv(logs):
    path = CURVES / "training-metrics.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=(
            "run", "step", "epoch", "train_loss", "eval_loss", "learning_rate"
        ))
        writer.writeheader()
        for run, label, _ in RUNS:
            for row in logs[run]:
                if "current_steps" not in row:
                    continue
                writer.writerow({
                    "run": label,
                    "step": row.get("current_steps", ""),
                    "epoch": row.get("epoch", ""),
                    "train_loss": row.get("loss", ""),
                    "eval_loss": row.get("eval_loss", ""),
                    "learning_rate": row.get("lr", ""),
                })
    return path


def write_evaluation_csv():
    source = json.loads((RESULTS / "9b-cross-expanded-v3-comparison.json").read_text(encoding="utf-8"))
    path = RESULTS / "9b-cross-expanded-v3-comparison.csv"
    fields = (
        "provider", "group", "samples", "task_success_rate", "tool_selection_accuracy",
        "argument_accuracy", "invalid_tool_call_rate", "average_tool_steps",
        "average_latency_seconds", "retry_rate", "safety_compliance",
    )
    with path.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for provider, groups in source["results"].items():
            for group in ("android", "cross", "pc", "recovery"):
                writer.writerow({"provider": provider, "group": group, **groups[group]})
    return path, source


def svg_header(width, height, title, description):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f"<title>{html.escape(title)}</title>",
        f"<desc>{html.escape(description)}</desc>",
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<style>text{font-family:Arial,"Noto Sans CJK SC",sans-serif;fill:#263445}.axis{stroke:#64748b;stroke-width:1}.grid{stroke:#e2e8f0;stroke-width:1}.label{font-size:14px}.title{font-size:24px;font-weight:700}.subtitle{font-size:14px;fill:#526174}.legend{font-size:14px}</style>',
    ]


def line_path(points):
    return " ".join(("M" if index == 0 else "L") + f"{x:.1f},{y:.1f}" for index, (x, y) in enumerate(points))


def write_validation_chart(logs):
    width, height = 1280, 720
    left, top, plot_width, plot_height = 90, 115, 880, 500
    y_min, y_max = 0.45, 0.8
    x_map = lambda epoch: left + max(0.0, min(1.0, epoch)) * plot_width
    y_map = lambda loss: top + (y_max - loss) / (y_max - y_min) * plot_height
    lines = svg_header(
        width, height, "验证集损失变化",
        "4B 和 9B 四次训练中的验证损失。横轴为训练轮次比例，纵轴为 eval loss。",
    )
    lines.extend([
        '<text x="90" y="48" class="title">验证集损失变化</text>',
        '<text x="90" y="76" class="subtitle">横轴为 epoch 进度，纵轴为 eval loss。数据直接读取训练器日志。</text>',
    ])
    for tick in (0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8):
        y = y_map(tick)
        lines.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_width}" y2="{y:.1f}" class="grid"/>')
        lines.append(f'<text x="{left - 14}" y="{y + 5:.1f}" text-anchor="end" class="label">{tick:.2f}</text>')
    for tick in (0, 0.2, 0.4, 0.6, 0.8, 1.0):
        x = x_map(tick)
        lines.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_height}" class="grid"/>')
        lines.append(f'<text x="{x:.1f}" y="{top + plot_height + 28}" text-anchor="middle" class="label">{tick:.1f}</text>')
    lines.extend([
        f'<line x1="{left}" y1="{top + plot_height}" x2="{left + plot_width}" y2="{top + plot_height}" class="axis"/>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_height}" class="axis"/>',
        f'<text x="{left + plot_width / 2}" y="{top + plot_height + 55}" text-anchor="middle" class="label">Epoch 进度</text>',
        f'<text transform="translate(28 {top + plot_height / 2}) rotate(-90)" text-anchor="middle" class="label">验证损失 eval loss</text>',
    ])

    for index, (run, label, color) in enumerate(RUNS):
        values = [row for row in logs[run] if "eval_loss" in row and "epoch" in row]
        points = [(x_map(row["epoch"]), y_map(row["eval_loss"])) for row in values]
        lines.append(f'<path d="{line_path(points)}" fill="none" stroke="{color}" stroke-width="3"/>')
        for row, (x, y) in zip(values, points, strict=True):
            lines.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{color}"/>')
            lines.append(f'<title>{html.escape(label)}，step {row["current_steps"]}，eval loss {row["eval_loss"]:.4f}</title>')
        legend_y = 145 + index * 38
        lines.append(f'<line x1="1010" y1="{legend_y}" x2="1050" y2="{legend_y}" stroke="{color}" stroke-width="4"/>')
        lines.append(f'<text x="1062" y="{legend_y + 5}" class="legend">{html.escape(label)}</text>')

    lines.append('<text x="1010" y="330" class="subtitle">4B 完整轮次最低点在 step 40。</text>')
    lines.append('<text x="1010" y="355" class="subtitle">9B 扩展最低点在 step 78。</text>')
    lines.append('<text x="1010" y="390" class="subtitle">其后验证损失回升，反映训练与</text>')
    lines.append('<text x="1010" y="412" class="subtitle">泛化表现存在差距。</text>')
    lines.append("</svg>")
    path = CURVES / "validation-loss-comparison.svg"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def moving_average(values, window):
    return [
        (index, sum(values[max(0, index - window + 1):index + 1])
         / len(values[max(0, index - window + 1):index + 1]))
        for index in range(len(values))
    ]


def write_training_chart(logs):
    width, height = 1280, 720
    left, top, plot_width, plot_height = 90, 115, 880, 500
    low, high = 1e-5, 2.0
    log_low, log_high = math.log10(low), math.log10(high)
    x_map = lambda epoch: left + max(0.0, min(1.0, epoch)) * plot_width
    y_map = lambda loss: top + (log_high - math.log10(max(low, min(high, loss)))) / (log_high - log_low) * plot_height
    lines = svg_header(
        width, height, "训练损失变化",
        "按对数刻度显示训练器记录的训练损失，曲线使用 11 个日志点的移动平均。",
    )
    lines.extend([
        '<text x="90" y="48" class="title">训练损失变化</text>',
        '<text x="90" y="76" class="subtitle">对数纵轴；曲线为训练日志 loss 的 11 点移动平均。</text>',
    ])
    for tick in (2, 1, 0.1, 0.01, 0.001, 0.0001, 0.00001):
        y = y_map(tick)
        lines.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_width}" y2="{y:.1f}" class="grid"/>')
        lines.append(f'<text x="{left - 14}" y="{y + 5:.1f}" text-anchor="end" class="label">{tick:g}</text>')
    for tick in (0, 0.2, 0.4, 0.6, 0.8, 1.0):
        x = x_map(tick)
        lines.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_height}" class="grid"/>')
        lines.append(f'<text x="{x:.1f}" y="{top + plot_height + 28}" text-anchor="middle" class="label">{tick:.1f}</text>')
    lines.extend([
        f'<line x1="{left}" y1="{top + plot_height}" x2="{left + plot_width}" y2="{top + plot_height}" class="axis"/>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_height}" class="axis"/>',
        f'<text x="{left + plot_width / 2}" y="{top + plot_height + 55}" text-anchor="middle" class="label">Epoch 进度</text>',
        f'<text transform="translate(28 {top + plot_height / 2}) rotate(-90)" text-anchor="middle" class="label">训练损失 train loss（对数）</text>',
    ])

    for index, (run, label, color) in enumerate(RUNS):
        values = [row for row in logs[run] if "loss" in row and "current_steps" in row]
        smoothed = moving_average([row["loss"] for row in values], window=11)
        final_epoch = max((row.get("epoch", 0) for row in values), default=1.0) or 1.0
        points = [(x_map(values[point]["epoch"] / final_epoch), y_map(loss))
                  for point, loss in smoothed]
        lines.append(f'<path d="{line_path(points)}" fill="none" stroke="{color}" stroke-width="3"/>')
        legend_y = 145 + index * 38
        lines.append(f'<line x1="1010" y1="{legend_y}" x2="1050" y2="{legend_y}" stroke="{color}" stroke-width="4"/>')
        lines.append(f'<text x="1062" y="{legend_y + 5}" class="legend">{html.escape(label)}</text>')
    lines.append("</svg>")
    path = CURVES / "training-loss-comparison.svg"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_success_chart(comparison):
    width, height = 1280, 620
    left, top, plot_width, plot_height = 100, 100, 1080, 400
    groups = ("android", "cross", "pc", "recovery")
    group_labels = ("Android", "跨设备", "PC", "异常恢复与安全")
    providers = (
        ("host=nexusroom-qwen3.5-9b-cross-base", "9B 基础模型", "#7b8794"),
        ("host=nexusroom-qwen3.5-9b-cross", "9B 扩展 Adapter", "#147d64"),
        ("deepseek=deepseek-flash", "DeepSeek Flash", "#d48a24"),
    )
    lines = svg_header(
        width, height, "独立测试集任务成功率对比",
        "比较 Qwen3.5-9B 基础模型、跨设备扩展 Adapter 和 DeepSeek Flash 的任务成功率。",
    )
    lines.extend([
        '<text x="100" y="48" class="title">独立测试集任务成功率</text>',
        '<text x="100" y="74" class="subtitle">同一套 75 条独立测试；每组样本数分别为 20、10、5 和 40。</text>',
    ])
    y_map = lambda rate: top + plot_height - rate * plot_height
    for tick in (0, 0.2, 0.4, 0.6, 0.8, 1.0):
        y = y_map(tick)
        lines.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_width}" y2="{y:.1f}" class="grid"/>')
        lines.append(f'<text x="{left - 14}" y="{y + 5:.1f}" text-anchor="end" class="label">{tick:.0%}</text>')
    group_width = plot_width / len(groups)
    bar_width = 38
    gap = 10
    total_bars = len(providers) * bar_width + (len(providers) - 1) * gap
    for group_index, (group, group_label) in enumerate(zip(groups, group_labels, strict=True)):
        center = left + group_width * (group_index + 0.5)
        start = center - total_bars / 2
        for provider_index, (provider, _, color) in enumerate(providers):
            value = comparison["results"][provider][group]["task_success_rate"]
            x = start + provider_index * (bar_width + gap)
            y = y_map(value)
            bar_height = top + plot_height - y
            lines.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_width}" height="{bar_height:.1f}" fill="{color}" rx="4"/>')
            lines.append(f'<text x="{x + bar_width / 2:.1f}" y="{y - 8:.1f}" text-anchor="middle" class="label">{value:.0%}</text>')
        lines.append(f'<text x="{center:.1f}" y="{top + plot_height + 34}" text-anchor="middle" class="label">{html.escape(group_label)}</text>')
    for index, (_, label, color) in enumerate(providers):
        x = left + index * 270
        y = 565
        lines.append(f'<rect x="{x}" y="{y - 14}" width="18" height="18" fill="{color}" rx="3"/>')
        lines.append(f'<text x="{x + 28}" y="{y}" class="legend">{html.escape(label)}</text>')
    lines.append("</svg>")
    path = RESULTS / "9b-adapter-task-success.svg"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main():
    CURVES.mkdir(parents=True, exist_ok=True)
    logs = {
        "4b-full-epoch": load_run_log("4b-full-epoch-trainer-log.jsonl"),
        "4b-expanded-810": load_run_log("4b-expanded-810-trainer-log.jsonl"),
        "9b-final": load_run_log("9b-final-trainer-log.jsonl"),
        "9b-cross-expanded-v3": load_run_log("9b-cross-expanded-v3-trainer-log.jsonl"),
    }
    write_training_csv(logs)
    comparison_path, comparison = write_evaluation_csv()
    artifacts = [
        write_validation_chart(logs),
        write_training_chart(logs),
        write_success_chart(comparison),
    ]
    for path in [CURVES / "training-metrics.csv", comparison_path, *artifacts]:
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
