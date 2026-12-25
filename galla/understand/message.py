"""A pasted SMS, email or bank statement, turned into draft cards.

It may be a trick, so it is only ever information. Links are cut out, long numbers are masked, and an OTP is
never read at all. A name or amount counts only when it is really in the text.
"""
import re
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel

from ..core.amounts import parse_printed_amount
from ..core.dates import parse_printed_date
from ..core.entries import EntryType, Pot
from ..core.names import normal
from .bill import Bill, BillKind, to_draft
from .lines import BillFacts, Draft, EntryLine, PartyRef

LONGEST = 4000
MOST = 10
# "or" alone, as in OTPs, would miss "one-time password". A false alarm only means: nothing is read.
_OTP = re.compile(
    r"\botp\b|one[\s-]?time[\s-]?pass|verification code|ओटीपी|ও টি পি|ஓடிபி|ఓటీపీ|\bcvv\b|\bupi pin\b",
    re.IGNORECASE,
)
_LINK = re.compile(
    r"(?:https?://|www\.)\S+|"
    r"\b[\w-]+(?:\.[\w-]+)*\.(?:com|in|co|net|org|ly|me|xyz|info|link|app|io)(?:/\S*)?(?=\W|$)",
    re.IGNORECASE,
)
_LONG_NUMBER = re.compile(r"(?<![\d,.])[\dXx*]*\d[\dXx* -]{4,}\d{4}(?![\d,])")


class PaperKind(StrEnum):
    SUPPLIER = "supplier_bill"
    UTILITY = "utility_bill"
    LOAN = "loan_due"
    RECEIVED = "money_received"
    PAID = "money_paid"
    OTHER = "other"


class Paper(BaseModel):
    """One thing the message says, in its own words."""

    kind: PaperKind
    name: str | None = None
    amount_text: str | None = None
    due_text: str | None = None
    date_text: str | None = None
    number: str | None = None


class Message(BaseModel):
    papers: list[Paper] = []


def is_secret(text: str) -> bool:
    return bool(_OTP.search(text))


def _mask(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match[0])
    return f"XX{digits[-4:]}" if len(digits) >= 9 or re.search(r"[Xx*]", match[0]) else match[0]


def clean(text: str) -> tuple[str, bool]:
    """What may be sent to be read, and whether a link was cut out of it."""
    safe, links = _LINK.subn("[link]", text[:LONGEST])
    return _LONG_NUMBER.sub(_mask, safe), links > 0


def _in(part: str | None, text: str) -> str | None:
    """The part, when it is really there. The reader must copy, not make up."""
    plain = " ".join((part or "").split())
    return plain if plain and plain.casefold() in " ".join(text.split()).casefold() else None


def _bill(paper: Paper, amount: str, text: str, owner: str) -> Bill:
    paise = parse_printed_amount(amount)
    kinds = {PaperKind.SUPPLIER: BillKind.SUPPLIER, PaperKind.UTILITY: BillKind.UTILITY, PaperKind.LOAN: BillKind.LOAN}
    number = _in(paper.number, text)
    return Bill(
        kind=kinds[paper.kind], from_name=paper.name, to_name=owner,
        bill_number=None if number and number.startswith("XX") else number,  # a masked account is the same every month
        bill_date=_in(paper.date_text, text),
        due_date=_in(paper.due_text, text), total_text=amount, total=Decimal(paise or 0) / 100, payment="credit",
    )


def to_card(paper: Paper, text: str, *, shop: str, owner: str, today: date, read_at: datetime, linked: bool) -> Draft | None:
    """None when it is not about money, or its name or amount is not in the message."""
    name, amount = _in(paper.name, text), _in(paper.amount_text, text)
    if paper.kind is PaperKind.OTHER or not name or not amount or not (paise := parse_printed_amount(amount)):
        return None
    if paper.kind in (PaperKind.RECEIVED, PaperKind.PAID):
        day = parse_printed_date(_in(paper.date_text, text) or "")
        line = EntryLine(
            type=EntryType.PAYMENT_RECEIVED if paper.kind is PaperKind.RECEIVED else EntryType.SUPPLIER_PAID,
            party=PartyRef(text=name[:60], printed=True), amount_paise=paise, pot=Pot.BANK, pot_said=True,
            day=day if day and day < today else None,
        )
        return Draft(lines=[line], spoken_at=read_at, bill=BillFacts(issuer=normal(name), linked=linked))
    bill = _bill(paper.model_copy(update={"name": name}), amount, text, owner)
    draft = to_draft(bill, shop=shop, owner=owner, today=today, read_at=read_at)
    if draft and draft.bill:
        draft.bill.linked = linked
    return draft
