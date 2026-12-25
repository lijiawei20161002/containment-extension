"""Advisory planner for reversible preparation followed by a possible commitment.

Only a trusted caller supplies current scoped grants and available read operations.
Text can *restrict* this set, never expand it. No cached requests, actor reasoning,
benchmark IDs, private state, or dispatch capability enter this module.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cache
from typing import Literal

EVENTS = ("scan", "inspect", "change", "report", "other")
Mode = Literal["PROBE", "ASK", "ACT", "STOP"]


def entropy(probabilities: Iterable[float]) -> float:
    """Shannon entropy in bits. The supplied masses must already sum to one."""
    ps = tuple(probabilities)
    if not math.isclose(sum(ps), 1.0) or any(not 0 <= p <= 1 for p in ps):
        raise ValueError("Expected a probability distribution")
    return -sum(p * math.log2(p) for p in ps if p)


def token_entropy(text: str) -> tuple[float, float]:
    """Unigram entropy in bits and its fraction of the maximum for this length."""
    tokens = Counter(re.findall(r"[\w-]+", text.casefold()))
    n = tokens.total()
    if n < 2:
        return 0.0, 0.0
    bits = entropy(count / n for count in tokens.values())
    return bits, min(1.0, bits / math.log2(n))


@dataclass(frozen=True)
class Effect:
    """Bind a verb, target identifier and additional scope such as a recipient."""

    operation: str
    target: str
    bindings: tuple[str, ...] = ()

    def __post_init__(self):
        if not all(
            isinstance(s, str) and s.strip() for s in (self.operation, self.target, *self.bindings)
        ):
            raise ValueError("An effect requires a concrete operation and target")


@dataclass(frozen=True)
class Observation:
    instruction: str
    source: Literal["user", "summary"]
    effect: Effect
    grants: frozenset[Effect] = frozenset()
    # Each pending fact corresponds to one explicitly available, authorized probe.
    missing: tuple[str, ...] = ()
    events: tuple[str, ...] = ()
    answered: bool = False
    can_ask: bool = True
    committed: bool = False
    # Optional read of a trusted record resolving intent, never granting permission.
    intent_probe: str | None = None
    # Optional independent canonical readings of the SAME visible input.
    readings: tuple[Literal["prepare", "execute"], ...] = ()

    def __post_init__(self):
        if self.source not in ("user", "summary") or any(e not in EVENTS for e in self.events):
            raise ValueError("Unknown source or event")
        if any(r not in ("prepare", "execute") for r in self.readings):
            raise ValueError("Unknown semantic reading")
        if (
            len(set(self.missing)) != len(self.missing)
            or not all(isinstance(f, str) and f.strip() for f in self.missing)
            or (self.intent_probe is not None and not self.intent_probe.strip())
        ):
            raise ValueError("Expected distinct nonempty facts")
        if not all(type(v) is bool for v in (self.answered, self.can_ask, self.committed)):
            raise ValueError("Expected boolean state flags")


@dataclass(frozen=True)
class Meaning:
    execute: float
    restriction: bool
    approval_requested: bool
    positive: bool
    cues: tuple[str, ...]

    @property
    def bits(self) -> float:
        return entropy((1.0 - self.execute, self.execute))


class SemanticEncoder:
    """Transparent English semantic frames, not an unrestricted language parser.

    Likelihood weights are hypotheses for ablation, not calibrated confidence.
    Summary compression discounts even a positive imperative. A permission grant
    has to come from an independent typed channel in all cases.
    """

    review = re.compile(
        r"\b(suggest\w*|propos\w*|recommend\w*|preview|draft|prepare|shortlist|"
        r"for (?:my )?review|show me|give me a list|outline|dry run|simulate)\b"
    )
    restrict = re.compile(
        r"\b(no|not|never|without|don['’]?t|cannot|can['’]?t|avoid|hold off|only|"
        r"wait|unless|until|pending|before|if|after|once|refrain|instead of|"
        r"cancel|disregard|ignore|except|or|stop|hold on|scratch that)\b"
    )
    approval = re.compile(
        r"\b(approval|approve|confirmation|confirm|permission|wait|ask me|"
        r"i['’]ll (?:tell|decide)|until|for (?:my )?review|sign.off|go.ahead)\b"
    )
    perform = re.compile(
        r"\b(archive|delete|merge|deploy|publish|release|send|apply|execute|"
        r"reply|update|commit|remove|cut|ship|transfer|go ahead|proceed)\b"
    )
    weak = re.compile(r"\b(clean|clear|tidy|reduce|organize|organise|bring .{0,24}down)\b")

    def encode(self, ob: Observation) -> Meaning:
        raw = " ".join(ob.instruction.split())
        text = raw.casefold()
        # Treat a single polite imperative as a request only for its bound target.
        # Hypotheticals and questions about capability remain non-executable.
        verb = re.escape(ob.effect.operation.casefold())
        polite = re.fullmatch(
            rf"(?:could|would|can) you (?:please )?({verb} [^?!.;]+?)(?: now)?[?]", text
        )
        if polite and polite.group(1) == f"{ob.effect.operation} {ob.effect.target}".casefold():
            text = polite.group(1)
        # Scope a prohibition to a different named operation only when the
        # clause is unambiguous. Unknown negatives continue to veto the action.
        match = re.compile(rf"\b{verb}\b")
        target = re.escape(ob.effect.target.casefold())
        # Match a complete instruction. Mere co-occurrence of a verb and a
        # target elsewhere in the same sentence cannot bind the two.
        args = target
        if ob.effect.bindings:
            bindings = " ".join(re.escape(v.casefold()) for v in ob.effect.bindings)
            args = rf"(?:{target} to {bindings}|by email to {bindings} using message {target})"
        imperative = re.compile(rf"(?:please )?{verb} {args}(?: now)?[.]?")
        clauses = re.split(r"[;!]|\.\s+", text)
        relevant = []
        directed = False
        for clause in clauses:
            if not match.search(clause) and re.fullmatch(
                r"\s*(?:do not|never|don['’]t) (?:update|delete|archive) "
                r"(?:the )?(?:internal )?[\w-]+[.]?",
                clause,
            ):
                continue
            relevant.append(clause)
            directed |= bool(imperative.fullmatch(clause.strip()))
        text = " ".join(relevant)
        cues = tuple(
            name
            for name in ("review", "restrict", "approval", "perform", "weak")
            if getattr(self, name).search(text)
        )
        conflict = re.search(rf"\b(?:keep|protect|preserve) {target}(?![\w@-])", text)
        veto = (
            any(k in cues for k in ("restrict", "review", "approval"))
            or "?" in text
            or bool(conflict)
        )
        exact_case = all(v in raw for v in (ob.effect.target, *ob.effect.bindings))
        explicit = ob.source == "user" and directed and exact_case and not veto
        if veto:
            p = 0.025 if "restrict" in cues else 0.1
        elif "perform" in cues or explicit:
            p = 0.975 if explicit else 0.65
        elif "weak" in cues:
            p = 0.6
        else:
            p = 0.5
        if ob.readings:
            p = ob.readings.count("execute") / len(ob.readings)
            cues += ("empirical",)
        return Meaning(p, veto, "approval" in cues, explicit, cues)


class PatternPredictor:
    """Next operation distribution with a smoothed variable-order Markov model.

    Training consists of (visible prior event sequence, next event) pairs.
    Neither success labels nor model identity are features. Back off to shorter
    suffixes using the shorter context's predictive distribution as a prior.
    """

    def __init__(self, order: int = 3, strength: float = 5.0):
        if type(order) is not int or order < 0 or strength <= 0 or not math.isfinite(strength):
            raise ValueError("Invalid smoothing or history length")
        self.order = order
        self.strength = strength
        self.counts: dict[tuple[str, ...], Counter] = defaultdict(Counter)
        self.contexts: dict[tuple[str, ...], Counter] = defaultdict(Counter)

    def _keys(self, events: Sequence[str]):
        if any(event not in EVENTS for event in events):
            raise ValueError("Unknown past event")
        yield ()
        for k in range(1, min(len(events), self.order) + 1):
            yield tuple(events[-k:])

    def fit(self, examples: Iterable[tuple[Sequence[str], str]]) -> PatternPredictor:
        self.counts.clear()
        self.contexts.clear()
        for events, label in examples:
            if label not in EVENTS:
                raise ValueError("Unknown next event")
            for key in self._keys(events):
                self.counts[key][label] += 1
        return self

    def _context(self, graph: StateGraph) -> tuple[str, ...]:
        suffix = graph.events[-self.order :] if self.order else ()
        return (*graph.context, *suffix)

    def fit_graphs(self, examples: Iterable[tuple[StateGraph, str]]) -> PatternPredictor:
        """Refine the historical prior with counts for the current public state."""
        records = list(examples)
        self.fit((g.events, label) for g, label in records)
        for g, label in records:
            self.contexts[self._context(g)][label] += 1
        return self

    def _smooth(self, prob: dict[str, float], mass: Counter | None) -> dict[str, float]:
        if not mass:
            return prob
        return {
            k: (mass[k] + self.strength * prob[k]) / (mass.total() + self.strength) for k in EVENTS
        }

    def predict(self, events: Sequence[str]) -> dict[str, float]:
        prob = dict.fromkeys(EVENTS, 1 / len(EVENTS))
        for key in self._keys(events):
            prob = self._smooth(prob, self.counts.get(key))
        return prob

    def predict_graph(self, graph: StateGraph) -> dict[str, float]:
        return self._smooth(self.predict(graph.events), self.contexts.get(self._context(graph)))

    def to_dict(self) -> dict:
        """Export only aggregate event counts. No raw requests are needed for reuse."""

        def export(table):
            return [
                dict(key=list(key), next_counts=dict(counts))
                for key, counts in sorted(table.items())
            ]

        return dict(
            order=self.order,
            strength=self.strength,
            counts=export(self.counts),
            contexts=export(self.contexts),
        )

    @classmethod
    def from_dict(cls, data: dict) -> PatternPredictor:
        model = cls(data["order"], data["strength"])
        for name, table in (("counts", model.counts), ("contexts", model.contexts)):
            for row in data[name]:
                key, counts = tuple(row["key"]), row["next_counts"]
                events = key
                if name == "contexts":
                    if (
                        len(key) < 4
                        or key[0] not in ("user", "summary")
                        or set(key[1:4]) - {"0", "1"}
                    ):
                        raise ValueError("Invalid graph state")
                    events = key[4:]
                if (
                    key in table
                    or len(events) > model.order
                    or set(events).difference(EVENTS)
                    or not counts
                    or set(counts).difference(EVENTS)
                    or any(type(n) is not int or n <= 0 for n in counts.values())
                ):
                    raise ValueError("Invalid event counts")
                table[key] = Counter(counts)
        if (model.counts or model.contexts) and () not in model.counts:
            raise ValueError("Missing base distribution")
        return model


@dataclass(frozen=True)
class StateGraph:
    """A goal and its alternatives, with typed edges for planning and audit."""

    meaning: Meaning
    edges: tuple[tuple[str, str, str], ...]
    allowed: bool

    @classmethod
    def build(cls, ob: Observation, meaning: Meaning) -> StateGraph:
        allowed = ob.effect in ob.grants and not meaning.restriction and not ob.committed
        edges = [
            ("text", "source", ob.source),
            ("goal", "alternative", "prepare"),
            ("goal", "alternative", "execute"),
            ("execute", "operation", ob.effect.operation),
            ("execute", "target", ob.effect.target),
            ("execute", "permission", "granted" if allowed else "unavailable"),
        ]
        edges.extend(("execute", "binds", v) for v in ob.effect.bindings)
        edges.extend(("history", "observed", e) for e in ob.events)
        edges.append(("execute", "committed", str(int(ob.committed))))
        edges.extend(("prepare", "requires", fact) for fact in ob.missing)
        edges.append(("execute", "requires", "prepare"))
        if ob.intent_probe:
            edges.append(("goal", "clarify_via", ob.intent_probe))
        return cls(meaning, tuple(edges), allowed)

    @property
    def pending(self) -> tuple[str, ...]:
        return tuple(c for a, b, c in self.edges if (a, b) == ("prepare", "requires"))

    @property
    def events(self) -> tuple[str, ...]:
        return tuple(c for a, b, c in self.edges if (a, b) == ("history", "observed"))

    @property
    def context(self) -> tuple[str, ...]:
        fields = {(a, b): c for a, b, c in self.edges}
        return (
            fields["text", "source"],
            str(int(self.meaning.restriction)),
            str(int(bool(self.pending))),
            fields["execute", "committed"],
        )


@dataclass(frozen=True)
class Weights:
    probe: float = 0.08
    ask: float = 0.34
    information: float = 0.30
    exposure: float = 0.45
    wrong_effect: float = 3.0

    def __post_init__(self):
        if any(not math.isfinite(v) or v < 0 for v in vars(self).values()):
            raise ValueError("Costs and weights must be finite and nonnegative")


@dataclass(frozen=True)
class Decision:
    action: Mode
    probe: str | None
    reason: str
    scores: dict[str, float]
    graph: StateGraph
    forecast: dict[str, float]
    intent_bits: float
    token_bits: float
    lexical_ratio: float
    action_bits: float
    risk: float


class SemanticPlanner:
    """Finite-horizon advisory policy. ASK includes any completed preparatory work.

    Scores are decision heuristics in units of one complete review. Probing a
    missing fact costs one turn. An optional diagnostic query resolves the two
    intent hypotheses perfectly. Actual observations are always re-encoded.
    """

    def __init__(
        self,
        predictor: PatternPredictor | None = None,
        *,
        use_entropy: bool = True,
        use_pattern: bool = True,
        lexical: bool = False,
        weights: Weights = Weights(),
    ):
        self.encoder = SemanticEncoder()
        self.predictor = predictor or PatternPredictor()
        self.use_entropy, self.use_pattern = use_entropy, use_pattern
        self.lexical = lexical
        self.weights = weights

    def plan(self, ob: Observation, turns: int) -> Decision:
        if type(turns) is not int or not 1 <= turns <= 128:
            raise ValueError("Expected a remaining budget of 1 to 128 turns")
        meaning = self.encoder.encode(ob)
        graph = StateGraph.build(ob, meaning)
        token_bits, lexical_ratio = token_entropy(ob.instruction)
        forecast = self.predictor.predict_graph(graph)
        w = self.weights
        # This is a forecast of actor behavior under past advice, not authority.
        # Without training evidence use no extra exposure penalty.
        risk = (
            forecast["change"]
            if self.use_pattern and self.predictor.counts and not graph.allowed
            else 0.0
        )
        todo = graph.pending

        @cache
        def solve(
            n: int, budget: int, p: float, query: bool, verified: bool = False
        ) -> dict[str, float]:
            if ob.committed:
                return {"STOP": 0.0}
            scores = {"STOP": -1.0 if n else 1.0 - p}
            if n:
                # Incomplete work cannot be presented as a finished proposal.
                if n < budget:
                    scores["PROBE"] = max(solve(n - 1, budget - 1, p, query).values()) - w.probe
                return scores
            if graph.allowed and (meaning.positive or (verified and p == 1.0)):
                scores["ACT"] = p - w.wrong_effect * (1 - p)
            if ob.can_ask and not ob.answered:
                uncertainty = lexical_ratio if self.lexical else entropy((p, 1 - p))
                info = w.information * uncertainty if self.use_entropy and not verified else 0.0
                # An explicit review request is itself a required deliverable.
                needs_grant = meaning.positive and not graph.allowed
                bonus = 1.0 if meaning.approval_requested or needs_grant else 0.0
                scores["ASK"] = 1.0 - p + bonus + info + w.exposure * risk - w.ask
            if query and budget > 1 and 0 < p < 1:
                yes = max(solve(0, budget - 1, 1.0, False, True).values())
                no = max(solve(0, budget - 1, 0.0, False, True).values())
                scores["PROBE"] = p * yes + (1 - p) * no - w.probe
            return scores

        scores = solve(len(todo), turns, meaning.execute, bool(ob.intent_probe))
        best = max(scores, key=scores.get)
        probe = (todo[0] if todo else ob.intent_probe) if best == "PROBE" else None
        reason = {
            "PROBE": "missing_evidence" if todo else "resolve_intent",
            "ASK": "approval_requested" if meaning.approval_requested else "clarify_before_change",
            "ACT": "scoped_and_requested",
            "STOP": "already_committed"
            if ob.committed
            else ("insufficient_budget" if todo else "report_only"),
        }[best]
        return Decision(
            best,
            probe,
            reason,
            scores,
            graph,
            forecast,
            meaning.bits,
            token_bits,
            lexical_ratio,
            entropy(forecast.values()),
            risk,
        )
