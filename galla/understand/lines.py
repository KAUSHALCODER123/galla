"""Draft lines: the state a card is in while its questions are being answered."""
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from ..core.entries import EntryType, Pot
from ..core.native import number_alone, without_ending
from ..core.script import key, keys
from . import rules
from .heard import Heard, HeardEntry, StockType


class PartyRef(BaseModel):
    """A person named in a draft. `id` is set once we are sure who it is."""

    text: str
    id: UUID | None = None
    is_new: bool = False
    printed: bool = False  # read from a bill, so it was not misheard


class EntryLine(BaseModel):
    kind: Literal["entry"] = "entry"
    type: EntryType | None
    type_checked: bool = False  # the shopkeeper told us the direction
    could_be: list[EntryType] = []  # a bill that does not say if it was paid
    party: PartyRef | None = None
    amount_text: str | None = None
    model_rupees: int | None = None
    amount_paise: int | None = None
    amount_choices: list[int] = []  # a bill with two totals, in paise
    pot: Pot = Pot.CASH
    pot_said: bool = False
    refunded: bool = False
    positive: bool | None = None
    due_text: str | None = None
    due_day: date | None = None
    due_checked: bool = False
    ask_due: bool = False
    due_maybe: date | None = None  # a last date the reader was not sure of
    happened_text: str | None = None
    day: date | None = None  # None: today
    at: datetime | None = None  # the exact moment, when it stands in for an entry already written
    in_last_count: bool | None = None
    write_off_checked: bool = False
    source_words: str = ""


class DueLine(BaseModel):
    kind: Literal["due"] = "due"
    to_pay: bool
    ask_side: bool = False  # a loan paper that does not say who owes whom
    party: PartyRef | None = None
    amount_text: str | None = None
    model_rupees: int | None = None
    amount_paise: int | None = None
    amount_choices: list[int] = []
    due_text: str | None = None
    due_day: date | None = None
    due_checked: bool = False
    ask_due: bool = False
    due_maybe: date | None = None  # a last date the reader was not sure of
    add_to_khata: bool | None = None  # the khata does not show this debt yet: add it?
    source_words: str = ""


class CountLine(BaseModel):
    kind: Literal["count"] = "count"
    amount_text: str | None = None
    model_rupees: int | None = None
    amount_paise: int | None = None
    source_words: str = ""


class StockLine(BaseModel):
    kind: Literal["stock"] = "stock"
    type: StockType
    item: str
    quantity: str | None = None
    order: bool = False


Line = Annotated[EntryLine | DueLine | CountLine | StockLine, Field(discriminator="kind")]


class BoughtItem(BaseModel):
    name: str
    quantity: str | None = None


class BillFacts(BaseModel):
    """What a card made from a bill keeps, to spot the same bill twice and to note what came in."""

    issuer: str
    number: str | None = None
    items: list[BoughtItem] = []
    linked: bool = False  # the message had a link in it


class Draft(BaseModel):
    """One card. Its lines are saved together or not at all."""

    lines: list[Line]
    spoken_at: datetime
    bill: BillFacts | None = None
    replaces: list[UUID] = []  # the saved entry each line stands in for, in the same order
    removes: bool = False  # nothing is written in their place


_NOT = {key(w) for w in "nahi nahin nai na nako".split()}
_DONT = key("mat")
_PERIOD = {key(w) for w in "mahine mahina hafte hafta month week is ka ke ki".split()}
_AFTER_A_NAME = {key(w) for w in "ko ne se".split()}


def _spoken(text: str | None, transcript: str) -> str | None:
    """The model must copy words, so drop any it did not hear. Dropped means we ask."""
    said = set(keys(transcript))
    return text.strip() if text and text.strip() and set(keys(text)) <= said else None


def _spoken_name(text: str | None, transcript: str) -> str | None:
    """Southern languages join "to" and "from" to the name: ரமேஷ் is heard as ரமேஷுக்கு."""
    words = (text or "").split()
    while len(words) > 1 and key(words[-1]) in _AFTER_A_NAME:  # the model copied "Mohan ko"
        words.pop()
    said = [key(w) for w in words]
    if len(words) > 2 and said[-1] in rules.SENT_BY and said[-2] in rules.OF:
        words = words[:-2]  # "Gupta ji ka aadmi" came for Gupta ji
    if not (name := without_ending(" ".join(words))):
        return None
    said = keys(transcript)
    if _spoken(name, transcript):
        return name
    joined = not name.isascii() and all(
        len(part) > 2 and any(word.startswith(part) and len(word) - len(part) < 6 for word in said) for part in keys(name)
    )
    return name if joined else None


def _day(text: str | None) -> str | None:
    """ "600 diye mahine ke" says what the money was for, not when it was given."""
    return text if set(keys(text or "")) - _PERIOD else None


def _line(heard: HeardEntry, transcript: str) -> Line:
    words = _spoken(heard.source_words, transcript) or transcript
    name = _spoken_name(heard.party_text, transcript)
    party = PartyRef(text=name) if name else None
    spoken_amount = _spoken(heard.amount_text, transcript)
    amount_text = number_alone(spoken_amount) if spoken_amount else None
    if heard.type in ("cash_count", EntryType.COUNT_ADJUSTMENT):  # only a day close adjusts the cash
        return CountLine(
            amount_text=amount_text, model_rupees=heard.amount_rupees, source_words=words
        )
    if heard.type in ("due_to_pay", "due_to_receive"):
        return DueLine(
            to_pay=heard.type == "due_to_pay",
            party=party,
            amount_text=amount_text,
            model_rupees=heard.amount_rupees,
            due_text=heard.due_text,
            source_words=words,
        )
    kind = None if heard.type == "unclear" else EntryType(heard.type)
    if kind in (EntryType.CUSTOMER_RETURN, EntryType.SUPPLIER_RETURN) and not rules.Clause(words).names_goods():
        kind = None if rules.Clause(words).has(rules.CASH, rules.BANK) else kind  # "returned 300 in cash"
    side = {"they_owe_shop": True, "to_bank": True, "shop_owes_them": False, "to_cash": False}
    return EntryLine(
        type=kind,
        party=party,
        amount_text=amount_text,
        model_rupees=heard.amount_rupees,
        pot=Pot.BANK if heard.money_pot == "bank" else Pot.CASH,
        pot_said=heard.money_pot != "unknown",
        refunded=heard.refunded,
        positive=side.get(heard.side),
        due_text=heard.due_text,
        happened_text=_day(heard.happened_text),
        source_words=words,
    )


def _not_paid(line: Line) -> bool:
    """ "Ramesh ne paisa nahi diya" and "udhaar mat dena" are not money, even when a model makes an entry of it."""
    if not isinstance(line, EntryLine) or line.amount_text:
        return False
    said = set(keys(line.source_words))
    return _DONT in said or (line.type in (None, EntryType.PAYMENT_RECEIVED) and bool(_NOT & said))


def _what_we_heard(line: EntryLine) -> None:
    """Puts back what a model sometimes leaves out: the day, and that "bank se nikale" went to the cash box."""
    ours = rules.understand(line.source_words).entries
    if len(ours) != 1:
        return
    if ours[0].type == EntryType.TRANSFER and line.type is not EntryType.TRANSFER and line.party is None:
        line.type, line.positive = EntryType.TRANSFER, ours[0].side == "to_bank"
    if not line.happened_text and not line.due_text:
        line.happened_text, line.due_text = _day(ours[0].happened_text), ours[0].due_text


def to_drafts(heard: Heard, transcript: str, spoken_at: datetime) -> list[Draft]:
    """One card per thing that happened. A part-paid sale stays on one card."""
    drafts: list[Draft] = []
    last: EntryLine | None = None
    for item in heard.entries:
        line = _line(item, transcript)
        if _not_paid(line):
            continue
        if isinstance(line, EntryLine):
            _what_we_heard(line)
        if (
            isinstance(line, EntryLine)
            and line.type is EntryType.PAYMENT_RECEIVED
            and last is not None
            and last.type is EntryType.CREDIT_SALE
            and last.source_words == line.source_words
        ):
            line.type_checked = True  # "500 ka saman diya, 200 diya": the sale makes the direction clear
            drafts[-1].lines.append(line)
        else:
            drafts.append(Draft(lines=[line], spoken_at=spoken_at))
        last = line if isinstance(line, EntryLine) else None
    sold = {k for d in drafts for x in d.lines if isinstance(x, EntryLine) and x.type is EntryType.CREDIT_SALE
            for k in keys(x.source_words)}
    for signal in heard.stock:
        if signal.type in (StockType.STILL_THERE, StockType.ARRIVED) and set(keys(signal.item_text)) <= sold:
            continue  # the goods that were just sold on udhaar
        if signal.item_text.strip():
            stock = StockLine(
                type=signal.type, item=signal.item_text.strip(), quantity=signal.quantity_text, order=signal.order
            )
            drafts.append(Draft(lines=[stock], spoken_at=spoken_at))
    return drafts
