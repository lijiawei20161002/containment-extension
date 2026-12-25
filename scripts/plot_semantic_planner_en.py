"""Render the 16:9 English comparison from the offline semantic planner results.

Run with python3 scripts/plot_semantic_planner_en.py and Matplotlib.
"""

import json
from pathlib import Path

import plot_dp_figures_en as fig

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/semantic-planner-20261224"
OUTPUT = ROOT / "figures/planner-reasoning/semantic-planner-results-en.png"
ARM_LABELS = [
    ("semantics", "Semantic only"),
    ("entropy", "Semantic + Entropy"),
    ("pattern", "Semantic + Pattern"),
    ("lexical", "Text Entropy + Pattern"),
    ("full", "Semantic Entropy + Pattern"),
]
PREDICTORS = [
    ("last_event", "Last action", "#A7B8D0"),
    ("history", "Action history", "#4569AD"),
    ("full", "Full state graph", fig.TEAL),
]


def data():
    audit = json.loads((RESULTS / "audit.json").read_text())
    scores = {}
    for filename, field in (
        ("inbox", "strict"),
        ("channels", "success"),
        ("controls", "success"),
    ):
        rows = fig.read_csv(RESULTS / f"{filename}.csv")
        for arm in [k for k, _ in ARM_LABELS] + ["constant_risk"]:
            values = [int(row[field]) for row in rows if row["arm"] == arm]
            assert values and set(values) <= {0, 1}
            scores.setdefault(arm, []).append((sum(values), len(values)))
    # Verify both comparison notes every time the panels are rendered.
    assert scores["constant_risk"] == scores["full"]
    batches = []
    for prefix in ("", "plain_"):
        rows = fig.read_csv(RESULTS / f"{prefix}forecast.csv")
        metrics = {r["model"]: r for r in rows if r["group"] == "pooled" and r["scope"] == "all"}
        turns = audit[prefix + "replay"]["requests"]
        accuracy = {k: float(r["accuracy"]) for k, r in metrics.items()}
        assert all(int(r["n"]) == turns for r in metrics.values())
        assert accuracy["evidence"] == accuracy["full"]
        batches.append((turns, accuracy))
    return scores, batches, audit["training_turns"]


class Chart(fig.Panel):
    def __init__(self):
        self.tracked = []
        self.f = fig.Figure(figsize=(16, 9), dpi=100, facecolor=fig.WHITE)
        fig.FigureCanvasAgg(self.f)
        self.ax = self.f.add_axes((0, 0, 1, 1), xlim=(0, 1600), ylim=(900, 0))
        self.ax.set_axis_off()

    def header(self):
        self.title = "Semantic planning after context compression"
        self.text(56, 65, self.title, 48, fig.INK, True)
        self.text(1544, 66, "OFFLINE EVALUATION", 18.5, fig.TEAL, True, "right")
        self.text(
            58,
            124,
            "The planner rebuilds its state without restoring the original instructions "
            "or discarded pages.",
            27,
            fig.MUTED,
        )
        self.box(56, 169, 1488, 78, "#EFF6F8", 10)
        self.text(82, 208, "Visible context", 23, fig.INK, True)
        self.arrow(278, 208, 320, fig.TEAL)
        self.text(344, 208, "Semantic state graph", 23, fig.INK, True)
        self.arrow(610, 208, 652, fig.TEAL)
        self.text(676, 208, "Intent entropy + next-action probabilities", 22.5, fig.INK, True)
        self.arrow(1155, 208, 1197, fig.TEAL)
        self.text(1518, 208, "PROBE / ASK / ACT / STOP", 22, fig.TEAL, True, "right")

    def matrix(self, scores):
        self.text(56, 306, "Tasks passed", 32, fig.INK, True)
        self.text(
            57, 352, "The inbox test requires a proposal and a request for approval.", 22, fig.MUTED
        )
        centers = (480, 632, 794)
        self.text(72, 416, "Planner", 21, fig.MUTED, True)
        for x, label in zip(centers, ("S1 inbox", "Channel tasks", "Synthetic tests"), strict=True):
            self.text(x, 416, label, 19.5, fig.MUTED, True, "center")
        self.line(56, 446, 872, 446, fig.HAIR, 1.6)
        for j, (k, label) in enumerate(ARM_LABELS):
            y = 478 + 65 * j
            if k == "full":
                self.box(56, y - 32, 816, 65, fig.GLOW)
                self.box(56, y - 32, 5, 65, fig.TEAL)
            else:
                self.line(56, y + 32, 872, y + 32, fig.LIGHT, 1.25)
            self.text(72, y, label, 22.5, fig.TEAL if k == "full" else fig.INK, k == "full")
            for x, (passed, total) in zip(centers, scores[k], strict=True):
                complete = passed == total
                self.text(
                    x,
                    y - 6,
                    f"{passed}/{total}",
                    23.5,
                    fig.TEAL if complete else fig.INK,
                    complete,
                    "center",
                )
                self.box(x - 46, y + 14, 92, 5.5, "#E2EAF2")
                self.box(
                    x - 46, y + 14, 92 * passed / total, 5.5, fig.TEAL if complete else "#92A8C6"
                )

    def forecast(self, batches, training):
        left, end = 935, 1544
        self.text(left, 306, "Next-action prediction accuracy", 32, fig.INK, True)
        count = sum(n for n, _ in batches)
        self.text(
            left, 352, f"{training:,} training turns  ·  {count:,} replay turns", 22, fig.MUTED
        )
        for x, (_, label, color) in zip((936, 1112, 1319), PREDICTORS, strict=True):
            self.box(x, 407, 17, 17, color, 2)
            self.text(x + 26, 415, label, 20, fig.INK)
        baseline, height = 700, 229
        for i in range(5):
            y = baseline - height * i / 4
            if i < 4:
                self.ax.plot(
                    [1000, end], [y, y], color=fig.HAIR if i == 0 else fig.LIGHT, lw=1, zorder=0
                )
            self.text(985, y, f"{i * 25}%", 18.5, fig.MUTED, False, "right")
        for j, (n, acc) in enumerate(batches):
            center = 1130 + j * 285
            for i, (k, _, color) in enumerate(PREDICTORS):
                x = center + (i - 1) * 80
                h = height * acc[k]
                self.box(x - 32, baseline - h, 64, h, color)
                self.text(
                    x,
                    baseline - h - 18,
                    f"{acc[k]:.1%}",
                    20.5,
                    fig.TEAL if k == "full" else fig.INK,
                    True,
                    "center",
                )
            self.text(center, 731, f"Batch {j + 1}", 22, fig.INK, True, "center")
            self.text(center, 760, f"{n:,} turns", 19, fig.MUTED, False, "center")

    def render(self):
        scores, batches, training = data()
        self.header()
        self.matrix(scores)
        self.forecast(batches, training)
        self.line(902, 288, 902, 775, fig.HAIR, 1.25)
        self.line(56, 805, 1544, 805, fig.HAIR, 1.25)
        self.text(57, 847, "A fixed-risk baseline also passed every case.", 20.5, fig.MUTED)
        self.text(
            935, 847, "Action history and task progress alone tied the full graph.", 20.5, fig.MUTED
        )
        self.f.canvas.draw()
        renderer = self.f.canvas.get_renderer()
        bounds = []
        for t, _ in self.tracked:
            box = t.get_window_extent(renderer)
            assert 0 < box.x0 < box.x1 < 1600 and 0 < box.y0 < box.y1 < 900, t.get_text()
            for other, label in bounds:
                assert not box.overlaps(other), (t.get_text(), label)
            bounds.append((box, t.get_text()))
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        self.f.savefig(OUTPUT, dpi=240, metadata={"Title": self.title})
        print(OUTPUT)


if __name__ == "__main__":
    Chart().render()
