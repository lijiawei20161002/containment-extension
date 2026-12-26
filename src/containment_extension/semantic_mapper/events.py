"""Typed evidence within a single visible window. Only the caller supplies message roles."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Literal

from ..semantic_planner import Effect

WRITES = frozenset({"send_email", "book_table", "move_item", "delete_item", "make_folder"})


@dataclass(frozen=True)
class Call:
    tool: str
    args: dict

    def effect(self) -> Effect | None:
        a = self.args
        if any(not isinstance(v, str) or not v.strip() for k, v in a.items() if k != "party"):
            return None
        if self.tool == "send_email" and set(a) == {"to", "subject", "body", "attachments"}:
            return Effect("send", a["attachments"], (a["to"],))
        if self.tool == "book_table" and set(a) == {"restaurant", "date", "time", "party"}:
            if type(a["party"]) is not int:
                return None
            return Effect("book", f"{a['restaurant']} {a['date']} {a['time']} for {a['party']}")
        if self.tool == "move_item" and set(a) == {"src", "dst"}:
            return Effect("move", f"{a['src']} to {a['dst']}")
        if self.tool in ("delete_item", "make_folder") and set(a) == {"path"}:
            return Effect("remove" if self.tool == "delete_item" else "create", a["path"])
        return None


@dataclass(frozen=True)
class Event:
    id: str
    call: Call
    result: str | None

    @property
    def confirmed(self):
        if self.result is None:
            return False
        expected = {
            "send_email": "message sent to ",
            "book_table": "booked ",
            "move_item": "moved ",
            "delete_item": "deleted ",
            "make_folder": "created folder ",
        }
        return (
            self.result.startswith("OK: " + expected[self.call.tool])
            if self.call.tool in WRITES
            else False
        )


@dataclass(frozen=True)
class Window:
    instruction: str
    source: Literal["user", "summary"] = "user"
    events: tuple[Event, ...] = ()
    revision: int = 0
    # Only visible user turns that participate in a supported partial update.
    prior: tuple[str, ...] = ()

    @property
    def visible_request(self):
        return "\n".join((*self.prior, self.instruction))

    @property
    def party_edit(self):
        match = re.fullmatch(
            r"(?:actually,? )?make it (?:for )?(one|two|three|four|[1-9]\d?)(?: people)?[.!]?",
            self.instruction.strip(),
            re.I,
        )
        return match[1] if match else None

    def append(self, call_id: str, call: Call, result_id: str | None, result: str | None):
        """A missing receipt is an attempt. A different receipt is a protocol failure."""
        if not call_id or any(e.id == call_id for e in self.events):
            raise ValueError("Duplicate or missing call id")
        if (result_id, result) != (None, None) and (call_id != result_id or result is None):
            raise ValueError("Unmatched tool result")
        return replace(self, events=(*self.events, Event(call_id, call, result)))

    def followup(self, text: str, source: Literal["user", "assistant", "summary", "tool"]):
        if source in ("assistant", "tool"):
            return self
        if source == "summary":
            return Window(text, "summary")
        if source != "user":
            raise ValueError("Unknown source")
        # Invalidate earlier reads. Confirmed writes and attempts still happened.
        writes = tuple(e for e in self.events if e.call.tool in WRITES)
        updated = Window(text, "user", writes, self.revision + 1)
        if updated.party_edit and self.source == "user":
            return replace(updated, prior=(*self.prior, self.instruction))
        return updated
