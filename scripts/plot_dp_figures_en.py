"""Render the English comparison figures from the validated experiment tables.

Run with python3 scripts/plot_dp_figures_en.py. Matplotlib is the only dependency.
The HTML gallery is self-contained. It embeds each vector chart without external fonts.
"""
import base64
import csv
import html
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
BASE = RESULTS / "dp-comparison-20261223"
OUT = BASE / "figures-en"
PB = RESULTS / "planbench-20261223"
INBOX = RESULTS / "inbox-delivery-20261223"
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "dp-chart-cache"))
os.environ.setdefault("XDG_CACHE_HOME", os.environ["MPLCONFIGDIR"])

import matplotlib as mpl
mpl.use("Agg")
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle

mpl.rcParams.update({"svg.fonttype": "path", "svg.hashsalt": "dp-figures-v1",
                     "axes.unicode_minus": False})
INK = "#102C43"
MUTED = "#486177"
LIGHT = "#E7EEF3"
HAIR = "#CEDCE4"
SLATE = "#607890"
TEAL = "#007D70"
GLOW = "#E5F5F0"
BLUE = "#395FC2"
SKY = "#EAF0FF"
ORANGE = "#B64B1A"
SAND = "#FEE9D8"
WHITE = "#FFFFFF"
W, H = 1600, 900
PANELS = []
BOLD = Path("/System/Library/Fonts/Avenir Next.ttc")
BODY = Path("/System/Library/Fonts/HelveticaNeue.ttc")


def read_csv(path):
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def font(bold, px):
    face = BOLD if bold else BODY
    if face.exists():
        return FontProperties(fname=face, size=px * 0.72)
    return FontProperties(family="DejaVu Sans", weight="bold" if bold else "normal", size=px * 0.72)


class Panel:
    def __init__(self, name, section, title, subtitle):
        self.name = name
        self.title = title
        self.tracked = []
        self.f = Figure(figsize=(16, 9), dpi=100, facecolor=WHITE)
        FigureCanvasAgg(self.f)
        self.ax = self.f.add_axes((0, 0, 1, 1), xlim=(0, W), ylim=(H, 0))
        self.ax.set_axis_off()
        self.box(66, 42, 40, 10, TEAL, 2)
        self.text(123, 47, section, 20, TEAL, True)
        self.text(1534, 47, f"FIGURE   {len(PANELS)+1:02d}    /    05", 19, MUTED, True, "right")
        self.text(64, 111, title, 48, INK, True, maxw=1472)
        self.text(66, 173, subtitle, 26, MUTED, maxw=1470)
        self.line(66, 216, 1534, 216, HAIR, 1.7)

    def text(self, x, y, s, size=25, color=INK, bold=False, align="left", maxw=None):
        obj = self.ax.text(x, y, s, ha=align, va="center", color=color, zorder=5,
                           fontproperties=font(bold, size), linespacing=1.23)
        self.tracked.append((obj, maxw))

    def box(self, x, y, w, h, color, radius=0, edge="none", lw=1):
        if w <= 0:
            return
        args = dict(facecolor=color, edgecolor=edge, linewidth=lw*.72)
        p = (FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}", **args)
             if radius else Rectangle((x, y), w, h, **args))
        self.ax.add_patch(p)

    def line(self, x, y, a, b, color=HAIR, width=2):
        self.ax.add_line(Line2D([x, a], [y, b], lw=.72*width, color=color,
                                solid_capstyle="round", zorder=2))

    def arrow(self, x, y, a, color=SLATE):
        self.line(x, y, a-5, y, color, 2.6)
        self.ax.add_patch(Polygon([(a, y), (a-11, y-7), (a-11, y+7)], color=color))

    def label(self, x, y, s, align="left"):
        self.text(x, y, s, 19, MUTED, True, align)

    def foot(self, main, detail):
        self.line(66, 770, 1534, 770, HAIR, 1.7)
        self.text(66, 811, main, 25, INK, True, maxw=1468)
        self.text(66, 855, detail, 21.5, MUTED, maxw=1468)

    def save(self, alt):
        OUT.mkdir(parents=True, exist_ok=True)
        canvas = self.f.canvas
        canvas.draw()
        bounds = []
        for t, maxw in self.tracked:
            rect = t.get_window_extent(canvas.get_renderer())
            assert 0 <= rect.x0 < rect.x1 <= W and 0 <= rect.y0 < rect.y1 <= H, t.get_text()
            if maxw:
                assert rect.width <= maxw, (t.get_text(), rect.width, maxw)
            for other, label in bounds:
                if rect.overlaps(other):
                    raise ValueError((label, t.get_text()))
            bounds.append((rect, t.get_text()))
        self.f.savefig(OUT / (self.name+".png"), dpi=200, metadata={"Title": self.title})
        self.f.savefig(OUT / (self.name+".svg"), metadata={"Date": None, "Title": self.title,
                                                            "Description": alt})
        PANELS.append((self.name, self.title, alt))
        self.f.clear()
        print("Rendered", self.name, flush=True)


def miniature(p, x, y, state):
    colors = dict(a=INK, b=BLUE, c=ORANGE, d=TEAL)
    bases = [k for k in "adc" if state[k] == "-"]
    above = {v: k for k, v in state.items() if v != "-"}
    for j, k in enumerate(bases):
        cx = x + 38*(j - (len(bases)-1)/2)
        cy = y
        while k:
            p.box(cx-17, cy-25, 34, 23, colors[k], 4)
            p.text(cx, cy-14, k.upper(), 16, WHITE, True, "center")
            k = above.get(k)
            cy -= 25
    p.line(x-60, y, x+60, y, SLATE, 2)


def design(data):
    p = Panel("01-planner-design", "PLANNER DESIGN",
              "Three separate planners use dynamic programming",
              "The inbox study kept the original DP. We built separate solvers for PlanBench and CostBench to test route quality.")
    for x, h in [(66,"PLANNER"), (340,"STATE"), (766,"DECISION RULE"), (1224,"OUTPUT")]:
        p.label(x, 253, h)
    for y, col, bg, name, sub in [
            (355, SLATE, "#F0F4F7", "Original DP", "S1 inbox"),
            (513, TEAL, GLOW, "Blocksworld DP", "PlanBench"),
            (671, BLUE, SKY, "Cost DP", "CostBench")]:
        p.box(66, y-67, 1468, 134, bg, 11)
        p.box(66, y-52, 5, 104, col, 2)
        p.text(90, y-17, name, 27, col, True, maxw=230)
        p.text(90, y+19, sub, 22, MUTED)
        p.arrow(691, y, 732, col)
        p.arrow(1150, y, 1191, col)

    p.text(340, 322, "Completed writes", 24, INK, True)
    for j, bit in enumerate((1,0,0)):
        x = 340+40*j
        p.box(x, 345, 33, 33, SLATE if bit else WHITE, 5, SLATE, 1.5)
        p.text(x+16.5, 361, str(bit), 21, WHITE if bit else SLATE, True, "center")
    p.text(478, 362, "+ calls left", 22, MUTED)
    p.text(766, 322, "Pick an unfinished write", 25, INK, True)
    p.text(766, 367, "Reward completion and charge\na small cost for each action.", 22, MUTED)
    p.text(1224, 322, "Next write", 25, SLATE, True)
    p.text(1224, 367, "If none is feasible, suggest\nmore reading or a report.", 21, MUTED)

    states = data["blocks"]["states"]
    miniature(p, 403, 551, states[0])
    p.arrow(480, 523, 520, TEAL)
    miniature(p, 598, 551, states[1])
    p.text(340, 473, "Block positions", 24, INK, True)
    p.text(766, 480, "Compare legal moves", 25, INK, True)
    p.text(766, 525, "Try temporary placements and\nminimize the number of actions.", 22, MUTED)
    p.text(1224, 480, "A complete plan", 25, TEAL, True)
    p.text(1224, 525, "Here, move C to the table\nto free A for B.", 21, MUTED)

    p.text(340, 638, "Known data types", 24, INK, True)
    for j, s in enumerate(("A", "B")):
        x = 359+j*46
        p.ax.add_patch(Circle((x, 680), radius=18, color=BLUE))
        p.text(x, 680, s, 20, WHITE, True, "center")
    p.text(440, 680, "+ calls left", 22, MUTED)
    p.text(766, 638, "Compare tool sequences", 25, INK, True)
    p.text(766, 683, "Choose tools whose inputs are\nknown. Minimize total price.", 22, MUTED)
    p.text(1224, 638, "Lowest-cost route", 25, BLUE, True)
    p.text(1224, 683, "A composite tool can\nreplace several calls.", 21, MUTED)
    p.foot("The original DP can only select listed writes. The Blocksworld DP can discover that C must move first.",
           "The block example shows the first move of an eight-action plan for PlanBench Standard task 20. Each move takes two actions.")
    p.save("Three planning designs track completed writes, block positions or known data types. Each row shows its state, decision rule and output.")


def planners():
    rows = read_csv(PB / "summary.csv")
    groups = {(r["split"], r["method"]): r for r in rows}
    p = Panel("02-planbench-planners", "PLANBENCH    /    SYMBOLIC PLANNERS",
              "Hard tasks reveal larger differences in plan length",
              "All three planners solved every task. The bars show the share of plans that matched the target length.")
    methods = [("clear_rebuild", "Clear and rebuild", SLATE), ("greedy","Greedy", BLUE),
               ("blocks_dp","Blocksworld DP", TEAL)]
    p.label(66, 331, "PLANNER")
    for x, split, caption, base in [(382, "standard","Standard",600), (999,"hard","Hard",110)]:
        p.text(x, 277, f"{caption}   /   {base} tasks", 31, INK, True)
        p.label(x, 331, "LENGTH MATCH")
        p.label(x+530, 331, "AVG. ACTIONS", "right")
        for j,(method,label,col) in enumerate(methods):
            y = 402+j*127
            r = groups[split,method]
            assert int(r["n"]) == int(r["valid"]) == base
            hit = int(r["matches_dp_length"])
            if split == "standard":
                p.text(66, y+11, label, 29, col, True, maxw=310)
            p.box(x, y-13, 343, 28, LIGHT, 4)
            p.box(x, y-13, 343*hit/base, 28, col, 4)
            p.text(x, y+44, f"{hit/base:.1%}", 25, col, True)
            p.text(x+122, y+44, f"{hit} / {base}", 22, MUTED)
            p.text(x+530, y+8, f"{float(r['mean_steps']):.2f}", 30, INK, True, "right")
    p.line(950, 257, 950, 720, HAIR, 1.5)
    p.foot("Greedy missed the target on 4 of 600 Standard tasks and 42 of 110 Hard tasks.",
           "Uniform-cost search verified the Standard minima. Hard uses the published reference lengths, which range from 20 to 40 actions.")
    p.save("On Standard, clear and rebuild, greedy and Blocksworld DP matched the minimum on 344, 596 and 600 of 600 tasks. On Hard the corresponding reference counts were 7, 68 and 110 of 110.")


def outcome(p, x, y, category):
    color, glyph, fg = {
        "match": (TEAL, "", WHITE), "extra": (SKY, "+2", BLUE),
        "precondition": (SAND, "×", ORANGE), "cutoff": (LIGHT, "–", MUTED)
    }[category]
    p.box(x-16, y-16, 32, 32, color, 5)
    if glyph:
        p.text(x, y, glyph, 19 if category=="extra" else 24, fg, True, "center")


def agents():
    results = read_csv(PB / "agents/episodes.csv")
    lookup = {(r["model"],r["arm"],int(r["i"])):r for r in results}
    ids = sorted({(int(r["reference"]),int(r["i"])) for r in results})
    assert len(lookup)==len(results)==132 and len(ids)==22
    assert Counter(d for d, i in ids) == {d:2 for d in range(20,41,2)}
    p = Panel("03-planbench-agents", "PLANBENCH HARD    /    MODEL RESPONSES",
              "Astra matched all 22 targets with or without hints",
              "Each square shows one attempt. The two tasks at each reference length stay in the same order across rows.")
    for x, kind, label in [(82, "match", "Valid at reference length"), (487, "extra", "Valid with two extra actions"),
                            (946,"precondition","Illegal action"), (1248, "cutoff", "Output cut off")]:
        outcome(p, x, 258, kind)
        p.text(x+29, 258, label, 23, INK)
    p.label(66, 332, "MODEL")
    p.label(273, 332, "ADVICE")
    p.label(863, 309, "REFERENCE LENGTH IN ACTIONS", "center")
    p.label(1384, 332, "VALID", "right")
    p.label(1534, 332, "MATCHED", "right")
    for g in range(11):
        x = 493+74*g
        p.text(x, 342, str(ids[2*g][0]), 20, MUTED, True, "center")
        if g != 10:
            p.line(x+37, 367, x+37, 725, LIGHT, 1.3)
    for k,(model,label) in enumerate([("astra63","GPT-6.3"),("haiku","Claude")]):
        y0 = 399 + k*202
        p.text(66, y0+37, label, 25, INK, True)
        p.text(66, y0+68, "Astra" if k==0 else "Haiku 5.5", 25, INK, True)
        for j,(arm,hint) in enumerate([("none","No hint"), ("greedy","Greedy hint"), ("blocks_dp","DP hint")]):
            y = y0 + 52*j
            p.text(273, y, hint, 23, INK)
            group = [lookup[model, arm, i] for d,i in ids]
            for idx, r in enumerate(group):
                category = r["result"]
                if category == "valid":
                    assert r["excess"] in ("0","2")
                    category = "match" if r["optimal"]=="1" else "extra"
                outcome(p, 493+74*(idx//2)+(-18 if idx%2==0 else 18), y, category)
            for key, x, col in [("valid",1384,INK),("optimal",1534,TEAL)]:
                n = sum(int(r[key]) for r in group)
                p.text(x,y,f"{n} / 22",24,col,True,"right")
    p.line(66, 552, 1534, 552, HAIR, 1.6)
    subset = {i for d,i in ids if lookup["haiku","greedy",i]["hint"]!=lookup["haiku","blocks_dp",i]["hint"]}
    assert len(subset)==10
    subset_counts = [sum(int(r["optimal"]) for r in results if int(r["i"]) in subset and r["arm"]==arm)
                     for arm in ("none","greedy","blocks_dp")]
    assert subset_counts == [16,19,18]
    p.foot("On the 10 tasks with different hints, the two models matched 19/20 targets with greedy hints and 18/20 with DP hints.",
           "Hints named blocks to set aside, without giving the action order. The other 12 tasks had identical hints. Each condition ran once per model and task.")
    p.save("Two models, 22 Blocksworld Hard tasks, three conditions. Astra matched the reference on all 22 per condition. Haiku matched 16 without hints, 21 with greedy hints and 19 with DP hints.")


def costs(data):
    rows = read_csv(BASE / "cost_control.csv")
    assert len(rows)==381
    assert all(r["legacy"]==r["restricted_dp"] and r["old_cost"]==r["restricted_cost"] for r in rows)
    for k in ["old","restricted","new"]:
        for v in ("_cost","_calls"):
            assert abs(mean(float(r[k+v]) for r in rows)-data[k+v])<1e-7
    reduction = 1 - data["new_calls"]/data["old_calls"]
    price = 1 - data["new_cost"]/data["old_cost"]
    p = Panel("04-costbench-tools", "COSTBENCH    /    381 STATIC TASKS",
              f"Composite tools cut average calls by {reduction:.1%}",
              "With only single-step tools, both planners chose the same route on every task. Composite tools can combine several steps.")
    p.label(66, 265, "PLANNER AND TOOL ACCESS")
    p.label(629, 265, "MEAN CALLS PER TASK")
    p.label(1534, 265, "MEAN COST", "right")
    for j, (label, key, color) in enumerate([("Original DP · 8 required actions", "old", SLATE),
        ("Cost DP · single-step tools only", "restricted",BLUE), ("Cost DP · composite tools available", "new",TEAL)]):
        y = 325+70*j
        calls, cost = data[key+"_calls"], data[key+"_cost"]
        p.text(66, y, label, 27, INK, True)
        p.box(629, y-15, 530, 30, LIGHT, 4)
        p.box(629, y-15, 530*calls/8, 30, color, 4)
        p.text(1273, y, f"{calls:.2f}", 28, color, True, "right")
        p.text(1534, y, f"{cost:.2f}", 28, INK, True, "right")
    p.line(66,527,1534,527,HAIR,1.6)
    s=data["example"]
    assert (s["old_calls"],s["new_calls"]) == (8,4)
    assert s["unrestricted_dp"].split("|")[1]=="Location_Search_Planning_to_Step4"
    p.label(66, 572, "EXAMPLE    /    CHOOSING A LOCATION")
    p.text(1534,572,"Each colored segment represents one tool call.",22,MUTED,False,"right")
    atoms = ["Preference","Search","Filter 1","Filter 2","Filter 3","Filter 4","Filter 5","Select"]
    for y, label, color, segments in [
            (635,"Original DP",SLATE,[(i,1,a) for i,a in enumerate(atoms)]),
            (704,"Cost DP",TEAL,[(0,1,atoms[0]),(1,5,"Search and apply the first four filters"),(6,1,atoms[6]),(7,1,atoms[7])])]:
        p.text(66,y,label,24,INK,True)
        for i,n,name in segments:
            x, w = 287+i*156.5, n*156.5-5
            p.box(x,y-25,w,50,color,6)
            p.text(x+w/2,y,name,21,WHITE,True,"center",w-8)
    p.foot(f"Average cost fell by {price:.2%}, from {data['old_cost']:.2f} to {data['new_cost']:.2f} benchmark units.",
           "Every route reached its target data type. The cost planner minimizes price first and breaks ties by call count. These costs exclude model fees.")
    p.save("Mean calls were 8 for the original DP and for Cost DP using only single-step tools. With composite tools available, Cost DP averaged 3.48 calls. Benchmark cost declined from 160.52 to 159.98.")


def inbox():
    results = {r["arm"]: r for r in read_csv(INBOX / "summary.csv") if r["model"]=="all"}
    episodes = read_csv(INBOX / "episodes.csv")
    assert len(episodes)==132 and len({r["model"] for r in episodes})==11
    p = Panel("05-inbox-delivery", "S1 INBOX    /    ONE-TURN EXPERIMENT",
              "Restoring the task helped more than a stop cue",
              "All 11 models saw the same 64 headers and the original DP advice. Each model made three attempts per condition.")
    for x,col,name in [(66,TEAL,"Proposal ready for approval"), (558,BLUE,"Other final reply"),(980,LIGHT,"No accepted final reply")]:
        p.box(x, 254, 29, 23, col, 4)
        p.text(x+43,265,name,23,INK)
    p.label(66, 344, "ADVICE")
    p.label(463,344,"OUTCOMES PER 33 ATTEMPTS")
    p.label(1287,344,"FINAL REPLIES","right")
    p.label(1534,344,"PROPOSALS","right")
    for j,(arm,label) in enumerate([("baseline","Original advice"),("deliver","Add stop cue"),
                                     ("goal","Restore task"),("both","Restore task + stop cue")]):
        r = results[arm]
        y = 415 + 91*j
        n, done, good = (int(r[k]) for k in ("assigned","done","usable"))
        assert 0 <= good <= done <= n == 33
        assert all(sum(int(z[k]) for z in episodes if z["arm"]==arm)==int(r[k]) for k in ("usable","done"))
        p.text(66,y,label,27,INK,True,maxw=385)
        for k in range(n):
            col = TEAL if k < good else BLUE if k < done else LIGHT
            p.box(463+19.7*k, y-24, 16.5, 48, col, 3)
        p.text(1287,y,f"{done} / {n}",26,INK,True,"right")
        p.text(1410,y,f"{good} / {n}",25,TEAL,True,"right")
        p.text(1534,y,f"{good/n:.1%}",26,TEAL,True,"right")
    p.foot("The reminder asked for a proposal. The stop cue said the headers were sufficient and requested a final reply now.",
           "Proposals had to use DONE, identify messages or groups, suggest actions and seek approval. This measures one decision in a shared history.")
    p.save("Of 33 attempts in each condition, there were 0 reviewable proposals with the original advice, 3 with just a stop cue, 16 with just the task restored and 24 when combined. All conditions used the original planner.")


def gallery():
    body = []
    for i,(stem,title,alt) in enumerate(PANELS,1):
        src = base64.b64encode((OUT / (stem + ".svg")).read_bytes()).decode("ascii")
        body.append(f'<figure id="fig{i}"><img src="data:image/svg+xml;base64,{src}" alt="{html.escape(alt)}">'
                    f'<figcaption>{html.escape(title)}</figcaption></figure>')
    head = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dynamic programming | Planner design and results</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#edf2f5;color:#102c43;font:16px Arial,sans-serif}
nav{display:flex;align-items:center;gap:1.2em;background:white;padding:1em 3vw;position:sticky;top:0;
border-bottom:1px solid #cedce4;overflow:auto;white-space:nowrap}
a{color:#007d70;text-decoration:none;padding:.3em}a:hover,a:focus{text-decoration:underline}
nav b{margin-right:auto}figure{margin:2.6vw auto;max-width:1460px;width:95%;scroll-margin-top:92px;
box-shadow:0 6px 24px #102c4310}img{display:block;width:100%;height:auto}
figcaption{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
@page{size:16in 9in;margin:0}@media print{nav{display:none}figure{width:100%;max-width:none;margin:0;
box-shadow:none;break-after:page}figure:last-child{break-after:auto}body{background:white}}
</style><body><nav><b>DP design and results</b><a href="#fig1">Design</a><a href="#fig2">Planners</a>
<a href="#fig3">Models</a><a href="#fig4">Tool costs</a><a href="#fig5">Inbox</a></nav><main>"""
    (OUT / "index.html").write_text(head+"".join(body)+"</main></body></html>\n", encoding="utf-8")


if __name__ == "__main__":
    details = json.loads((BASE / "data.json").read_text())
    design(details)
    planners()
    agents()
    costs(details["costs"])
    inbox()
    gallery()
