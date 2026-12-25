"""What sells, what is stuck, what people ask for. Says nothing without enough evidence."""
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

FAST_WITHIN = timedelta(days=7)
STUCK_AFTER = timedelta(days=30)
WANTED_WITHIN = timedelta(days=14)
WANTED_TIMES = 3


class Insight(StrEnum):
    FAST = "fast"
    STUCK = "stuck"
    WANTED = "wanted"


@dataclass(frozen=True)
class Signal:
    type: str
    at: datetime


def wanted_count(signals: Sequence[Signal], now: datetime) -> int:
    return sum(s.type == "asked_for" and now - s.at <= WANTED_WITHIN for s in signals)


def insight(signals: Sequence[Signal], now: datetime) -> Insight | None:
    """`signals` for one item, oldest first."""
    arrivals = [s.at for s in signals if s.type == "arrived"]
    ran_out = [s.at for s in signals if s.type == "ran_out"]
    last = signals[-1] if signals else None

    in_stock = bool(arrivals) and not any(at > arrivals[-1] for at in ran_out)
    if wanted_count(signals, now) >= WANTED_TIMES and not in_stock:
        return Insight.WANTED
    if len(ran_out) >= 2:
        before = [at for at in arrivals if at <= ran_out[-1]]
        if before and ran_out[-1] - before[-1] <= FAST_WITHIN:
            return Insight.FAST
    if arrivals and last and last.type == "still_there" and now - arrivals[-1] >= STUCK_AFTER:
        return Insight.STUCK
    return None
