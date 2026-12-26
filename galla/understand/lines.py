"""Draft lines: the state a card is in while its questions are being answered."""
import re
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from ..core.amounts import parse_amount
from ..core.entries import NEEDS_PARTY, EntryType, Pot
from ..core.instalments import MOST, Every
from ..core.native import number_alone, without_ending
from ..core.script import key, keys
from ..core.stock import unit_name
from . import rules
from .heard import Heard, HeardEntry, Intent, StockType


class PartyRef(BaseModel):
    """A person named in a draft. `id` is set once we are sure who it is."""

    text: str
    id: UUID | None = None
    is_new: bool = False
    printed: bool = False  # read from a bill, so it was not misheard


class Repeat(BaseModel):
    """A debt paid in parts. `times` stays empty until it is said, or worked out from the khata."""

    every: Every
    each_paise: int | None = None  # empty when the line's own amount is one part
    times: int | None = None
    until_text: str | None = None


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
    cheque: bool = False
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
    repeat: Repeat | None = None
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
    repeat: Repeat | None = None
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
    price_paise: int | None = None  # of one unit
    price_unit: str | None = None


Line = Annotated[EntryLine | DueLine | CountLine | StockLine, Field(discriminator="kind")]


class BoughtItem(BaseModel):
    name: str
    quantity: str | None = None
    price_paise: int | None = None  # of one unit, and only when the rows add up to the printed total
    price_unit: str | None = None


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
    if len(words) > 2 and said[-1] in rules.SENT_BY | rules.HOME and said[-2] in rules.OF:
        words = words[:-2]  # "Gupta ji ka aadmi" came for Gupta ji, and "Sunita ke ghar" is Sunita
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
    spoken_amount = _spoken(heard.amount_text, rules.last_amount(transcript))  # in "700 nahi 800" the 700 was a slip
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
    said = rules.Clause(words)
    if (
        kind in (EntryType.CUSTOMER_RETURN, EntryType.SUPPLIER_RETURN)
        and not said.names_goods() and said.has(rules.CASH, rules.BANK)
    ):  # "returned 300 in cash"
        ours = [e.type for e in rules.understand(words).entries]
        kind = EntryType.PAYMENT_RECEIVED if ours == [EntryType.PAYMENT_RECEIVED] else None
    side = {"they_owe_shop": True, "to_bank": True, "shop_owes_them": False, "to_cash": False}
    cheque = said.by_cheque()  # money in the bank one day, never in the cash box
    return EntryLine(
        type=kind,
        party=party,
        amount_text=amount_text,
        model_rupees=heard.amount_rupees if amount_text or not heard.amount_text else None,
        pot=Pot.BANK if cheque or heard.money_pot == "bank" else Pot.CASH,
        pot_said=cheque or heard.money_pot != "unknown",
        cheque=cheque,
        refunded=heard.refunded,
        positive=side.get(heard.side),
        due_text=heard.due_text,
        happened_text=_day(heard.happened_text),
        source_words=words,
    )


def _one_amount(words: str) -> bool:
    """ "1 dozen ande diye, ₹84 baaki" has one amount. So has "400 diye"."""
    return len(re.findall(r"₹\s?\d[\d,]*", words) or re.findall(r"\d[\d,]*", words)) == 1


def _not_paid(line: Line) -> bool:
    if isinstance(line, DueLine) and line.amount_text is None:
        clause = rules.Clause(line.source_words)
        return clause.has(rules.NOT) and clause.has(rules.GAVE) and not clause.has(rules.WILL)
    """ "Ramesh ne paisa nahi diya" and "udhaar mat dena" are not money, even when a model makes an entry of it."""
    if not isinstance(line, EntryLine) or line.amount_text:
        return False
    said = set(keys(line.source_words))
    return _DONT in said or (line.type in (None, EntryType.PAYMENT_RECEIVED) and bool(_NOT & said))


def _what_we_heard(line: EntryLine) -> None:
    """Puts back what a model sometimes leaves out: the day, and that "bank se nikale" went to the cash box.

    Also two kinds that one phrase settles. The card still shows it, and still needs its yes.
    """
    ours = rules.understand(line.source_words).entries
    if len(ours) != 1:
        return
    if ours[0].type == EntryType.TRANSFER and line.type is not EntryType.TRANSFER and line.party is None:
        line.type, line.positive = EntryType.TRANSFER, ours[0].side == "to_bank"
    said, one = rules.Clause(line.source_words), ours[0].type
    if one == EntryType.DISCOUNT_GIVEN and line.type is not EntryType.DISCOUNT_RECEIVED:
        line.type = EntryType.DISCOUNT_GIVEN  # "100 chhod diye"
    if one == EntryType.PURCHASE_CASH and line.type is EntryType.PURCHASE_CREDIT and (
        said.has(rules.PAISA) and said.has(rules.GAVE)
    ):
        line.type = EntryType.PURCHASE_CASH  # "maal liya, paise de diye"
    if one == EntryType.CREDIT_SALE and line.type is EntryType.CASH_LENT and said.priced_goods() and not said.has(rules.CASH):
        line.type = EntryType.CREDIT_SALE  # "200 ka recharge, udhaar mein"
    if one in (EntryType.CUSTOMER_RETURN, EntryType.SUPPLIER_RETURN) and line.type in (
        EntryType.CUSTOMER_RETURN, EntryType.SUPPLIER_RETURN,
    ):
        line.type = EntryType(one)  # "ne" brought it back, "ko" got it back
    if line.type in (EntryType.OWNER_ADDED, EntryType.TRANSFER) and one == EntryType.SUPPLIER_PAID and ours[0].party_text:
        line.type = EntryType.SUPPLIER_PAID  # "Gupta ji ke khate mein 2000 online daale" is not the owner's own money
        line.party = line.party or PartyRef(text=rules.as_said(ours[0].party_text.split(), line.source_words))
    if line.amount_text is None and line.model_rupees is None and _one_amount(rules.last_amount(line.source_words)):
        line.amount_text, line.model_rupees = ours[0].amount_text, ours[0].amount_rupees  # one number, written with its ₹
    if not line.happened_text and not line.due_text:
        line.happened_text, line.due_text = _day(ours[0].happened_text), ours[0].due_text


def _one_thing(heard: Heard, transcript: str) -> list[HeardEntry]:
    """What to write when the model made too much, or nothing, of a sentence our own rules read as one entry.

    "2000 ka maal liya, paise de diye" is one purchase, not a purchase and a payment. "310 likh loon?" asks to
    write, not for an answer. The card still needs its yes.
    """
    ours = rules.understand(transcript)
    if len(ours.entries) != 1 or ours.question or not isinstance(one := ours.entries[0].type, EntryType):
        return heard.entries
    rupees = ours.entries[0].amount_rupees
    if rupees is None:
        return heard.entries
    if not heard.entries:
        nothing_else = heard.intent not in (Intent.CORRECTION, Intent.REJECT) and not heard.stock
        return ours.entries if nothing_else and one in NEEDS_PARTY and ours.entries[0].party_text else heard.entries
    people = {tuple(keys(e.party_text)) for e in heard.entries if e.party_text}
    if len(heard.entries) > 1 and len(people) <= 1 and {e.amount_rupees for e in heard.entries} <= {None, rupees}:
        return ours.entries
    return heard.entries


_OWED = (EntryType.LOAN_TAKEN, EntryType.PURCHASE_CREDIT, EntryType.CREDIT_SALE, EntryType.CASH_LENT)


def _in_parts(drafts: list[Draft], transcript: str) -> list[Draft]:
    """ "Suresh se 10000 liya, har mahine 2000 dunga, 5 kist" is one loan with parts: one card, not three."""
    parts = rules.in_parts(transcript)
    if parts is None or not drafts:
        return drafts
    lines = [x for d in drafts for x in d.lines if isinstance(x, EntryLine | DueLine)]
    if not rules.Clause(transcript).has(rules.GAVE):  # "Saral Finance ki mahine ki kist 4250": nothing was paid yet
        for d in drafts:
            if isinstance(x := d.lines[0], EntryLine) and x.type in (None, EntryType.LOAN_REPAID) and x.party and x.amount_text:
                d.lines = [DueLine(to_pay=True, party=x.party, amount_text=x.amount_text, model_rupees=x.model_rupees,
                                   source_words=x.source_words)]
        lines = [x for d in drafts for x in d.lines if isinstance(x, EntryLine | DueLine)]
    new_debt = next((x for x in lines if isinstance(x, EntryLine) and x.type in _OWED and parts.rupees), None)
    debt = new_debt or next((x for x in lines if isinstance(x, DueLine)), None)
    if debt is None:  # "har mahine 2000 dena hai" was read as 2,000 spent
        ours = [e for e in rules.understand(transcript).entries if e.type in ("due_to_pay", "due_to_receive")]
        if len(ours) != 1 or len(drafts) != 1 or not isinstance(owed := _line(ours[0], transcript), DueLine):
            return drafts
        debt = owed
        drafts = [Draft(lines=[debt], spoken_at=drafts[0].spoken_at)]
    debt.repeat = Repeat(
        every=parts.every, each_paise=parts.rupees * 100 if new_debt and parts.rupees else None,
        times=parts.times if parts.times and 0 < parts.times <= MOST else None, until_text=parts.until_text,
    )
    debt.due_text = parts.day_text
    said = {str(n) for n in (parts.rupees, parts.times) if n}

    def the_same(line: Line) -> bool:
        """What a model made of the parts, or of how many there are."""
        if not isinstance(line, EntryLine | DueLine) or line is debt:
            return False
        other = debt.party and line.party and keys(line.party.text) != keys(debt.party.text)
        vague = isinstance(line, DueLine) or line.type is None
        return not other and vague and str(line.model_rupees or "") in said
    return [d for d in drafts if not the_same(d.lines[0])]


def _item(text: str, quantity: str | None) -> str:
    """ "Surf Excel ka packet" is Surf Excel, and "Tel 5 litre" is Tel when 5 litre is how much came."""
    words, count = text.split(), keys((quantity or "").partition(" ")[0])
    while len(words) > 1 and (key(words[-1]) in rules.KG | rules.OF or keys(words[-1]) == count):
        words.pop()
    return " ".join(words)


def to_drafts(heard: Heard, transcript: str, spoken_at: datetime) -> list[Draft]:
    """One card per thing that happened. A part-paid sale stays on one card."""
    drafts: list[Draft] = []
    last: EntryLine | None = None
    entries = _one_thing(heard, transcript)
    if len(entries) == 1 and not heard.stock and not heard.question:
        entries = [entries[0].model_copy(update={"source_words": transcript})]  # a part of it can miss who it was
    if entries and all(e.party_text is None and e.amount_text is None for e in entries) and not heard.stock:
        ours = rules.understand(transcript)  # "dahi khatta ho gaya" is about goods, and nobody and no money was named
        if ours.stock and not ours.entries:
            named = [s.model_copy(update={"item_text": rules.as_said(s.item_text.split(), transcript)}) for s in ours.stock]
            entries, heard = [], heard.model_copy(update={"stock": named})
    rate = rules.rate_said(transcript)
    came = heard.stock
    if rate and not any(e.party_text for e in entries):  # a model can take the price for how much came
        came = rules.understand(transcript).stock or came
    if not (rate and len(came) == 1 and came[0].type is StockType.ARRIVED):
        rate = None
    if rate:  # "tel 5 litre aaya, 140 rupaye litre" says what one costs, not that 140 was paid
        not_money = (None, rate[0], parse_amount((came[0].quantity_text or "").partition(" ")[0]))
        entries = [e for e in entries if e.party_text or parse_amount(number_alone(e.amount_text or "") or "") not in not_money]
        heard = heard.model_copy(update={"stock": came})
    for item in entries:
        line = _line(item, transcript)
        if _not_paid(line):
            continue
        if isinstance(line, EntryLine):
            _what_we_heard(line)
            if rate and line.model_rupees == rate[0] and not rules.just_one(came[0].quantity_text):
                line.amount_text = line.model_rupees = None  # the price of one, so ask what all of it cost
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
            opened = len(heard.stock) == 1 and rules.last_one_opened(transcript)  # the last box is open: not finished yet
            stock = StockLine(
                type=StockType.RUNNING_LOW if opened else signal.type, item=_item(signal.item_text, signal.quantity_text),
                quantity=signal.quantity_text,
                order=signal.order or opened or signal.type in (StockType.RAN_OUT, StockType.RUNNING_LOW),
            )
            if rate:
                stock.price_paise, stock.price_unit = rate[0] * 100, unit_name(rate[1])
            drafts.append(Draft(lines=[stock], spoken_at=spoken_at))
    return _in_parts(drafts, transcript)
