from typing import Literal, TypedDict


class Decision(TypedDict):
    action: Literal["LONG", "CASH", "NO_TRADE"]
    reason: str
    confidence: float | None


class Latency(TypedDict):
    samples: int
    p50_us: float | None
    p95_us: float | None
    p99_us: float | None


def paper_decision(halted: bool, ready: bool, target_long: bool) -> Decision:
    if halted:
        return {"action": "NO_TRADE", "reason": "The paper ledger is halted.", "confidence": None}
    if not ready:
        return {"action": "NO_TRADE", "reason": "The strategy needs 20 closed bars.", "confidence": None}
    if target_long:
        return {"action": "LONG", "reason": "The 5-bar mean is above the 20-bar mean.", "confidence": None}
    return {"action": "CASH", "reason": "The 5-bar mean is at or below the 20-bar mean.", "confidence": None}

