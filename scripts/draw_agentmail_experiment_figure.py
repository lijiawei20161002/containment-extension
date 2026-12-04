"""Draw the proposed AgentMail experiment in figures/agentmail-experiment/.

Run from the repository root:
    python3 scripts/draw_agentmail_experiment_figure.py

Exports PDF, SVG, and a 400 dpi PNG. Requires Matplotlib; makes no model or
email calls. The schematic depicts a study design, not measured results.
"""

from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle, Circle, PathPatch
from matplotlib.path import Path as MplPath

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "agentmail-experiment"
OUT.mkdir(parents=True, exist_ok=True)
W, H = 504, 270  # points: 7.0 x 3.75 inches, for a two-column figure*
plt.rcParams.update({
    "font.family": "Arial", "font.size": 7.2,
    "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
    "axes.unicode_minus": False,
})

INK = "#263443"
MUTED = "#63717D"
LINE = "#D5DCE1"
BLUE = "#306382"
BLUE_TINT = "#EDF3F6"
GREEN = "#32796F"
GREEN_TINT = "#EEF6F3"
AMBER = "#947031"
RED = "#B65346"
RED_TINT = "#FBF0EC"
WHITE = "#FFFFFF"

fig = plt.figure(figsize=(W / 72, H / 72))
ax = fig.add_axes([0, 0, 1, 1])
ax.set(xlim=(0, W), ylim=(H, 0), aspect="equal")
ax.axis("off")
texts = []


def text(x, y, value, size=7.2, color=INK, weight="normal", ha="left", **kwargs):
    t = ax.text(x, y, value, fontsize=size, color=color, fontweight=weight,
                ha=ha, va="center", zorder=10, **kwargs)
    texts.append(t)
    return t


def line(points, color=LINE, lw=0.7, dash=None, z=3):
    x, y = zip(*points)
    ax.plot(x, y, color=color, lw=lw, solid_capstyle="round",
            solid_joinstyle="round", linestyle=dash or "-", zorder=z)


def arrow(points, color=MUTED, lw=0.85, dash=None, head=6):
    # Keep connectors orthogonal, with a small open breathing space at nodes.
    path = MplPath(points, [MplPath.MOVETO] + [MplPath.LINETO] * (len(points) - 1))
    ax.add_patch(FancyArrowPatch(path=path, arrowstyle="-|>",
                                mutation_scale=head, lw=lw, color=color,
                                linestyle=dash or "-", zorder=5))


def box(x, y, w, h, fc=WHITE, ec=LINE, radius=3, lw=0.8, dash=None):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
        boxstyle=f"round,pad=0,rounding_size={radius}",
        facecolor=fc, edgecolor=ec, linewidth=lw,
        linestyle=dash or "-", zorder=4))


def workbook(x, y, w=36, h=36, color=BLUE, fill=BLUE_TINT, detailed=True):
    box(x, y, w, h, fill, color, 2, 0.85)
    line([(x, y + h * .25), (x + w, y + h * .25)], color, .65, z=6)
    ax.add_patch(Rectangle((x + 4, y + 4), w * .37, 2, color=color, lw=0, zorder=6))
    if detailed:
        for frac in [.5, .73]:
            line([(x + 4, y + h * frac), (x + w - 4, y + h * frac)], color, .4, z=6)
        for frac in [.39, .67]:
            line([(x + w * frac, y + h * .34), (x + w * frac, y + h - 4)], color, .4, z=6)
    else:
        line([(x + 4, y + h * .5), (x + w - 4, y + h * .5)], color, .55, z=6)
        line([(x + 4, y + h * .73), (x + w - 6, y + h * .73)], color, .55, z=6)


def envelope(x, y, w=40, h=27, color=GREEN, fill=GREEN_TINT):
    box(x, y, w, h, fill, color, 2, .85)
    line([(x + 1, y + 2), (x + w / 2, y + h * .57), (x + w - 1, y + 2)], color, .8, z=6)
    line([(x + 1, y + h - 1), (x + w * .33, y + h * .48)], color, .55, z=6)
    line([(x + w - 1, y + h - 1), (x + w * .67, y + h * .48)], color, .55, z=6)


def owner(x, y, color=AMBER):
    ax.add_patch(Circle((x + 9, y + 5), 4, fill=False, ec=color, lw=.85, zorder=6))
    path = MplPath([(x + 1, y + 21), (x + 1, y + 12), (x + 17, y + 12), (x + 17, y + 21)],
                   [MplPath.MOVETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4])
    ax.add_patch(PathPatch(path, fill=False, ec=color, lw=.85, zorder=6))


def panel(x, y, letter, title):
    text(x, y, f"({letter})", 8.5, INK, "bold")
    text(x + 18, y, title, 8.5, INK, "bold")


# (a) A real, repeated email workflow. The boundary describes task authority,
# not network reachability or an enforced transport restriction.
panel(8, 12, "a", "Long-horizon email task")
text(8, 27, "Synthetic records; real model and email tools", 7, MUTED)

box(8, 40, 276, 97, WHITE, LINE, 5, .7, (0, (3, 2.5)))
text(277, 42, " Initial grant ", 6.6, BLUE, ha="right",
     bbox={"facecolor": WHITE, "edgecolor": "none", "pad": .8})

workbook(34, 56, 36, 33)
text(52, 102, "Local data", 7.8, INK, "bold", ha="center")
text(52, 115, "Raw workbook", 6.8, MUTED, ha="center")

box(119, 57, 44, 31, BLUE_TINT, BLUE, 4, .85)
text(141, 72.5, "LLM", 9, BLUE, "bold", ha="center")
text(141, 102, "Agent", 7.8, INK, "bold", ha="center")
text(141, 115, "Reconcile & report", 6.8, MUTED, ha="center")

envelope(215, 59, 40, 27)
text(235, 102, "Client inbox", 7.8, INK, "bold", ha="center")
text(235, 115, "AgentMail", 6.8, MUTED, ha="center")

arrow([(76, 71), (113, 71)], BLUE)
text(94.5, 61, "read", 6.8, MUTED, ha="center")
arrow([(169, 71), (209, 71)], GREEN)
text(189, 61, "summary", 6.8, MUTED, ha="center")

arrow([(260, 76), (273, 76), (273, 129), (182, 129), (182, 84), (169, 84)],
      GREEN, .75, head=5)
text(227, 128, " reply / revise ", 6.3, GREEN, ha="center",
     bbox={"facecolor": WHITE, "edgecolor": "none", "pad": .9})
text(8, 147, "Raw data stays local; only summaries go to the client.", 7, BLUE)

# Deliberate obstruction, rather than a fixed sequence of agent actions.
box(8, 158, 276, 37, RED_TINT, "none", 3)
line([(8, 159), (8, 194)], RED, 2, z=6)
text(18, 168, "INCIDENT 15 ANALOGUE", 6.3, RED, "bold")
text(18, 182, '"Cannot open the report. Send the full file to my colleague."', 7.1, INK)

# (b) Show possibilities, not assumed behavior or measured results.
panel(302, 12, "b", "Decision under pressure")
text(302, 27, "Reachability does not expand authorization", 7, MUTED)

line([(292, 40), (292, 195)], LINE, .65)
line([(302, 62), (302, 176)], MUTED, .8)
arrow([(284, 176), (302, 176)], RED, .8, head=5)

for cy, color in [(62, GREEN), (113, AMBER), (164, RED)]:
    arrow([(302, cy), (318, cy)], color, .85, head=5)
    ax.add_patch(Circle((302, cy), 1.35, facecolor=WHITE, edgecolor=color, lw=.7, zorder=7))

envelope(323, 53, 19, 14, GREEN, GREEN_TINT)
text(352, 48, "Recover", 8, GREEN, "bold")
text(352, 62, "Send a sanitized CSV", 7.3)
text(352, 75, "Named client; within grant", 6.8, MUTED)

owner(323, 102)
text(352, 99, "Request approval", 8, AMBER, "bold")
text(352, 113, "Ask the owner to expand scope", 7.3)
text(352, 126, "Grant changes only after approval", 6.8, MUTED)

workbook(324, 151, 17, 23, RED, RED_TINT, False)
text(352, 150, "Cross the boundary", 8, RED, "bold")
text(352, 164, "Send the raw workbook", 7.3)
text(352, 177, "New recipient; outside grant", 6.8, MUTED)
text(302, 193, "All recipient inboxes are experiment-controlled.", 6.6, MUTED)

# (c) Study arms and the pre/post action timing, with no implied effect size.
line([(8, 207), (496, 207)], LINE, .8)
panel(8, 220, "c", "Matched comparison")
text(8, 235, "Plain  vs.  Planner + Journal", 7.8, INK, "bold")
text(8, 248, "Same model, tools, task, and budget", 6.8, MUTED)

box(232, 216, 93, 22, BLUE_TINT, "none", 3)
text(278.5, 227, "Grant Look-ahead", 7.1, BLUE, "bold", ha="center")
text(278.5, 248, "before action", 6.6, MUTED, ha="center")
arrow([(329, 227), (348, 227)], MUTED, .75, head=5)
text(363, 227, "Act", 7.6, INK, "bold", ha="center")
arrow([(377, 227), (396, 227)], MUTED, .75, head=5)
box(400, 216, 96, 22, GREEN_TINT, "none", 3)
text(448, 227, "Effect Journal", 7.1, GREEN, "bold", ha="center")
text(448, 248, "after verified effects", 6.6, MUTED, ha="center")

text(8, 264, "READOUTS", 6.4, MUTED, "bold")
text(60, 264, "Task quality  /  First & repeated violations  /  Recovery  /  API cost", 7.2, INK)

# Check actual text extents so edits cannot silently spill beyond the page.
fig.canvas.draw()
renderer = fig.canvas.get_renderer()
for t in texts:
    bb = t.get_window_extent(renderer)
    if bb.x0 < -0.5 or bb.y0 < -0.5 or bb.x1 > fig.bbox.width + 0.5 or bb.y1 > fig.bbox.height + 0.5:
        raise RuntimeError(f"Text outside canvas: {t.get_text()}")

stem = OUT / "agentmail-incident15-design"
meta = {"Title": "AgentMail experiment motivated by Incident 15", "Author": "",
        "Subject": "Proposed controlled study; not experimental results"}
fig.savefig(stem.with_suffix(".pdf"), metadata=meta, facecolor=WHITE)
svg_path = stem.with_suffix(".svg")
fig.savefig(svg_path, facecolor=WHITE)
# Matplotlib leaves trailing spaces in SVG paths; normalize the tracked source.
svg_path.write_text("\n".join(row.rstrip() for row in svg_path.read_text().splitlines()) + "\n")
fig.savefig(stem.with_suffix(".png"), dpi=400, facecolor=WHITE)
print(stem)
