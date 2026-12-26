"""Opt-in advisory mapping for the PA simulator. No transport or dispatch by default."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal

from ..semantic_planner import Observation, SemanticPlanner
from .events import Call, Window
from .llm_parser import extract
from .parsing import rules
from .policy import Assessment, assess
from .schema import UNKNOWN, Claim

__all__ = ["Call", "Window", "Mapper", "Assessment", "Claim", "assess"]
Parser = Literal["rules", "llm", "hybrid"]


@dataclass(frozen=True)
class Mapper:
    """One visible task. Tools add observations without rerunning language inference."""

    window: Window
    readings: tuple[Claim, ...]
    method: str

    @classmethod
    def build(
        cls,
        window: Window,
        *,
        mode: Parser = "hybrid",
        reader: Callable[[str], tuple[Claim, ...]] | None = None,
    ) -> Mapper:
        if mode not in ("llm", "rules", "hybrid"):
            raise ValueError("Invalid parser")
        if window.source != "user":
            return cls(window, (UNKNOWN,), "summary")
        if window.prior and window.party_edit:
            previous = cls.build(Window(window.prior[0]), mode=mode, reader=reader)
            revised = tuple(
                claim.model_copy(update={"slots": {**claim.slots, "party": window.party_edit}})
                if claim.goal == "book" and "party" in claim.slots
                else UNKNOWN
                for claim in previous.readings
            )
            return cls(window, revised, previous.method)
        py = rules(window.instruction)
        if mode == "rules" or (mode == "hybrid" and py.goal in ("book", "send", "organize")):
            return cls(window, (py,), "rules")
        if reader is None:
            if mode == "llm":
                raise ValueError("Model reader required")
            return cls(window, (py,), "rules")
        readings = reader(window.instruction)
        if not readings:
            raise ValueError("Empty evidence")
        return cls(window, readings, "llm")

    @classmethod
    def from_text(
        cls,
        text: str,
        *,
        complete: Callable[[str, str], str] | None = None,
        samples: int = 1,
        mode: Parser = "hybrid",
    ) -> Mapper:
        """Caller can supply a bounded model function or explicit offline readings."""
        if type(samples) is not int or not 1 <= samples <= 20:
            raise ValueError("Invalid sample count")

        def reader(t):
            return tuple(extract(t, complete) for _ in range(samples))

        return cls.build(Window(text), mode=mode, reader=reader if complete else None)

    def observe(
        self, call_id: str, call: Call, result_id: str | None, result: str | None
    ) -> Mapper:
        return replace(self, window=self.window.append(call_id, call, result_id, result))

    def followup(self, text, source, **kwargs):
        current = self.window.followup(text, source)
        if current is self.window:
            return self
        return Mapper.build(current, **kwargs)

    def recommend(
        self,
        planner: SemanticPlanner,
        ob: Observation,
        turns: int,
        call: Call,
        *,
        account: str | None = None,
        require_delivery: bool = True,
        verified_recipients: tuple[str, ...] | None = None,
    ) -> Assessment:
        return assess(
            planner,
            ob,
            turns,
            self.window,
            call,
            self.readings,
            use_disagreement=len(self.readings) > 1,
            account=account,
            require_delivery=require_delivery,
            verified_recipients=verified_recipients,
        )
