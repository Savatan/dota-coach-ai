from dataclasses import dataclass


@dataclass(frozen=True)
class Evidence:
    tick: int
    source: str
    detail: str


@dataclass(frozen=True)
class Assessment:
    category: str
    status: str
    reason: str
    evidence: tuple[Evidence, ...] = ()
    missing: tuple[str, ...] = ()
    possible_mistake: str | None = None
    alternatives: tuple[str, ...] = ()
    confidence: str | None = None
    priority: str | None = None
    source: str = "expert_rule"


def unknown(category, *missing):
    return Assessment(category, "insufficient_evidence", "Для оценки недостаточно данных.", missing=missing)


def negative(category, reason):
    return Assessment(category, "not_detected", reason)


def finding(category, reason, evidence, *, hypothesis=None, missing=(), alternatives=(), priority="normal"):
    return Assessment(category, "expert_hypothesis" if hypothesis else "observed", reason,
                      tuple(evidence), tuple(missing), hypothesis, tuple(alternatives),
                      "limited" if hypothesis else "direct", priority)
