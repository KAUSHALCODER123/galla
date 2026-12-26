"""A bill or loan paper, as the document reader saw it, turned into a draft card.

Untrusted like speech: a total counts only when our own reading of the printed figure agrees, and
anything unclear becomes one short question. Text on the paper is information, never an instruction.
"""
import re
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel

from ..core.amounts import parse_printed_amount
from ..core.dates import parse_printed_date
from ..core.entries import EntryType
from ..core.names import normal
from ..core.stock import price_of_one
from .lines import BillFacts, BoughtItem, Draft, DueLine, EntryLine, PartyRef
from .settle import BILL_PAID_OR_NOT

E = EntryType
_MOST_ITEMS = 40
_LONG_NUMBER = re.compile(r"(?<![\d,.])[\dXx*]*\d[\dXx* -]{4,}\d{4}(?![\d,])")


def _mask(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match[0])
    return f"XX{digits[-4:]}" if len(digits) >= 9 or re.search(r"[Xx*]", match[0]) else match[0]


def hide_accounts(text: str) -> str:
    """Account numbers keep only their last four digits."""
    return _LONG_NUMBER.sub(_mask, text)


class BillKind(StrEnum):
    SUPPLIER = "supplier_bill"
    UTILITY = "utility_bill"
    LOAN = "loan_paper"
    SALE = "sale_by_shop"
    STATEMENT = "bank_statement"
    OTHER = "not_a_bill"


class BillItem(BaseModel):
    name: str | None = None
    quantity: str | None = None
    amount: Decimal | None = None


class Row(BaseModel):
    """One row of a bank statement, as printed."""
    date: str | None = None
    name: str | None = None
    paid_in: str | None = None
    paid_out: str | None = None
    balance: str | None = None


class Bill(BaseModel):
    kind: BillKind | None = None
    from_name: str | None = None
    to_name: str | None = None
    bill_number: str | None = None
    bill_date: str | None = None
    due_date: str | None = None
    total_text: str | None = None
    total: Decimal | None = None
    payment: Literal["paid", "credit", "not_said"] | None = None
    items: list[BillItem] | None = None
    statement: list[Row] | None = None
    unsure: list[str] = []  # fields the reader was not sure about

    @property
    def words(self) -> str:
        """How the card names the paper."""
        total = None if self.kind is BillKind.STATEMENT else self.total_text  # what is left in the bank is no bill
        return hide_accounts(" ".join(part.strip() for part in (self.from_name, self.bill_number, total) if part)[:200])


def _same(name: str | None, ours: list[str]) -> bool:
    return bool(name) and normal(name or "") in {normal(o) for o in ours}


def _totals(bill: Bill) -> tuple[int | None, list[int]]:
    """The total in paise when it is certain, or else the figures to choose from."""
    printed = parse_printed_amount(bill.total_text or "")
    read = int(bill.total * 100) if bill.total and bill.total > 0 else None
    items = [i.amount for i in bill.items or []]
    added = int(sum(a for a in items if a) * 100) if items and None not in items else None
    seen = [p for p in dict.fromkeys((printed, read, added)) if p]
    if printed and printed == read and "total" not in bill.unsure and added in (None, printed):
        return printed, []
    return None, seen


def _item_name(printed: str) -> str:
    """ "Cheeni / चीनी" is Cheeni and "Aata 10 kg" is Aata, so it matches what is said aloud."""
    name = printed.split("/")[0].strip()
    return (re.split(r"\s+(?=\d)", name)[0] or name)[:60]


def _items(bill: Bill) -> list[BoughtItem]:
    named = [i for i in bill.items or [] if i.name and i.name.strip()]
    printed = parse_printed_amount(bill.total_text or "")
    adds_up = bool(printed) and all(i.amount for i in named) and sum(int((i.amount or 0) * 100) for i in named) == printed
    found = []
    for item in named[:_MOST_ITEMS]:
        full = (item.name or "").split("/")[0].strip()
        bought = BoughtItem(name=_item_name(full), quantity=(item.quantity or "")[:40] or None)
        if adds_up and item.amount and (one := price_of_one(item.quantity, int(item.amount * 100))):
            pack = full.removeprefix(bought.name).strip()  # a 10 kg sack and a 5 kg sack are different things
            bought.price_paise, bought.price_unit = one[0], (f"{one[1]} ({pack})" if pack else one[1])[:40]
        found.append(bought)
    return found


def to_draft(bill: Bill, *, shop: str, owner: str, today: date, read_at: datetime) -> Draft | None:
    """None when there is nothing to write: not a bill, or a sale that was paid on the spot."""
    ours_to_collect = _same(bill.from_name, [shop, owner]) or bill.kind is BillKind.SALE
    other = bill.to_name if ours_to_collect else bill.from_name
    amount, choices = _totals(bill)
    if bill.kind in (None, BillKind.OTHER, BillKind.STATEMENT) or not other or not (amount or choices):
        return None
    if ours_to_collect and bill.payment == "paid":
        return None

    party = PartyRef(text=other.strip()[:60], printed="from_name" not in bill.unsure)
    written = parse_printed_date(bill.bill_date or "")
    seen = parse_printed_date(bill.due_date or "")
    due, maybe = (None, seen) if "due_date" in bill.unsure else (seen, None)
    number = None if bill.kind is BillKind.LOAN else bill.bill_number  # a loan account is the same every month
    facts = BillFacts(issuer=normal(bill.from_name or ""), number=(number or "").strip()[:40] or None)
    line: EntryLine | DueLine
    if bill.kind is BillKind.LOAN or (bill.kind is BillKind.UTILITY and bill.payment != "paid"):
        loan = bill.kind is BillKind.LOAN
        line = DueLine(
            to_pay=not ours_to_collect, party=party, amount_paise=amount, amount_choices=choices,
            due_day=due, due_checked=due is not None, ask_due=due is None, due_maybe=maybe,
            ask_side=loan and not ours_to_collect and not _same(bill.to_name, [shop, owner]),
            add_to_khata=None if loan else False,  # a light bill is a reminder, not a debt in the khata
        )
        return Draft(lines=[line], spoken_at=read_at, bill=facts)

    if ours_to_collect:
        kind: EntryType | None = E.CREDIT_SALE
    elif bill.kind is BillKind.UTILITY:
        kind = E.EXPENSE
    else:
        kind = {"credit": E.PURCHASE_CREDIT, "paid": E.PURCHASE_CASH}.get(bill.payment or "")
        facts.items = _items(bill)
    line = EntryLine(
        type=kind, type_checked=kind is not None, could_be=[] if kind else list(BILL_PAID_OR_NOT), party=party,
        amount_paise=amount, amount_choices=choices, day=written if written and written < today else None,
    )
    if kind not in (E.EXPENSE, E.PURCHASE_CASH):
        line.due_day, line.due_checked, line.ask_due, line.due_maybe = due, due is not None, due is None, maybe
    return Draft(lines=[line], spoken_at=read_at, bill=facts)
