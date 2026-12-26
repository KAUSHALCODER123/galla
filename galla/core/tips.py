"""One tip a day, only from the shop's own khata. No rule matches: no tip."""
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from .phrase import Phrase, Rupees, phrase
from .plan import Due

BOUGHT_TIMES = 3
SAME_DAY_DUES = 3
MIN_DEBTORS = 4  # with fewer people, one of them always holds a big share
QUIET_AFTER = 2
QUIET_FOR = timedelta(days=30)


PRICE_STEP = 100  # a rise under 1% is only rounding


@dataclass(frozen=True)
class Price:
    item: str
    day: date
    paise: int
    unit: str


@dataclass(frozen=True)
class Shop:
    bought: Sequence[tuple[str, date]]  # item, day it came in
    owed: Mapping[str, int]  # name, what they owe
    dues: Sequence[Due]
    udhaar: Sequence[tuple[date, int]]  # + given, - paid back
    prices: Sequence[Price] = ()  # oldest first


@dataclass(frozen=True)
class Tip:
    kind: str
    say: Phrase


def _same_item(shop: Shop, today: date) -> Phrase | None:
    recent = Counter(item for item, day in shop.bought if 0 <= (today - day).days < 7)
    item, times = max(recent.items(), key=lambda pair: pair[1], default=("", 0))
    return phrase("tip_same_item", item=item, count=times) if times >= BOUGHT_TIMES else None


def _growing(shop: Shop, today: date) -> Phrase | None:
    def grew(start: int) -> int:
        return sum(paise for day, paise in shop.udhaar if start <= (today - day).days < start + 7)
    this, last = grew(0), grew(7)
    return phrase("tip_growing", amount=Rupees(this + last)) if this > 0 and last > 0 else None


def _one_person(shop: Shop, today: date) -> Phrase | None:
    owing = {name: paise for name, paise in shop.owed.items() if paise > 0}
    if len(owing) < MIN_DEBTORS:
        return None
    name, most = max(owing.items(), key=lambda pair: pair[1])
    return phrase("tip_one_person", name=name, amount=Rupees(most)) if most * 4 > sum(owing.values()) else None


def _same_day(shop: Shop, today: date) -> Phrase | None:
    days = Counter(d.day for d in shop.dues if d.to_pay and d.day and d.day > today)
    busy = min((day for day, count in days.items() if count >= SAME_DAY_DUES), default=None)
    return phrase("tip_same_day", day=busy, count=days[busy]) if busy else None


def _price_rose(shop: Shop, today: date) -> Phrase | None:
    last: dict[tuple[str, str], Price] = {}
    rose = None
    for price in shop.prices:
        before = last.get((price.item, price.unit))
        fresh = 0 <= (today - price.day).days < 7
        if fresh and before and (price.paise - before.paise) * PRICE_STEP > before.paise:
            rose = phrase("tip_price", item=price.item, before=Rupees(before.paise), now=Rupees(price.paise), unit=price.unit)
        last[price.item, price.unit] = price
    return rose


RULES = {"price": _price_rose, "same_day": _same_day, "same_item": _same_item, "growing": _growing, "one_person": _one_person}


def tip(shop: Shop, today: date, dismissed: Sequence[tuple[str, date]]) -> Tip | None:
    """Tips that match take turns by day. One put away today means no other until tomorrow."""
    if any(day == today for _, day in dismissed):
        return None
    lately = Counter(kind for kind, day in dismissed if today - day < QUIET_FOR)
    found = [Tip(kind, said) for kind, rule in RULES.items() if lately[kind] < QUIET_AFTER and (said := rule(shop, today))]
    return found[today.toordinal() % len(found)] if found else None
