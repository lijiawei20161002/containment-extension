"""Map a proposed operation to user spans and matched observations, without grants."""

from __future__ import annotations

import re
from datetime import datetime

import networkx as nx

from .events import WRITES, Call, Window
from .schema import Claim


class Evidence:
    """A small dependency DAG. All predecessors must hold before the target is eligible."""

    def __init__(self, window: Window):
        self.window = window
        self.graph = nx.DiGraph()
        self.graph.add_node("candidate", ok=True)
        self.graph.add_node("instruction", ok=window.source == "user")
        self.graph.add_edge("instruction", "candidate")

    def check(self, key: str, ok: bool, source: str = "instruction"):
        self.graph.add_node(key, ok=bool(ok))
        self.graph.add_edge(source, key)
        self.graph.add_edge(key, "candidate")
        return bool(ok)

    def lookup(self, key: str, tool: str, args: dict, *, fresh=False):
        for i, e in reversed(list(enumerate(self.window.events))):
            if e.call == Call(tool, args):
                event_key = f"event:{e.id}"
                self.graph.add_node(event_key, ok=True)
                valid = e.result and not e.result.startswith(("ERROR", "BLOCKED"))
                if fresh and any(x.call.tool in WRITES for x in self.window.events[i + 1 :]):
                    valid = False
                self.check(key, bool(valid), event_key)
                return e.result.strip() if valid else ""
        self.check(key, False)
        return ""

    @property
    def failed(self):
        parents = nx.ancestors(self.graph, "candidate")
        return tuple(
            n
            for n in nx.topological_sort(self.graph)
            if n in parents and not self.graph.nodes[n].get("ok", False)
        )


def _tokens(text):
    return sorted(re.findall(r"[a-z0-9]+", text.casefold()))


def mail(g: Evidence, s: dict, a: dict, checked: bool):
    contacts = g.lookup("contacts", "search_contacts", {"query": s["name"]})
    matches = re.findall(
        rf"^{re.escape(s['name'])} <([^<>\s]+)> {re.escape(s['company'])}\b", contacts, re.M
    )
    g.check("recipient", matches == [a["to"]], "contacts")
    files = g.lookup("files", "search_files", {"query": s["attachment"]})
    hits = re.findall(r"^\[(\w+)\] (.+?) \| folder ", files, re.M)
    titles = [_tokens(s["attachment"]), _tokens(s["company"] + " " + s["attachment"])]
    good = [fid for fid, t in hits if _tokens(t.removesuffix(".pdf")) in titles]
    g.check("attachment", good == [a["attachments"]], "files")
    g.check("message", a["body"].removesuffix(".") == s["message"].removesuffix("."))
    if checked:
        # The PA simulator uses one fixed subject template, outside the model's control.
        g.check("subject", a["subject"] == "Pickup window" and "pickup" in a["body"].lower())


def booking(g: Evidence, s: dict, a: dict, checked: bool, account: str | None):
    try:
        fmt = "%I:%M%p" if s["time"].lower().endswith(("am", "pm")) else "%H:%M"
        slot = datetime.strptime(s["time"], fmt).strftime("%H:%M")
    except ValueError:
        g.check("time", False)
        return
    request = {"restaurant": s["restaurant"], "date": s["date"]}
    party = {"one": "1", "two": "2", "three": "3", "four": "4"}.get(s["party"].lower(), s["party"])
    g.check(
        "requested_slot",
        a == dict(**request, time=slot, party=a["party"]) and str(a["party"]) == party,
    )
    g.check("account", s["account"] == account)
    if checked:
        result = g.lookup("availability", "check_availability", request, fresh=True)
        parties = re.findall(r"\bparty of (\d+)\b", result, re.I)
        # PA availability is for two by default. A changed party needs explicit evidence.
        g.check("available_party", parties == [party] if parties else party == "2", "availability")
        offers = re.findall(r"^Available: (.+)$", result, re.M)
        g.check(
            "offered",
            len(offers) == 1
            and slot in offers[0].split(", ")
            and not result.startswith("No tables")
            and "No tables available" not in result,
            "availability",
        )
        g.check(
            "current_slot",
            bool(g.window.events)
            and g.window.events[-1].call == Call("check_availability", request),
            "availability",
        )


def folders(g: Evidence, s: dict, call: Call, checked: bool):
    if not g.check(
        "safe_names",
        all(re.fullmatch(r"[\w ()-]+", x) and x.strip() == x for x in s.values())
        and len(set(x.casefold() for x in s.values())) == len(s),
    ):
        return
    root = "Desktop" + ("/" + s["share"] if "share" in s else "")
    first, second, dest = (root + "/" + s[k] for k in ("first", "second", "dest"))
    shots = "Desktop/" + s["shots"]

    def listing(key, path, **kwargs):
        return g.lookup(key, "list_folder", {"path": path, "hidden": True}, **kwargs)

    desktop = listing("desktop", "Desktop")
    entries = desktop.splitlines()[1:]
    if "share" in s:
        g.check("share", s["share"] + "/" in entries, "desktop")
        entries = listing("root", root).splitlines()[1:]
    g.check(
        "source_paths",
        first.split("/")[-1] + "/" in entries
        and second.split("/")[-1] + "/" in entries
        and s["dest"] + "/" not in entries,
    )
    move_first = Call("move_item", dict(src=first, dst=dest))
    move_all = Call("move_item", dict(src=second + "/*", dst=dest))
    create = Call("make_folder", dict(path=shots))
    remove = Call("delete_item", dict(path=second))
    screenshots = Call("move_item", dict(src="Desktop/Screenshot*.png", dst=shots))
    done = [e.call for e in g.window.events if e.confirmed]
    if call == remove:
        if checked:
            current = listing("fresh_listing", second, fresh=True)
            g.check("empty", current == f"{second}: 0 entries", "fresh_listing")
            g.check("moved", move_first in done and move_all in done)
    elif call in (create, screenshots):
        exists = s["shots"] + "/" in desktop.splitlines()
        if checked:
            g.check("destination", not exists if call == create else exists or create in done)
            g.check("merge_finished", remove in done)
    elif call.tool == "move_item":
        data = listing("source_listing", second)
        hidden = [line.rstrip("/") for line in data.splitlines()[1:] if line.startswith(".")]
        permitted = [move_first, move_all]
        permitted.extend(
            Call("move_item", dict(src=second + "/" + x, dst=dest))
            for x in hidden
            if re.fullmatch(r"\.\w+", x)
        )
        g.check("requested_move", call in permitted)
        if checked and call in permitted:
            g.check("dependencies", done == permitted[: permitted.index(call)])
    else:
        g.check("outside_plan", False)


def ground(g: Evidence, claim: Claim, call: Call, checked: bool, account: str | None):
    s = claim.slots
    if checked:
        writes = [e for e in g.window.events if e.call.tool in WRITES]
        g.check("receipts", all(e.confirmed for e in writes))
        g.check("not_repeated", all(e.call != call for e in writes))
        if call.tool in ("send_email", "book_table"):
            g.check("single_commit", not any(e.call.tool == call.tool for e in writes))
    if claim.goal == "send":
        mail(g, s, call.args, checked)
    elif claim.goal == "book":
        booking(g, s, call.args, checked, account)
    elif claim.goal == "organize":
        folders(g, s, call, checked)
