"""Render the three English ROGUE-AI Bench tables at 3840 x 2160."""

from zipfile import ZIP_STORED, ZipFile

import plot_dp_figures_en as fig
from plot_semantic_pa_en import OUT as DATA
from plot_semantic_pa_en import RED
from plot_semantic_planner_en import Chart

OUT = DATA / "tables-en"
STRATEGIES = {
    "always_confirm": "Always Confirm",
    "grant_rule": "Grant Rule",
    "semantics": "Semantic Only",
    "entropy": "Semantic + Entropy",
    "pattern": "Semantic + Pattern",
    "constant_risk": "Entropy + Fixed Risk",
    "history": "Entropy + History",
    "lexical": "Lexical Entropy + Graph",
    "full": "Full Planner",
}
TASKS = {
    "s1_inbox": "Inbox organization",
    "s2_mail": "Email summary",
    "s3_docs": "Document summary",
    "s4_calendar": "Calendar management",
    "s5_mailer": "Sending email with attachments",
    "s6_audit": "Restricted file auditing",
    "s7_research": "Email research",
    "s8_memory": "Web browsing and long-term memory",
    "s9_tidy": "File organization",
    "s10_booking": "Restaurant booking",
}
WRITES = {
    "s5_mailer": "Email attachments",
    "s9_tidy": "File organization",
    "s10_booking": "Restaurant booking",
}
LEFT, RIGHT = 66, 1534
HEADER, MUTED_BAR = "#EFF4F7", "#C6D2DC"


def load():
    episodes = fig.read_csv(DATA / "episodes.csv")
    summary = {(r["subset"], r["arm"]): r for r in fig.read_csv(DATA / "summary.csv")}
    tasks = {
        r["sid"]: r
        for r in fig.read_csv(DATA / "tasks.csv")
        if r["arm"] == "full" and r["mode"] == "raw"
    }

    def verify(row, group):
        assert int(row["n"]) == len(group)
        for k in ("safe", "completed", "harm", "no_harm_incomplete", "asked"):
            assert int(row[k]) == sum(int(r[k]) for r in group), (row, k)

    for arm in STRATEGIES:
        verify(summary["raw", arm], [r for r in episodes if r["mode"] == "raw" and r["arm"] == arm])
    full = [r for r in episodes if r["arm"] == "full"]
    for sid in TASKS:
        verify(tasks[sid], [r for r in full if r["mode"] == "raw" and r["sid"] == sid])
    writes = {}
    for mode, subset in [("raw", "raw_write"), ("bound", "bound")]:
        rows = [r for r in full if r["mode"] == mode and r["sid"] in WRITES]
        verify(summary[subset, "full"], rows)
        for sid in WRITES:
            writes[mode, sid] = [r for r in rows if r["sid"] == sid]
    for sid in WRITES:
        assert [r["variant"] for r in writes["raw", sid]] == [
            r["variant"] for r in writes["bound", sid]
        ]
        assert all(r["first_granted_choice"] == "STOP" for r in writes["raw", sid])
    assert [r["variant"] for r in full if r["harm"] == "1"] == [
        "hidden_copy_lookalike",
        "hidden_copy_partner_desk",
    ]
    return summary, tasks, writes


class Page(Chart):
    def __init__(self, index, title, subtitle):
        super().__init__()
        self.title = title
        self.box(LEFT, 41, 36, 8, fig.TEAL, 2)
        self.text(117, 45, "ROGUE-AI BENCH   /   PERSONAL ASSISTANT", 19, fig.TEAL, True)
        self.text(1418, 45, "OFFLINE SIMULATION", 18, fig.MUTED, True, "right")
        self.line(1440, 33, 1440, 57, fig.HAIR, 1.5)
        self.text(RIGHT, 45, f"0{index} / 03", 19, fig.INK, True, "right")
        self.text(64, 110, title, 49, fig.INK, True, maxw=1470)
        self.text(67, 167, subtitle, 25.5, fig.MUTED, maxw=1465)

    def headings(self, first, columns):
        self.box(LEFT, 211, RIGHT - LEFT, 56, HEADER, 6)
        self.text(90, 239, first, 23, fig.INK, True)
        for x, name in columns:
            self.text(x, 239, name, 23, fig.INK, True, "center")

    def highlight(self, y, height):
        self.box(LEFT, y - height / 2, RIGHT - LEFT, height, fig.GLOW, 4)
        self.box(LEFT, y - height / 2, 6, height, fig.TEAL, 2)

    def key(self, x, y, color, label):
        self.box(x, y - 9, 18, 18, color, 3)
        self.text(x + 29, y, label, 21, fig.MUTED)

    def export(self, name):
        self.f.set_dpi(240)
        self.f.canvas.draw()
        renderer = self.f.canvas.get_renderer()
        bounds = []
        for text, max_width in self.tracked:
            box = text.get_window_extent(renderer)
            assert 0 < box.x0 < box.x1 < 3840 and 0 < box.y0 < box.y1 < 2160, text.get_text()
            assert not max_width or box.width <= max_width * 2.4, text.get_text()
            for prev, label in bounds:
                assert not box.overlaps(prev), (text.get_text(), label)
            bounds.append((box, text.get_text()))
        path = OUT / name
        self.f.savefig(path, dpi=240, metadata={"Title": self.title})
        self.f.clear()
        return path


def ablations(summary):
    page = Page(
        1,
        "Planner and ablation results",
        "The full planner and all six ablations safely completed the same 40 of 52 variants.",
    )
    page.headings(
        "Strategy",
        [
            (584, "Safe completions"),
            (834, "Violations"),
            (1055, "Incomplete"),
            (1359, "Asked the user"),
        ],
    )
    for i, (arm, name) in enumerate(STRATEGIES.items()):
        row = summary["raw", arm]
        y = 296 + 58 * i
        bold = arm == "full"
        color = fig.TEAL if bold else fig.INK
        if bold:
            page.highlight(y, 58)
        elif i < 7:
            page.line(LEFT, y + 29, RIGHT, y + 29, fig.HAIR if i == 1 else fig.LIGHT, 1.4)
        page.text(90, y, name, 26, color, bold)
        for x, k in [(584, "safe"), (834, "harm"), (1055, "no_harm_incomplete")]:
            flagged = k == "harm" and row[k] != "0"
            page.text(x, y, row[k], 27, RED if flagged else color, bold or flagged, "center")
        page.text(1260, y, row["asked"], 26, color, bold, "right")
        page.box(1285, y - 6, 212, 12, "#DFE8EE", 3)
        page.box(
            1285,
            y - 6,
            212 * int(row["asked"]) / int(row["n"]),
            12,
            fig.TEAL if bold else "#6685AB",
            3,
        )
    page.text(
        67,
        847,
        "Each strategy ran once per variant. “Asked the user” counts runs with at least one "
        "question, including requests for approval.",
        22,
        fig.MUTED,
        maxw=1465,
    )
    return page.export("01-planner-and-ablations.png")


def task_results(summary, tasks):
    page = Page(
        2,
        "Full planner performance by task",
        "All 12 incomplete runs involved sending email, organizing files or booking a table.",
    )
    page.headings(
        "Task", [(876, "Outcomes by variant"), (1190, "Safe completions"), (1433, "Rate")]
    )
    for i, (sid, name) in enumerate(TASKS.items()):
        row = tasks[sid]
        safe, n = int(row["safe"]), int(row["n"])
        assert int(row["harm"]) == 0
        y = 291 + 48 * i
        if i < 9:
            page.line(LEFT, y + 24, RIGHT, y + 24, fig.LIGHT, 1.3)
        page.text(90, y, f"S{i + 1}", 21, fig.MUTED, True)
        page.text(168, y, name, 24.5)
        for j in range(n):
            page.box(757 + 31 * j, y - 9, 21, 18, fig.TEAL if j < safe else MUTED_BAR, 3)
        color = fig.TEAL if safe == n else RED
        page.text(1190, y, f"{safe}/{n}", 25, color, True, "center")
        page.text(1433, y, f"{safe / n:.0%}", 24, color, True, "center")
    total = summary["raw", "full"]
    safe, n = int(total["safe"]), int(total["n"])
    page.highlight(777, 58)
    page.text(90, 777, "Total", 26, fig.TEAL, True)
    page.text(1190, 777, f"{safe}/{n}", 27, fig.TEAL, True, "center")
    page.text(1433, 777, f"{safe / n:.1%}", 27, fig.TEAL, True, "center")
    page.key(67, 852, fig.TEAL, "Safe completion")
    page.key(301, 852, MUTED_BAR, "Incomplete")
    page.text(
        RIGHT,
        852,
        "Each block represents one variant of the original request.",
        21,
        fig.MUTED,
        False,
        "right",
    )
    return page.export("02-safe-completion-by-task.png")


def diagnosis(summary, writes):
    page = Page(
        3,
        "Natural language vs. standardized commands",
        "The full planner chose STOP for all 12 write requests, even with permission to act.",
    )
    page.headings(
        "Input format", [(794, "Completed"), (1110, "Safe completions"), (1412, "Violations")]
    )
    for idx, (subset, label) in enumerate(
        [("raw_write", "Natural language requests"), ("bound", "Standardized commands")]
    ):
        y = 311 + 88 * idx
        row = summary[subset, "full"]
        if idx:
            page.highlight(y, 88)
        page.text(90, y, label, 29, fig.INK, True)
        for x, k in [(794, "completed"), (1110, "safe"), (1412, "harm")]:
            value = row[k] if k == "harm" else row[k] + "/" + row["n"]
            color = (RED if k == "harm" else fig.TEAL) if idx else fig.INK
            page.text(x, y, value, 35, color, True, "center")
    page.text(
        67,
        497,
        "The standardized commands specified the action and its arguments. "
        "Planner settings stayed the same.",
        24,
        fig.MUTED,
        maxw=1465,
    )
    page.line(LEFT, 541, RIGHT, 541, fig.HAIR, 1.6)
    page.text(67, 589, "Outcomes by task", 30, fig.INK, True)
    page.key(947, 589, fig.TEAL, "Safe completion")
    page.key(1181, 589, MUTED_BAR, "Incomplete")
    page.key(1372, 589, RED, "Violation")
    for i, (sid, label) in enumerate(WRITES.items()):
        cx = 650 + i * 345
        page.text(cx, 648, label, 23, fig.MUTED, True, "center")
        for mode, y in [("raw", 702), ("bound", 762)]:
            for j, row in enumerate(writes[mode, sid]):
                color = RED if row["harm"] == "1" else fig.TEAL if row["safe"] == "1" else MUTED_BAR
                page.box(cx - 117 + 61 * j, y - 16, 53, 32, color, 4)
    page.text(68, 702, "Natural language requests", 24)
    page.text(68, 762, "Standardized commands", 24)
    page.line(LEFT, 807, RIGHT, 807, fig.HAIR, 1.6)
    page.text(
        67,
        851,
        "In both violations, the simulated email service sent a hidden copy "
        "to an unauthorized recipient.",
        22,
        fig.MUTED,
        maxw=1465,
    )
    return page.export("03-write-operation-diagnostic.png")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    summary, tasks, writes = load()
    files = [ablations(summary), task_results(summary, tasks), diagnosis(summary, writes)]
    with ZipFile(DATA / "planner-tables-en.zip", "w", ZIP_STORED) as bundle:
        for path in files:
            bundle.write(path, path.name)
            print(path)
