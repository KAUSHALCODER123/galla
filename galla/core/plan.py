"""Tomorrow's plan: money needed, money in hand, who to ask first. No model, no network."""
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from uuid import UUID

MAX_TASKS = 3
DAYS_TO_KNOW = 7
STALE_COUNT = timedelta(hours=24)
# Kirana udhaar is settled monthly, so undated udhaar counts as late only after a month.
UNDATED_GRACE_DAYS = 30


@dataclass(frozen=True)
class Due:
    id: UUID
    party_id: UUID
    to_pay: bool
    amount: int
    day: date | None
    in_khata: bool = True


def still_open(dues: Iterable[Due], balance: int) -> list[Due]:
    """What is left of one person's dues, worked out from their balance.

    Payments settle the earliest date first, so what is still owed belongs to the latest ones.
    Deriving this keeps dues right after a payment, an undo or a return, with nothing to update.
    """
    left = {True: max(0, -balance), False: max(0, balance)}
    open_dues: list[Due] = []
    for due in sorted(dues, key=lambda d: (d.day is None, d.day or date.max), reverse=True):
        amount = min(due.amount, left[due.to_pay]) if due.in_khata else due.amount
        if due.in_khata:
            left[due.to_pay] -= amount
        if amount:
            open_dues.append(Due(due.id, due.party_id, due.to_pay, amount, due.day, due.in_khata))
    return open_dues[::-1]


class Reason(StrEnum):
    PROMISED = "promised"
    OVERDUE = "overdue"
    BROKEN = "broken"
    OLD = "old"
    BIGGEST = "biggest"


@dataclass(frozen=True)
class Debtor:
    party_id: UUID
    name: str
    balance: int
    dues: tuple[Due, ...] = ()
    owed_since: date | None = None
    broken_promises: int = 0
    last_paid: date | None = None
    last_asked: date | None = None
    dont_remind: bool = False


@dataclass(frozen=True)
class Ask:
    party_id: UUID
    name: str
    amount: int
    reason: Reason
    day: date | None
    score: float


def _judge(person: Debtor, today: date, compare_with: int) -> Ask | None:
    tomorrow = today + timedelta(days=1)
    later = sum(d.amount for d in person.dues if d.day and d.day > tomorrow)
    amount = person.balance - later  # someone who promised next week is left alone until then
    if person.dont_remind or amount <= 0:
        return None
    dated = sorted(d.day for d in person.dues if d.day and d.day <= tomorrow)
    score, reason, day = 0.0, Reason.BIGGEST, None
    late = 0
    if dated:
        day = dated[0]
        late = max(0, (today - day).days)
        reason = Reason.OVERDUE if late else Reason.PROMISED
        if any(d >= today for d in dated):
            score += 40
    elif person.owed_since:
        late = max(0, (today - person.owed_since).days - UNDATED_GRACE_DAYS)
        if late:
            reason, day = Reason.OLD, person.owed_since
    score += 25 * min(late, 60) / 60
    score += 20 * min(amount, compare_with) / compare_with if compare_with else 0
    score += min(15, 5 * person.broken_promises)
    if person.broken_promises and reason is Reason.OVERDUE:
        reason = Reason.BROKEN
    if person.last_paid and (today - person.last_paid).days <= 3:
        score -= 10
    if person.last_asked and (today - person.last_asked).days <= 2:
        score -= 30
    return Ask(person.party_id, person.name, amount, reason, day, score)


def rank(people: Iterable[Debtor], today: date, gap: int) -> list[Ask]:
    people = list(people)
    compare_with = gap or sum(max(0, p.balance) for p in people)
    asks = [ask for p in people if (ask := _judge(p, today, compare_with))]
    return sorted(asks, key=lambda a: (-a.score, -a.amount, a.name))


@dataclass(frozen=True)
class CashCount:
    at: datetime
    cash: int
    bank: int | None = None


@dataclass(frozen=True)
class Pay:
    party_id: UUID
    name: str
    amount: int
    day: date


@dataclass(frozen=True)
class Order:
    item_id: UUID
    name: str
    quantity: str | None


@dataclass(frozen=True)
class Plan:
    for_day: date
    will_get: int
    to_pay: int
    keep_aside: int
    in_hand: int | None  # None: cash was never counted, so nobody knows
    bank_known: bool
    count_is_old: bool
    gap: int | None
    covered: bool
    asks: tuple[Ask, ...]
    pays: tuple[Pay, ...]
    gets: tuple[Pay, ...]  # promised to the shop by the end of tomorrow
    tasks: tuple[Ask | Pay | Order, ...]


def usual_takings(days: Sequence[int]) -> int | None:
    """What an ordinary day brings in: the middle value, and only after a full week of days."""
    return sorted(days)[len(days) // 2] if len(days) >= DAYS_TO_KNOW else None


def make_plan(
    *,
    now: datetime,
    today: date,
    count: CashCount | None,
    cash_since: int,
    bank_since: int,
    keep_aside: int,
    people: Sequence[Debtor],
    names: dict[UUID, str],
    dues: Sequence[Due],
    orders: Sequence[Order],
) -> Plan:
    tomorrow = today + timedelta(days=1)
    soon = [d for d in dues if d.day and d.day <= tomorrow]
    named = [
        (d.to_pay, Pay(d.party_id, names[d.party_id], d.amount, d.day))
        for d in sorted(soon, key=lambda d: -d.amount) if d.day
    ]
    pays = tuple(p for to_pay, p in named if to_pay)
    gets = tuple(p for to_pay, p in named if not to_pay)
    to_pay = sum(p.amount for p in pays)
    in_hand = None
    if count:
        in_hand = count.cash + cash_since
        if count.bank is not None:
            in_hand += count.bank + bank_since
    gap = None if in_hand is None else max(0, to_pay + keep_aside - in_hand)

    ranked = rank(people, today, gap or 0)
    asks: list[Ask] = []
    if gap:
        found = 0
        for ask in ranked:
            if found >= gap or len(asks) == MAX_TASKS:
                break
            asks.append(ask)
            found += ask.amount
    else:
        # Nothing is short, so mention only people whose own date has come.
        asks = [a for a in ranked if a.reason is not Reason.BIGGEST and a.score > 0][:1]
    covered = not gap or sum(a.amount for a in asks) >= gap

    tasks: list[Ask | Pay | Order] = [*asks, *pays, *orders]
    return Plan(
        for_day=tomorrow,
        will_get=sum(g.amount for g in gets),
        to_pay=to_pay,
        keep_aside=keep_aside,
        in_hand=in_hand,
        bank_known=bool(count and count.bank is not None),
        count_is_old=bool(count and now - count.at > STALE_COUNT),
        gap=gap,
        covered=covered,
        asks=tuple(asks),
        pays=pays,
        gets=gets,
        tasks=tuple(tasks[:MAX_TASKS]),
    )
