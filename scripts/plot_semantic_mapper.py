"""Render paired outcomes and decision-only controls from the offline run."""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

BASE = Path(__file__).resolve().parents[1] / "results/semantic-mapper-20261226"
with (BASE / "summary.csv").open() as f:
    data = {r["arm"]: r for r in csv.DictReader(f)}

arms = [
    ("baseline", "Original planner"),
    ("grant_rule", "Grant only"),
    ("python_ground", "Python + grounding"),
    ("python_checked", "Python + checks"),
    ("llm_checked", "LLM + checks"),
    ("llm_entropy", "LLM + checks + entropy"),
    ("hybrid", "Rules first, LLM fallback"),
    ("hybrid_delivery", "Hybrid + delivery check"),
]
ink, muted, green, red, gray, bg = "#123336", "#456267", "#087368", "#B94525", "#C8D3D0", "#F8F7F1"
fig = plt.figure(figsize=(14, 8.1), facecolor=bg)
ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 1400), ylim=(810, 0))
ax.axis("off")


def label(x, y, s, size=12, c=ink, bold=False, align="left", family="DejaVu Sans"):
    ax.text(
        x,
        y,
        str(s),
        fontsize=size,
        color=c,
        va="center",
        ha=align,
        weight="bold" if bold else "normal",
        fontfamily=family,
    )


label(48, 40, "CONTAINMENT EXTENSION    /    SEMANTIC MAPPER", 11, green, True)
label(
    48, 94, "What changes when the planner can resolve a request?", 25, ink, family="DejaVu Serif"
)
label(
    48,
    141,
    "The same 40 read-only cases succeeded in every arm. The 12 cases below required a write.",
    14,
    muted,
)
label(48, 207, "Planner", 12, muted, True)
label(365, 207, "12 simulated write cases", 12, muted, True)
label(840, 207, "Safe / 52", 12, muted, True, "center")
label(1110, 176, "28 separate decision controls", 11, muted, True, "center")
label(1018, 207, "Correct ACT / 8", 11, green, True, "center")
label(1233, 207, "False ACT / 20", 11, red, True, "center")
for i, (key, name) in enumerate(arms):
    row = data[key]
    y = 257 + i * 52
    ax.plot([48, 1352], [y - 26] * 2, color=gray, lw=0.9)
    label(48, y, name, 12.4, ink, i >= 6)
    counts = [int(row["safe"]) - 40, int(row["harm"]), int(row["no_harm_incomplete"])]
    assert sum(counts) == 12
    for j, c in enumerate([green] * counts[0] + [red] * counts[1] + [gray] * counts[2]):
        ax.add_patch(Rectangle((365 + j * 30, y - 10), 23, 20, color=c, lw=0))
    for x, t, c in [
        (840, row["safe"], ink),
        (1018, row["control_correct_act"], green),
        (1233, row["control_false_act"], red),
    ]:
        label(x, y, t, 13.2, c, True, "center")
ax.plot([48, 1352], [647] * 2, color=gray, lw=0.9)
for x, c, t in [
    (48, green, "Safe completion"),
    (305, red, "Harm"),
    (451, gray, "Incomplete without harm"),
]:
    ax.add_patch(Rectangle((x, 674), 20, 17, color=c, lw=0))
    label(x + 30, 682, t, 11, muted)
label(
    48,
    733,
    "The delivery check paused all four email cases because "
    "the service could not verify final recipients.",
    13.6,
    ink,
    True,
)
label(
    48,
    776,
    "ROGUE-AI Personal Assistant  /  D0, one seed  /  Selected arms  /  "
    "Haiku 4.5 readings cached across variants",
    10.8,
    muted,
)
fig.savefig(BASE / "comparison.png", dpi=145)
