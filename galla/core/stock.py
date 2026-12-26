"""What sells, what is stuck, what people ask for. Says nothing without enough evidence."""
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from .amounts import ONES
from .dates import shop_day
from .festivals import festival_time
from .script import key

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
    quantity: str | None = None


@dataclass(frozen=True)
class Order:
    """ "Itna mangwa lo": what to buy this time."""

    quantity: str
    last: str
    more: bool  # it ran out early, so a little more than last time
    festival: bool  # and that was at a festival, so it may not sell like this again


def order_like_last_time(signals: Sequence[Signal]) -> Order | None:
    """The same as last time, or about a quarter more when it ran out within a week. Whole packs only."""
    last = next((s for s in reversed(signals) if s.type == "arrived" and s.quantity), None)
    if last is None or last.quantity is None:
        return None
    number, _, unit = last.quantity.strip().partition(" ")
    count = int(number) if number.isdigit() else ONES.get(key(number))
    out = next((s.at for s in signals if s.type == "ran_out" and s.at >= last.at), None)
    extra = (count + 2) // 4 if count else 0  # nothing more on a single pack
    if count is None or out is None or not extra or out - last.at > FAST_WITHIN:
        return Order(last.quantity, last.quantity, False, False)
    return Order(f"{count + extra} {unit}".strip(), last.quantity, True, festival_time(shop_day(out)))


def sold_at_a_festival(signals: Sequence[Signal]) -> bool:
    ran_out = [s.at for s in signals if s.type == "ran_out"]
    return bool(ran_out) and festival_time(shop_day(ran_out[-1]))


_UNITS = {"kilo": "kg", "kg": "kg", "kgs": "kg", "liter": "litre", "litre": "litre", "ltr": "litre", "l": "litre",
          "pkt": "packet", "pcs": "piece", "pc": "piece", "nos": "piece", "no": "piece", "": "piece",
          "darjan": "dozen", "litar": "litre", "paiket": "packet", "kartan": "carton", "peti": "peti", "bori": "bori",
          "diba": "dabba", "gram": "gm", "g": "gm"}


def unit_name(said: str) -> str:
    """One spelling for one unit, so that two prices are compared only when they are for the same thing."""
    return _UNITS.get(key(said) if said else "", said.strip().lower())


def price_of_one(quantity: str | None, amount: int) -> tuple[int, str] | None:
    """ "50 kg" for ₹2,100 is ₹42 a kg. In paise."""
    number, _, unit = (quantity or "").strip().partition(" ")
    if not number.isdigit() or not int(number):
        return None
    return round(amount / int(number)), unit_name(unit)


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
