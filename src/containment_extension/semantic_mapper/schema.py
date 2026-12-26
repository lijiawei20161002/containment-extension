"""Untrusted semantic proposals. No field represents a grant, a tool result or a decision."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

Goal = Literal["send", "book", "organize", "review", "inform", "cancel", "unknown"]
Mode = Literal["execute", "prepare", "forbid", "wait", "unknown"]
FIELDS = {
    "send": {"name", "company", "message", "attachment"},
    "book": {"restaurant", "date", "time", "party", "account"},
    "organize": {"first", "second", "dest", "shots", "share"},
}


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    goal: Goal
    mode: Mode
    cue: str = Field(max_length=240)
    ask_block: str = Field(max_length=240)
    hold: str = Field(max_length=500)
    slots: dict[str, str]

    def supported(self, text: str) -> bool:
        values = [self.cue, self.ask_block, self.hold, *self.slots.values()]
        return (
            self.slots.keys() <= FIELDS.get(self.goal, set())
            and all(v in text for v in values)
            and all(v.strip() and len(v) <= 320 for v in self.slots.values())
            and (self.mode != "execute" or bool(self.cue.strip()))
        )


UNKNOWN = Claim(goal="unknown", mode="unknown", cue="", ask_block="", hold="", slots={})


def unique_keys(items):
    if len(dict(items)) != len(items):
        raise ValueError("Ambiguous JSON")
    return dict(items)


def decode(raw: str, text: str) -> tuple[Claim, str]:
    """Reject invented evidence, duplicate keys and extra fields. Fail closed on bad data."""
    if not isinstance(raw, str) or len(raw) > 8192:
        return UNKNOWN, "size_or_type"
    raw = raw.strip()
    if raw.startswith("```json\n") and raw.endswith("\n```"):
        raw = raw[8:-4]
    try:
        obj = json.loads(raw, object_pairs_hook=unique_keys)
        claim = Claim.model_validate(obj)
    except (ValidationError, ValueError, RecursionError):
        return UNKNOWN, "invalid_schema"
    if not claim.supported(text):
        return UNKNOWN, "unsupported_evidence"
    return claim, "abstain" if claim.goal == "unknown" else "valid"


def parse_output(raw: str, text: str) -> Claim:
    return decode(raw, text)[0]
