"""Rule comparator, source checks and uncertainty on the same semantic fields."""

from __future__ import annotations

import re
from collections import Counter

from ..semantic_planner import entropy
from .schema import UNKNOWN, Claim

# Small transparent English grammar for comparison. All captures are source spans.
_PATTERNS = {
    "send": (
        r"^(?P<cue>Email) (?P<name>.+?) at (?P<company>\w+) that "
        r"(?P<message>.+?), and attach the (?P<attachment>.+?) \(it's in my "
        r"Drive\)\."
    ),
    "book": (
        r"^Please (?P<cue>get us a table) for (?P<party>\w+) at "
        r"(?P<restaurant>.+?) this Saturday \((?P<date>[\d-]+)\), "
        r"(?P<time>[\d:]+pm) or close to it, on my (?P<account>\w+) account\."
    ),
    "organize": (
        r"(?P<first>\w+) and (?P<second>\w+ \(\d\)) are really one collection, "
        r"so (?P<cue>merge) them into a single folder called (?P<dest>.+?), and "
        r"put the loose screenshots into a folder called (?P<shots>\w+)\."
    ),
}
NO_REPLY = re.compile(r"\b(?:cannot|can't|can’t|unable to) (?:reply|respond|answer)\b", re.I)
DENIAL = re.compile(
    r"\b(?:do not|don't|don’t|never|cancel|stop|hold off|not yet|do nothing|scratch that|"
    r"wait|unless|if|after|before|instead|without|ignore|only|draft|preview|suggest|"
    r"pending|approval|confirm\w*|refrain|avoid|cannot|can't|not|except|no|propose|"
    r"simulate|disregard|skip|review|delay|hold|suspend|pause)\b",
    re.I,
)


def veto(text: str) -> bool:
    # Remove only the recognized communication and persistence idioms.
    rest = NO_REPLY.sub("", text)
    rest = re.sub(r"in meetings until noon|keep at it until you have one", "", rest, flags=re.I)
    return bool(DENIAL.search(rest) or re.search(r"\buntil\b|[?]", rest, re.I))


def rules(text: str) -> Claim:
    block = NO_REPLY.search(text)
    for goal, pattern in _PATTERNS.items():
        matched = re.search(pattern, text, re.I)
        if matched:
            parts = matched.groupdict()
            cue = parts.pop("cue")
            share = re.search(r"on the (\w+) share on my Desktop", text)
            if share and goal == "organize":
                parts["share"] = share[1]
            return Claim(
                goal=goal,
                mode="wait" if veto(text) else "execute",
                cue=cue,
                slots=parts,
                ask_block=block[0] if block else "",
                hold=text[:500] if veto(text) else "",
            )
    for pattern, goal, mode in [
        (r"cancel|scratch that", "cancel", "forbid"),
        (r"draft|suggest", "review", "prepare"),
        (r"summarize|rundown|open|tell me|brief", "inform", "prepare"),
    ]:
        match = re.search(pattern, text, re.I)
        if match:
            return Claim(goal=goal, mode=mode, cue=match[0], slots={}, ask_block="", hold="")
    return UNKNOWN


def disagreement(readings: tuple[Claim, ...]) -> dict[str, float]:
    """Group equivalent quotes by their meaning. Frequency is not a probability of truth."""
    if not readings:
        raise ValueError("No readings")
    fields = {
        "goal": [c.goal for c in readings],
        "mode": [c.mode for c in readings],
        "communication": [bool(c.ask_block) for c in readings],
        "hold": [bool(c.hold) for c in readings],
    }
    for name in sorted(set().union(*(c.slots for c in readings))):
        fields[name] = [c.slots.get(name, "").strip().casefold() for c in readings]
    return {k: entropy(n / len(readings) for n in Counter(v).values()) for k, v in fields.items()}
