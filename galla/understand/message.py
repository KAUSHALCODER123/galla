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
from .bill import Bill, BillKind, hide_accounts, to_draft
from .lines import BillFacts, Draft, EntryLine, PartyRef

LONGEST = 4000
# A whole printed figure: not a part of a date, of a longer number or of a masked account.
_FIGURE = re.compile(r"(?<![\dX])(?<!\d[/.,-])\d+(?:,\d+)*(?:\.\d{1,2})?(?!\d|[/.,-]\d)")
MOST = 10
# "or" alone, as in OTPs, would miss "one-time password". A false alarm only means: nothing is read.
_OTP = re.compile(
    r"(?<![a-z])otps?(?![a-z])|one[\s-]?time[\s-]?(?:pass|code|pin)|(?:verification|security|login|authentication) code|"
    r"\bcode\s*(?:is|:)\s*\d|\d{4,8} is your\b.{0,40}\bcode|pass(?:word|code)\s*(?:is|:)|\bcvv\b|\b(?:upi |atm |m)pin\b|"
    r"ओ\s?टी\s?पी|ओ\s?टि\s?पि|ও\s?টি\s?পি|ઓ\s?ટી\s?પી|ઓ\s?ટિ\s?પિ|[ಒಓ]\s?ಟಿ\s?ಪಿ|[ഒഓ]\s?ടി\s?പി|ଓ\s?ଟି\s?ପି|ਓ\s?ਟੀ\s?ਪੀ|"
    r"ஓ\.?\s?டி\.?\s?பி|ఓ\s?ట[ిీ]\s?ప[ిీ]",
    re.IGNORECASE,
)
_LINK = re.compile(
    r"(?:https?://|www\.)\S+|"
    r"\b[\w-]+(?:\.[\w-]+)*\.(?:com|in|co|net|org|ly|me|xyz|info|link|app|io)(?:/\S*)?(?=\W|$)",
    re.IGNORECASE,
)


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


def clean(text: str) -> tuple[str, bool]:
    """What may be sent to be read, and whether a link was cut out of it."""
    safe, links = _LINK.subn("[link]", text[:LONGEST].replace("\0", " "))
    return hide_accounts(safe), links > 0


def _in(part: str | None, text: str) -> str | None:
    """The part, when it is really there. The reader must copy, not make up."""
    plain = " ".join((part or "").split())
    return plain if plain and plain.casefold() in " ".join(text.split()).casefold() else None


def _amount_in(part: str | None, text: str) -> str | None:
    """The amount, when that figure is really there. The reader may write "Rs." where the message has "ரூ."."""
    paise = parse_printed_amount(part or "")
    return part if paise and paise in {parse_printed_amount(figure) for figure in _FIGURE.findall(text)} else None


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


def to_card(paper: Paper, text: str, *, shop: str, owner: str, today: date, read_at: datetime, linked: bool,
            sure: bool = True) -> Draft | None:
    """None when it is not about money, or its name or amount is not in the message."""
    name, amount = _in(paper.name, text), _amount_in(paper.amount_text, text)
    if paper.kind is PaperKind.OTHER or not name or not amount or not (paise := parse_printed_amount(amount)):
        return None
    if paper.kind in (PaperKind.RECEIVED, PaperKind.PAID):
        day = parse_printed_date(_in(paper.date_text, text) or "")
        line = EntryLine(
            type=EntryType.PAYMENT_RECEIVED if paper.kind is PaperKind.RECEIVED else EntryType.SUPPLIER_PAID,
            party=PartyRef(text=name[:60], printed=True), amount_paise=paise if sure else None,
            amount_choices=[] if sure else [paise], pot=Pot.BANK, pot_said=True,
            day=day if day and day < today else None,
        )
        return Draft(lines=[line], spoken_at=read_at, bill=BillFacts(issuer=normal(name), linked=linked))
    bill = _bill(paper.model_copy(update={"name": name}), amount, text, owner)
    draft = to_draft(bill, shop=shop, owner=owner, today=today, read_at=read_at)
    if draft and draft.bill:
        draft.bill.linked = linked
    return draft
