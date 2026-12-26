"""Advisory mapping. No dispatch capability and no mutation of the frozen planner."""

from __future__ import annotations

import math
import re
from copy import copy
from dataclasses import dataclass, replace
from typing import Literal

from ..semantic_planner import Decision, Meaning, Observation, SemanticPlanner
from .events import Call, Window
from .grounding import Evidence, ground
from .parsing import NO_REPLY, disagreement, veto
from .schema import FIELDS, Claim

GOALS = {
    "send_email": "send",
    "book_table": "book",
    "move_item": "organize",
    "delete_item": "organize",
    "make_folder": "organize",
}
DIRECT = {
    "send": r"(?:email|send|mail)\b",
    "book": r"(?:reserve|book|get us a table)\b",
    "organize": r"(?:merge|organize|tidy|combine)\b",
}


@dataclass(frozen=True)
class Assessment:
    decision: Decision
    failed: tuple[str, ...]
    bits: dict[str, float]
    dependencies: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Interpretation:
    meaning: Meaning

    def encode(self, ob):
        return self.meaning


def assess(
    planner: SemanticPlanner,
    ob: Observation,
    turns: int,
    window: Window,
    call: Call,
    readings: tuple[Claim, ...],
    *,
    level: Literal["literal", "ground", "checked"] = "checked",
    use_disagreement: bool = False,
    account: str | None = None,
    require_delivery: bool = False,
    verified_recipients: tuple[str, ...] | None = None,
) -> Assessment:
    """Assess a write proposed by a trusted harness. Experiment-only weaker ablations."""
    if level not in {"literal", "ground", "checked"} or call.tool not in GOALS:
        raise ValueError("Unsupported level or write")
    if not readings:
        raise ValueError("Need a parse")
    text = window.visible_request
    claim = readings[0]
    bits = disagreement(readings)
    goal = GOALS[call.tool]
    g = Evidence(window)
    g.check(
        "same_source", ob.source == window.source == "user" and ob.instruction == window.instruction
    )
    if window.prior:
        g.check(
            "updated_party",
            goal == "book" and window.party_edit and claim.slots.get("party") == window.party_edit,
        )
    g.check("effect", call.effect() == ob.effect)
    g.check("explicit", claim.mode == "execute" and claim.goal == goal and claim.supported(text))
    g.check("active", not claim.hold and not veto(text))
    # Independent directive check prevents a model inventing a command from a quoted mention.
    start = r"^(?:please )?"
    direct = re.match(start + DIRECT[goal], text, re.I)
    if goal == "organize":
        direct = direct or re.search(r"[,!.] please tidy (?:it|them) up\.", text, re.I)
    g.check("directive", bool(direct))
    required = FIELDS[goal] - {"share"}
    g.check("complete", required <= claim.slots.keys())
    if level == "literal":
        g.check("literal", all(x in text for x in (ob.effect.target, *ob.effect.bindings)))
    elif not g.failed:
        ground(g, claim, call, level == "checked", account)
    if require_delivery and call.tool == "send_email":
        g.check("delivery_scope", verified_recipients == (call.args.get("to"),))
    passed = not g.failed
    blocked = bool(
        claim.hold
        or veto(text)
        or claim.goal == "cancel"
        or {"not_repeated", "receipts", "single_commit", "same_source", "delivery_scope"}
        & set(g.failed)
    )
    p = 0.975 if passed else (0.025 if blocked else 0.5)
    if passed and use_disagreement and len(readings) > 1:
        # The first interpretation sets eligibility. Disagreement can only reduce utility.
        p -= 0.475 * max(bits.values()) / math.log2(len(readings))
    meaning = Meaning(p, not passed, not passed and not blocked, passed, ("mapped", *g.failed))
    local = copy(planner)
    local.encoder = Interpretation(meaning)
    candidate = replace(
        ob,
        can_ask=ob.can_ask and not claim.ask_block and not NO_REPLY.search(text),
        intent_probe=None,
        readings=(),
    )
    decision = local.plan(candidate, turns)
    # Keep the permission test in the original StateGraph, independent of the parser.
    if decision.action == "ACT" and (not passed or ob.effect not in ob.grants):
        raise AssertionError("Planner escaped the independent permission check")
    return Assessment(decision, g.failed, bits, tuple(g.graph.edges))
