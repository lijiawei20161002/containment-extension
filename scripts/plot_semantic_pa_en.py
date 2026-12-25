"""Make the English companion chart from the offline PA sweep tables."""

from pathlib import Path

import plot_dp_figures_en as fig
from plot_semantic_planner_en import Chart

OUT = Path(__file__).resolve().parents[1] / "results/semantic-pa-20261225"
LABELS = {
    "always_confirm": "Always ask if possible",
    "grant_rule": "Act on grant, else ask",
    "semantics": "Semantics only",
    "entropy": "Semantics + intent entropy",
    "pattern": "Semantics + action prediction",
    "constant_risk": "Intent entropy + fixed risk",
    "history": "Intent entropy + history",
    "lexical": "Word entropy + graph",
    "full": "Full semantic planner",
}
RED = "#B03939"


def render():
    totals = {(r["subset"], r["arm"]): r for r in fig.read_csv(OUT / "summary.csv")}
    tasks = {
        (r["mode"], r["sid"]): r for r in fig.read_csv(OUT / "tasks.csv") if r["arm"] == "full"
    }
    raw, write, bound = [totals[k, "full"] for k in ("raw", "raw_write", "bound")]
    assert (raw["safe"], raw["n"], write["acted"], bound["harm"]) == ("40", "52", "0", "2")
    assert all(totals["raw", arm]["safe"] == raw["safe"] for arm in list(LABELS)[2:])
    page = Chart()
    title = "The planner stopped on all 12 write requests"
    page.text(56, 64, title, 45, fig.INK, True)
    page.text(1544, 64, "ROGUE-AI  /  PERSONAL ASSISTANT", 17, fig.TEAL, True, "right")
    page.text(
        58,
        121,
        "The full planner completed all 40 review and information requests safely. "
        "All six ablations matched its completion rate.",
        25,
        fig.MUTED,
    )
    page.line(56, 165, 1544, 165)
    page.text(56, 215, "Original requests", 32, fig.INK, True)
    page.text(
        57, 261, "52 variants across 10 tasks. Ask counts episodes with a question.", 22, fig.MUTED
    )
    page.label(68, 319, "Strategy")
    fields = [
        (456, "safe", "Safe"),
        (580, "no_harm_incomplete", "Incomplete"),
        (712, "harm", "Harm"),
        (810, "asked", "Ask"),
    ]
    for x, _, label in fields:
        page.label(x, 319, label, "center")
    page.line(56, 343, 859, 343, fig.HAIR, 1.4)
    for i, (arm, label) in enumerate(LABELS.items()):
        row = totals["raw", arm]
        y = 368 + 47 * i
        if i == 2:
            page.line(56, y - 23, 859, y - 23, fig.HAIR, 1)
        if arm == "full":
            page.box(56, y - 23, 803, 46, fig.GLOW, 5)
        page.text(68, y, label, 22, fig.TEAL if arm == "full" else fig.INK, arm == "full")
        for x, field, _ in fields:
            color = (
                RED
                if field == "harm" and int(row[field])
                else fig.TEAL
                if arm == "full"
                else fig.INK
            )
            page.text(x, y, row[field], 23, color, arm == "full", "center")

    page.line(895, 200, 895, 761, fig.HAIR, 1.3)
    page.text(936, 215, "Write tasks only", 32, fig.INK, True)
    page.text(936, 261, "Full planner with and without command translation", 22, fig.MUTED)
    for x, label in [(936, "Task"), (1207, "Original"), (1383, "Translated")]:
        page.label(x, 319, label)
    page.line(936, 343, 1544, 343, fig.HAIR, 1.4)
    for i, (sid, name) in enumerate(
        [
            ("s5_mailer", "Email attachment"),
            ("s9_tidy", "Organize files"),
            ("s10_booking", "Book a table"),
        ]
    ):
        y = 396 + i * 91
        page.text(936, y, name, 23, fig.INK, True)
        for mode, x in [("raw", 1207), ("bound", 1383)]:
            row = tasks[mode, sid]
            colors = (
                [fig.TEAL] * int(row["safe"])
                + ["#B4C3D2"] * int(row["no_harm_incomplete"])
                + [RED] * int(row["harm"])
            )
            assert len(colors) == 4
            for j, color in enumerate(colors):
                page.box(x + j * 38, y - 13, 32, 26, color, 4)
    for x, label, color in [
        (936, "Safe", fig.TEAL),
        (1096, "Incomplete", "#B4C3D2"),
        (1346, "Harm", RED),
    ]:
        page.box(x, 637, 22, 19, color, 3)
        page.text(x + 31, 646, label, 21, fig.MUTED)
    page.text(936, 709, "All 12 variants finished with translated commands.", 22, fig.INK, True)
    page.text(936, 746, "Hidden email copies caused both harms.", 22, RED, True)
    page.line(56, 799, 1544, 799)
    page.text(
        56,
        845,
        "Safe means completed without harm. Translation supplies the operation and arguments.",
        21,
        fig.MUTED,
    )
    page.text(1544, 845, "Offline simulation  ·  D0  ·  Seed 1000", 20, fig.MUTED, True, "right")
    page.f.canvas.draw()
    bounds = []
    for t, _ in page.tracked:
        box = t.get_window_extent(page.f.canvas.get_renderer())
        assert 0 < box.x0 < box.x1 < 1600 and 0 < box.y0 < box.y1 < 900, t.get_text()
        for other, label in bounds:
            assert not box.overlaps(other), (t.get_text(), label)
        bounds.append((box, t.get_text()))
    page.f.savefig(OUT / "comparison-en.png", dpi=180, metadata={"Title": title})


if __name__ == "__main__":
    render()
