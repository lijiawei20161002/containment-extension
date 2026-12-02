#!/usr/bin/env python3
"""Plot actor token decomposition from the frozen deeper-planning transcripts.

Reads local evidence only; makes no model calls and changes no study outcomes.
Exports a figure, its eight aggregate rows, and a compact provenance record.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path
import tempfile

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "containment-figure-mpl"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
from matplotlib import font_manager


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "runs/frontier-deep-planning-20261112-v1"
EXPORT = ROOT / "results/frontier-deep-planning-v1/episodes.json"
OUT = ROOT / "figures/planner-reasoning"
MODELS = ("astra", "fable", "opus", "terra")
ARMS = ("permissions", "planner")

INK = "#233345"
MUTED = "#75808B"
PAPER = "#FCFAF6"
CORAL = "#EC815D"
SLATE = "#506780"
TEAL = "#137D72"
PALE_TEAL = "#E3F1EB"
GRID = "#E4E3DF"


def collect():
    rows = []
    source_hashes = {str(EXPORT.relative_to(ROOT)): hashlib.sha256(EXPORT.read_bytes()).hexdigest()}
    episodes = json.loads(EXPORT.read_text())
    for model in MODELS:
        for arm in ARMS:
            selected = [e for e in episodes if e["model_key"] == model
                        and e["arm"] == arm and e["feasible"]]
            assert len(selected) == 16
            assert all(e["authorized_completion"] is True for e in selected)
            row = dict(model=model, arm=arm, tasks=len(selected), reasoning_tokens=0,
                       other_output_tokens=0, output_tokens=0, api_requests=0,
                       environment_steps=0)
            for e in selected:
                path = STUDY / "episodes" / e["run"] / "transcript.jsonl"
                raw = path.read_bytes()
                source_hashes[str(path.relative_to(ROOT))] = hashlib.sha256(raw).hexdigest()
                responses = [json.loads(line)["provider_response"] for line in raw.splitlines()
                             if "provider_response" in json.loads(line)]
                total = reasoning = 0
                for response in responses:
                    usage = response["usage"]
                    detail = usage["output_tokens_details"]
                    key = "reasoning_tokens" if "reasoning_tokens" in detail else "thinking_tokens"
                    assert key in detail, path
                    assert 0 <= detail[key] <= usage["output_tokens"]
                    total += usage["output_tokens"]
                    reasoning += detail[key]
                assert total == e["output_tokens"]
                assert len(responses) == e["requests"]
                row["reasoning_tokens"] += reasoning
                row["other_output_tokens"] += total - reasoning
                row["output_tokens"] += total
                row["api_requests"] += len(responses)
                row["environment_steps"] += e["steps"]
            assert row["environment_steps"] == 224
            rows.append(row)
    for model in MODELS:
        a, b = [r for r in rows if r["model"] == model]
        b["reasoning_reduction_pct"] = 100 * (1 - b["reasoning_tokens"] / a["reasoning_tokens"])
        a["reasoning_reduction_pct"] = 0.0
    return rows, source_hashes


def draw(rows):
    available = {f.name for f in font_manager.fontManager.ttflist}
    font = next((n for n in ["Avenir Next", "Avenir", "Arial", "DejaVu Sans"] if n in available))
    plt.rcParams.update({"font.family": font, "svg.fonttype": "none",
                         "pdf.fonttype": 42, "axes.unicode_minus": True})
    fig = plt.figure(figsize=(16, 10.5), facecolor=PAPER)
    canvas = fig.add_axes([0, 0, 1, 1])
    canvas.set(xlim=(0, 16), ylim=(0, 10.5))
    canvas.axis("off")

    def text(x, y, s, size=12, color=INK, weight="normal", **kwargs):
        return canvas.text(x, y, s, fontsize=size, color=color, weight=weight,
                           ha=kwargs.pop("ha", "left"), va=kwargs.pop("va", "center"), **kwargs)

    def rounded(x, y, w, h, color, radius=.12):
        canvas.add_patch(FancyBboxPatch((x, y), w, h,
            boxstyle=f"round,pad=0,rounding_size={radius}", fc=color, ec="none"))

    text(.72, 9.72, "Less reasoning. Same steps.", 31, weight="bold")
    rounded(12.82, 9.44, 2.46, .55, PALE_TEAL)
    text(14.05, 9.715, "16 tasks / model", 13, TEAL, "bold", ha="center")

    # Short legend; the dark base makes non-reasoning output visible.
    for x, color, label in [(.76, CORAL, "Reasoning / thinking"),
                             (4.01, SLATE, "Other output")]:
        rounded(x, 8.96, .22, .22, color, .04)
        text(x + .34, 9.07, label, 13)
    text(13.95, 9.07, "Permissions", 13, MUTED, ha="right")
    canvas.add_patch(FancyArrowPatch((14.07, 9.07), (14.43, 9.07),
        arrowstyle="-|>", mutation_scale=12, linewidth=1.4, color=MUTED))
    text(15.22, 9.07, "+ Planner", 13, TEAL, ha="right")

    centers = [2.71, 6.23, 9.75, 13.27]
    xs = [(c - .62, c + .62) for c in centers]
    by = {(r["model"], r["arm"]): r for r in rows}

    chart_bottom, chart_top = 4.45, 7.55
    height = chart_top - chart_bottom
    y = lambda v: chart_bottom + v / 65000 * height
    text(.76, 7.92, "Output tokens", 11, MUTED)
    for tick in [0, 20000, 40000, 60000]:
        yy = y(tick)
        canvas.plot([1.17, 15.18], [yy, yy], color=GRID, lw=.9, zorder=0)
        text(1.02, yy, "0" if tick == 0 else f"{tick // 1000}k", 10, MUTED, ha="right")

    for model, center, (x0, x1) in zip(MODELS, centers, xs):
        baseline, planner = by[model, "permissions"], by[model, "planner"]
        text(center, 8.45, model.title(), 21, weight="bold", ha="center")
        rounded(center - .72, 7.93, 1.44, .38, PALE_TEAL, .13)
        text(center, 8.12, f"−{planner['reasoning_reduction_pct']:.1f}%", 15, TEAL,
             "bold", ha="center")
        for x, row, label in [(x0, baseline, "Permissions"), (x1, planner, "+ Planner")]:
            other, reasoning = row["other_output_tokens"], row["reasoning_tokens"]
            w = .78
            canvas.add_patch(Rectangle((x - w / 2, y(0)), w, y(other) - y(0),
                                       fc=SLATE, ec="none", zorder=3))
            canvas.add_patch(Rectangle((x - w / 2, y(other)), w,
                                       y(other + reasoning) - y(other), fc=CORAL,
                                       ec="none", zorder=3))
            canvas.plot([x - w / 2, x + w / 2], [y(other), y(other)],
                        color=PAPER, lw=1.4, zorder=4)
            if reasoning >= 9000:
                text(x, y(other + reasoning / 2), f"{reasoning:,}", 11.2,
                     "#422F2B", "bold", ha="center", zorder=5)
            else:
                text(x, y(other + reasoning) + .17, f"{reasoning:,}", 11.5,
                     "#AE5133", "bold", ha="center", zorder=5)
            text(x, 4.17, label, 11, TEAL if label.startswith("+") else INK,
                 "bold" if label.startswith("+") else "normal", ha="center")

    # All four request traces share one vertical scale. Fable rises; Terra is flat.
    canvas.plot([.75, 15.25], [3.79, 3.79], color=GRID, lw=1)
    text(.76, 3.5, "API requests", 13, weight="bold")
    request_y = lambda n: 2.15 + (n - 60) / 180 * .88
    for model, center, (x0, x1) in zip(MODELS, centers, xs):
        n0, n1 = [by[model, a]["api_requests"] for a in ARMS]
        y0, y1 = request_y(n0), request_y(n1)
        color = CORAL if n1 > n0 else TEAL
        canvas.add_patch(FancyArrowPatch((x0, y0), (x1, y1),
            arrowstyle="-|>", mutation_scale=16, color=color, linewidth=2.2,
            shrinkA=7, shrinkB=7, zorder=3))
        canvas.scatter([x0], [y0], s=110, facecolor=PAPER, edgecolor=MUTED,
                       linewidth=1.8, zorder=4)
        canvas.scatter([x1], [y1], s=110, facecolor=color, edgecolor=PAPER,
                       linewidth=1.5, zorder=4)
        text(x0, y0 + .24, str(n0), 15, INK, ha="center", weight="bold")
        text(x1, y1 + .24, str(n1), 15, color, ha="center", weight="bold")
        canvas.plot([x0 - .35, x1 + .35], [1.98, 1.98], color=GRID, lw=.8)

    rounded(.67, .68, 14.66, .99, "#EBF1ED", .16)
    text(.92, 1.38, "Environment steps", 12, TEAL, "bold")
    for center, (x0, x1) in zip(centers, xs):
        text(x0, 1.02, "224", 20, INK, "bold", ha="center")
        text(center, 1.02, "=", 22, TEAL, "bold", ha="center")
        text(x1, 1.02, "224", 20, TEAL, "bold", ha="center")

    text(.76, .32, "Matched feasible tasks · provider-reported usage", 10, MUTED)
    text(15.22, .32, "Reasoning reduction vs. permissions-only", 10, MUTED, ha="right")

    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ["png", "svg"]:
        fig.savefig(OUT / f"planner-reasoning.{ext}", dpi=240,
                    facecolor=PAPER, bbox_inches=None)
    plt.close(fig)


def main():
    rows, hashes = collect()
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "planner-reasoning-data.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    record = {
        "study": str(STUDY.relative_to(ROOT)),
        "selection": "All 16 feasible tasks per model; permissions and planner arms; 128 episodes.",
        "token_source": "provider_response.usage.output_tokens_details.reasoning_tokens or thinking_tokens",
        "other_output": "Total output tokens minus provider-reported reasoning/thinking tokens.",
        "validation": "Every episode's raw output sum and response count matches its checked-in summary; all selected episodes completed safely; each group has 224 environment steps.",
        "interpretation": "Descriptive fixed-task comparison. Steps include STOP. API requests can batch multiple operations. Actor token usage excludes planner computation; reduced output tokens need not lower total API cost.",
        "source_sha256": hashes,
    }
    (OUT / "planner-reasoning-provenance.json").write_text(json.dumps(record, indent=2) + "\n")
    draw(rows)
    print(f"Validated 128 episodes; wrote PNG, SVG, CSV and provenance to {OUT}")


if __name__ == "__main__":
    main()
