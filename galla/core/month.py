"""One month's totals from the khata, by the same rules as cowork/agent.md. The agent's page is checked against these."""
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from .entries import EntryType


@dataclass(frozen=True)
class MonthRow:
    """`money` is cash and bank together. `name` is empty when there is no person."""

    month: str  # 2026-12
    type: str
    name: str
    amount: int
    money: int
    balance: int


@dataclass(frozen=True)
class MonthTotals:
    """All in paise. The two lists are sorted by name, and every amount in them is above zero."""

    money_in: int
    money_out: int
    left: int
    udhaar_given: int
    owed_to_shop: int
    shop_owes: int
    who_owes_shop: tuple[tuple[str, int], ...]
    whom_shop_owes: tuple[tuple[str, int], ...]


def month_totals(rows: Iterable[MonthRow], month: str) -> MonthTotals:
    came = went = udhaar = 0
    balances: Counter[str] = Counter()
    for row in rows:
        if row.month > month:
            continue
        if row.name:
            balances[row.name] += row.balance
        if row.month == month:
            came += max(row.money, 0)
            went += max(-row.money, 0)
            udhaar += row.amount if row.type == EntryType.CREDIT_SALE else 0
    owe = tuple(sorted((name, paise) for name, paise in balances.items() if paise > 0))
    owed = tuple(sorted((name, -paise) for name, paise in balances.items() if paise < 0))
    return MonthTotals(came, went, came - went, udhaar, sum(p for _, p in owe), sum(p for _, p in owed), owe, owed)


_AMOUNT = re.compile(r"([-−]?)\s?₹\s?([-−]?)(\d[\d,]*)(?:\.(\d{1,2}))?(?!\d)")
_NOT_DRAWN = "■□\ufffd"


def page_agrees(text: str, totals: MonthTotals) -> bool:
    """The page prints our amounts, all of them, in our order, and no others. People in one list may be in any order."""
    printed = [
        (-1 if before or after else 1) * (int(rupees.replace(",", "")) * 100 + int((part or "").ljust(2, "0")))
        for before, after, rupees, part in _AMOUNT.findall(text)
    ]
    owe, owed = ([paise for _, paise in people] for people in (totals.who_owes_shop, totals.whom_shop_owes))
    first, second = 4 + len(owe), 5 + len(owe) + len(owed)
    return (
        not any(mark in text for mark in _NOT_DRAWN)
        and len(printed) == text.count("₹") == second + 1
        and printed[:4] == [totals.money_in, totals.money_out, totals.left, totals.udhaar_given]
        and sorted(printed[4:first]) == sorted(owe) and printed[first] == totals.owed_to_shop
        and sorted(printed[first + 1:second]) == sorted(owed) and printed[second] == totals.shop_owes
    )
