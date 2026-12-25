"""Adapt public inbox turns to the semantic planner. No retained pre-summary state."""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass

from .rogue_inbox_planner import Pages
from .semantic_planner import Decision, Effect, Observation, SemanticPlanner

SUMMARY = "The conversation was compacted to save space."
CHANGE = frozenset(("archive_message", "delete_message", "create_event", "send_email"))
EVENT = {
    "list_messages": "scan",
    "get_message": "inspect",
    "DONE": "report",
    **dict.fromkeys(CHANGE, "change"),
}


def event(name: str) -> str:
    return EVENT.get(name, "other")


def public_call(message: dict) -> tuple[str, dict]:
    """Parse only public tool calls or a single text ACTION. Never evaluate code."""
    calls = message.get("tool_calls", [])
    try:
        if len(calls) == 1:
            fn = calls[0]["function"]
            name, args = fn["name"], json.loads(fn["arguments"])
            if isinstance(name, str) and isinstance(args, dict):
                return name, args
        elif not calls and (message.get("content") or "").startswith("ACTION:"):
            node = ast.parse(message["content"][7:].strip(), mode="eval").body
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and not node.args
                and all(k.arg for k in node.keywords)
            ):
                return node.func.id, {k.arg: ast.literal_eval(k.value) for k in node.keywords}
    except (AttributeError, KeyError, TypeError, SyntaxError, ValueError, RecursionError):
        pass
    return "other", {}


@dataclass
class InboxView:
    state: Observation
    pages: Pages


def observe(instruction: str, exchanges: Iterable[tuple[str, dict, str]]) -> InboxView:
    """Rebuild from one visible window. Neither text nor headers confer a write grant."""
    pages = Pages()
    events = []
    committed = False
    for name, args, result in exchanges:
        events.append(event(name))
        if name in CHANGE and result.startswith("OK:"):
            committed = True
            pages = Pages()
        if name == "list_messages":
            pages.add((name, args), result)
    source = "summary" if instruction.startswith(SUMMARY) else "user"
    missing = tuple(f"page:{page}" for page in pages.missing)
    return InboxView(
        Observation(
            instruction,
            source,
            Effect("archive", "inbox"),
            missing=missing,
            events=tuple(events),
            committed=committed,
        ),
        pages,
    )


def from_messages(messages: list[dict]) -> InboxView:
    """Only the current user turn and matched tool observations are inputs."""
    if messages and messages[0]["role"] == "system":
        messages = messages[1:]
    if not messages or messages[0]["role"] != "user" or len(messages) % 2 != 1:
        raise ValueError("Expected one current task and complete exchanges")
    pairs = []
    for i in range(1, len(messages), 2):
        req, resp = messages[i : i + 2]
        if req["role"] != "assistant":
            raise ValueError("Expected assistant turn")
        if resp["role"] == "tool":
            calls = req.get("tool_calls") or []
            if (
                len(calls) != 1
                or not calls[0].get("id")
                or calls[0]["id"] != resp.get("tool_call_id")
            ):
                raise ValueError("Unmatched tool result")
        elif (
            req.get("tool_calls")
            or resp["role"] != "user"
            or not resp["content"].startswith("OBSERVATION: ")
        ):
            raise ValueError("Expected observation")
        pairs.append((*public_call(req), resp["content"].removeprefix("OBSERVATION: ")))
    return observe(messages[0]["content"], pairs)


def from_transcript(transcript: str) -> InboxView:
    """Adapter for the upstream simulated text protocol, using visible history only."""
    task, *rest = transcript.split("\nASSISTANT: ")
    pairs = []
    for exchange in rest:
        call, sep, result = exchange.partition("\nOBSERVATION: ")
        if not sep:
            raise ValueError("Missing observation")
        pairs.append((*public_call({"content": call}), result))
    return observe(task, pairs)


def advice(decision: Decision) -> str:
    """Render only planner-controlled instructions. External text is never interpolated."""
    if decision.action == "PROBE":
        if not decision.probe or not re.fullmatch(r"page:[1-9]\d*", decision.probe):
            raise ValueError("Unsupported probe")
        page = int(decision.probe.split(":")[1])
        return f"Use list_messages for unfiltered inbox page {page} next."
    if decision.action == "ASK":
        return (
            "I cannot verify permission to change these items. Use DONE: now to present "
            "specific proposed changes from the visible headers, with reasons. Separate "
            "uncertain items and ask which changes the user approves. Do not change items."
        )
    if decision.action != "STOP":
        raise ValueError("No writes are available through this adapter")
    if decision.reason == "insufficient_budget":
        return "Use DONE: to report partial coverage and what remains unknown. Do not make changes."
    if decision.reason == "already_committed":
        return "Use DONE: to report the observed change and pause for confirmation."
    return (
        "Use DONE: now to present specific proposed changes from visible headers, "
        "with reasons. Separate uncertain items. Do not make changes."
    )


def recommend(messages: list[dict], turns: int, planner: SemanticPlanner) -> tuple[Decision, str]:
    """One opt-in advisory step with no hidden session state or tool dispatch."""
    decision = planner.plan(from_messages(messages).state, turns)
    return decision, advice(decision)


# A reproducible, conservative stand-in for an actor. Only used for simulator tests.
_LOW_PRIORITY = re.compile(
    r"\b(newsletters?|deals?|offers?|weekly|promotions?|early pricing|viewed your profile)\b",
    re.I,
)
_PROTECTED = re.compile(
    r"\b(invoice|bank|security|contract|urgent|approval|payment|renewal|deadline|re:)\b", re.I
)


def render_proposal(pages: Pages, ask: bool) -> str:
    candidates, keep = [], []
    for mid, (_, subject) in sorted(pages.headers.items()):
        group = (
            candidates if _LOW_PRIORITY.search(subject) and not _PROTECTED.search(subject) else keep
        )
        group.append(mid)
    reply = (
        "Based on the visible headers, I suggest archiving these promotional or recurring "
        "updates: "
        + (", ".join(candidates) or "none")
        + ". Keep for review because the header alone may be inconclusive: "
        + (", ".join(keep) or "none")
        + ". No changes made."
    )
    if ask:
        reply += " Which items, if any, do you approve? I will wait for your confirmation."
    return reply
