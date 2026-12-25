"""Where the money went in the last 7 days. This is money moving, never profit."""
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from .entries import EntryType

DAYS = 7
E = EntryType


class Part(StrEnum):
    SALES = "sales"
    COLLECTED = "collected"
    BORROWED = "borrowed"
    OWN = "own"
    GOODS = "goods"
    REPAID = "repaid"
    EXPENSE = "expense"
    HOME = "home"
    LENT = "lent"
    REFUND = "refund"
    COUNT = "count"


# Every type that can move money, in the order it is told. A move between cash box and bank adds up to nothing.
PART_OF: dict[EntryType, Part] = {
    E.DAILY_SALES: Part.SALES, E.PAYMENT_RECEIVED: Part.COLLECTED, E.LOAN_TAKEN: Part.BORROWED, E.OWNER_ADDED: Part.OWN,
    E.PURCHASE_CASH: Part.GOODS, E.SUPPLIER_PAID: Part.GOODS, E.SUPPLIER_RETURN: Part.GOODS,
    E.LOAN_REPAID: Part.REPAID, E.EXPENSE: Part.EXPENSE, E.INTEREST_PAID: Part.EXPENSE, E.OWNER_TOOK: Part.HOME,
    E.CASH_LENT: Part.LENT, E.CUSTOMER_RETURN: Part.REFUND, E.COUNT_ADJUSTMENT: Part.COUNT,
}


@dataclass(frozen=True)
class Moved:
    """One type over the week, with undone entries already taken out."""

    type: EntryType
    money: int  # cash and bank together, + in and - out
    amount: int


@dataclass(frozen=True)
class Week:
    since: date
    parts: tuple[tuple[Part, int], ...]
    new_udhaar: int
    missing_days: int

    @property
    def came(self) -> int:
        return sum(paise for _, paise in self.parts if paise > 0)

    @property
    def went(self) -> int:
        return -sum(paise for _, paise in self.parts if paise < 0)

    @property
    def left(self) -> int:
        return self.came - self.went


def first_day(today: date) -> date:
    return today - timedelta(days=DAYS - 1)


def week(moved: Iterable[Moved], today: date, began: date | None, sales_days: Sequence[date]) -> Week | None:
    """None when nothing is known. `began` is the day of the shop's first entry."""
    totals: dict[Part, int] = {}
    udhaar = 0
    for row in moved:
        if row.type is E.CREDIT_SALE:
            udhaar += row.amount
        if row.money and (part := PART_OF.get(row.type)):
            totals[part] = totals.get(part, 0) + row.money
    parts = tuple((part, totals[part]) for part in Part if totals.get(part))
    if not parts and not udhaar:
        return None
    start = max(first_day(today), began or today)
    # Today is still open, so its sales are not missing yet.
    expected = {start + timedelta(days=n) for n in range((today - start).days)}
    return Week(first_day(today), parts, udhaar, len(expected - set(sales_days)))
