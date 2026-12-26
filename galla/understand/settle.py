"""The safety gate. Checks a draft line in plain code and returns the one question to ask next.

No question means every part is clear and the card may show "Haan, likho". Nothing here saves.
"""
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from ..core.amounts import parse_amount
from ..core.dates import When, midday, month_end, parse_date
from ..core.entries import NEEDS_PARTY, SHAPES, EntryType, Pot, moves_money
from ..core.instalments import MOST, how_many, pay_day
from ..core.names import Known, find, normal
from ..core.phrase import Phrase, Rupees, phrase
from ..core.reply import Reply, read_reply
from ..core.script import keys
from .lines import CountLine, DueLine, EntryLine, Line, PartyRef, StockLine
from .rules import CASH, CREDIT, GAVE, KO, MONTHLY, NE, SE, TOOK, WORKER, Clause

E = EntryType
JUST_COUNTED = timedelta(minutes=10)
_UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)
NEW, YES, NO, LATER = "new", "yes", "no", "later"
_PAISE = "paise:"


@dataclass(frozen=True)
class Person:
    id: UUID
    name: str
    detail: str | None = None
    balance: int = 0
    roles: frozenset[str] = frozenset()

    @property
    def goes_both_ways(self) -> bool:
        return "customer" in self.roles and bool(self.roles & {"lender", "supplier"})


@dataclass(frozen=True)
class Facts:
    today: date
    spoken_at: datetime
    people: Sequence[Person]
    counted_at: datetime | None = None
    counted_day: date | None = None
    counted_cash: int = 0

    def person(self, party_id: UUID | None) -> Person | None:
        return next((p for p in self.people if p.id == party_id), None)


@dataclass(frozen=True)
class Option:
    value: str
    label: Phrase


@dataclass(frozen=True)
class Question:
    id: str
    ask: Phrase
    options: tuple[Option, ...] = ()


def _yes_no(question_id: str, ask: Phrase, yes: str = "yes", no: str = "no") -> Question:
    return Question(question_id, ask, (Option(YES, phrase(yes)), Option(NO, phrase(no))))


# --- amount ---------------------------------------------------------------------------------


def _amount(line: EntryLine | DueLine | CountLine, balance: int = 0) -> Question | None:
    if line.amount_paise is not None:
        return None
    if not isinstance(line, CountLine) and line.amount_choices:
        options = tuple(Option(f"{_PAISE}{p}", phrase("just_amount", amount=Rupees(p))) for p in line.amount_choices)
        return Question("amount", phrase("ask_bill_amount" if len(options) > 1 else "ask_amount_right"), options)
    ours = parse_amount(line.amount_text or "")
    # The model's number counts only when our own reading of the same words agrees.
    if ours is not None and ours == line.model_rupees:
        line.amount_paise = ours * 100
        return None
    if isinstance(line, CountLine):
        return Question("amount", phrase("ask_cash"))
    if ours is not None and line.model_rupees:
        both = sorted({ours, line.model_rupees})
        return Question("amount", phrase("ask_amount"), tuple(_rupee_option(r * 100) for r in both))
    if isinstance(line, DueLine) and balance:
        return Question("amount", phrase("ask_amount"), (_rupee_option(balance),))
    return Question("amount", phrase("ask_amount"))


def _rupee_option(paise: int) -> Option:
    return Option(str(paise // 100), phrase("just_amount", amount=Rupees(paise)))


# --- person ---------------------------------------------------------------------------------


def _party(line: EntryLine | DueLine, facts: Facts) -> Question | None:
    ref = line.party
    if ref is None:
        return Question("party", phrase("ask_name"))
    if ref.id or (ref.is_new and not ref.printed):
        return None
    match = find(ref.text, [Known(p.id, p.name) for p in facts.people])
    if ref.is_new:  # nobody was asked, so look again: another card may have added this name since
        ref.id = match.same[0] if len(match.same) == 1 else None
        return None
    if len(match.same) == 1:
        ref.id = match.same[0]
        return None
    options = tuple(_person_option(person) for pid in match.same or match.close if (person := facts.person(pid)))
    if match.same:
        return Question("party", phrase("ask_which", name=ref.text), options)
    if ref.printed and not options:
        ref.is_new = True  # a printed name was not misheard, and the card says it is new
        return None
    # Never add a person silently. Rakesh and Ramesh sound alike, so the close names come first.
    new = Option(NEW, phrase("add_new", name=ref.text))
    ask = phrase("ask_new_or_close" if options else "ask_new", name=ref.text)
    return Question("party", ask, (*options, new))


def _person_option(person: Person) -> Option:
    if person.detail:
        return Option(str(person.id), phrase("name_detail", name=person.name, detail=person.detail))
    return Option(str(person.id), phrase("name_balance", name=person.name, amount=Rupees(abs(person.balance))))


# --- direction ------------------------------------------------------------------------------

_WHO_GAVE = (E.PAYMENT_RECEIVED, E.LOAN_TAKEN)
_WHO_GOT = (E.CASH_LENT, E.SUPPLIER_PAID, E.LOAN_REPAID)
_GOODS_OR_CASH = (E.CREDIT_SALE, E.CASH_LENT)
_WHO_WE_TOOK_FROM = (E.PAYMENT_RECEIVED, E.LOAN_TAKEN)
BILL_PAID_OR_NOT = (E.PURCHASE_CREDIT, E.PURCHASE_CASH)
_ANYTHING = (E.CREDIT_SALE, E.PAYMENT_RECEIVED, E.SUPPLIER_PAID, E.EXPENSE)


def _choices(line: EntryLine, person: Person | None) -> tuple[EntryType, ...]:
    """The readings to choose between when the same words can mean different things."""
    clause = Clause(line.source_words)
    goods, credit = clause.names_goods(), clause.has(CREDIT)
    balance = person.balance if person else 0
    both_ways = bool(person and person.goes_both_ways)
    kind = line.type

    if kind is None:
        if (clause.has(NE) and clause.has(TOOK)) or (clause.has(KO) and clause.has(GAVE) and goods):
            return _GOODS_OR_CASH
        if clause.has(NE):
            return _WHO_GAVE
        if clause.has(KO):
            return _WHO_GOT
        return _WHO_WE_TOOK_FROM if clause.has(SE) else _ANYTHING
    if kind is E.CASH_LENT and balance < 0 and not (goods or credit):
        kind = line.type = E.LOAN_REPAID  # we owe them, so cash to them pays that back
    if kind in _GOODS_OR_CASH:
        if goods or credit:
            return ()
        if clause.has(NE):  # "Ramesh ne 500 liya"
            return () if clause.has(CASH) else _GOODS_OR_CASH
        return _WHO_GOT if kind is E.CASH_LENT else _GOODS_OR_CASH
    if kind is E.PAYMENT_RECEIVED:
        return _WHO_GAVE if both_ways or balance <= 0 else ()
    if kind in (E.LOAN_REPAID, E.SUPPLIER_PAID):
        if both_ways or balance >= 0:
            return _WHO_GOT
        if person and "supplier" not in person.roles and "lender" in person.roles:
            line.type = E.LOAN_REPAID
        elif person and "supplier" in person.roles and "lender" not in person.roles:
            line.type = E.SUPPLIER_PAID
        return ()
    if kind is E.LOAN_TAKEN and not credit and (both_ways or balance > 0):
        return _WHO_WE_TOOK_FROM
    return ()


def direction_question(choices: tuple[EntryType, ...]) -> Question:
    asks: dict[tuple[EntryType, ...], str] = {_GOODS_OR_CASH: "ask_goods_or_cash", BILL_PAID_OR_NOT: "ask_bill_paid"}
    ask = asks.get(choices, "ask_what_happened")
    return Question("type", phrase(ask), tuple(Option(kind.value, phrase(f"choose_{kind.value}")) for kind in choices))


def _direction(line: EntryLine, person: Person | None) -> Question | None:
    if line.type_checked:
        return None
    if line.could_be:
        return direction_question(tuple(line.could_be))
    choices = _choices(line, person)
    return direction_question(choices) if choices else None


def same_movement(one: EntryType, other: EntryType) -> bool:
    """Do two readings agree on where money and debt went? Lender or supplier is settled later."""
    if one in SHAPES and other in SHAPES:
        return SHAPES[one] == SHAPES[other]
    return one is other


def doubt(line: EntryLine, other: EntryType | None) -> None:
    """A second opinion disagrees, so forget the type and let the shopkeeper decide."""
    if line.type and other and not same_movement(line.type, other):
        line.type, line.type_checked = None, False


# --- dates ----------------------------------------------------------------------------------


def _day_options(days: Sequence[date]) -> tuple[Option, ...]:
    return tuple(Option(day.isoformat(), phrase("just_date", day=day)) for day in days)


def _happened(line: EntryLine, facts: Facts) -> Question | None:
    if not line.happened_text or line.day:
        return None
    reading = parse_date(line.happened_text, facts.today, When.PAST)
    if reading.day and reading.day <= facts.today:
        line.day = reading.day
        return None
    days = reading.choices or (facts.today, facts.today - timedelta(days=1))
    return Question("day", phrase("ask_when_happened"), _day_options(days))


def _due(line: EntryLine | DueLine, facts: Facts) -> Question | None:
    if line.due_checked:
        return None
    if line.repeat and not line.due_text:
        following = pay_day(facts.today, line.repeat.every, 1)
        return Question("due", phrase("ask_first_part"), _day_options([following]))
    if line.ask_due and line.due_maybe and line.due_maybe >= facts.today:
        options = (*_day_options([line.due_maybe]), Option(LATER, phrase("no_day")))
        return Question("due", phrase("ask_pay_by_maybe"), options)
    if line.ask_due:  # a bill with no last date on it
        return Question("due", phrase("ask_pay_by"), (Option(LATER, phrase("no_day")),))
    if not line.due_text and isinstance(line, EntryLine):
        return None
    reading = parse_date(line.due_text or "", facts.today, When.FUTURE)
    if reading.day:
        line.due_day, line.due_checked = reading.day, True
        return None
    if reading.choices:
        return Question("due", phrase("ask_which_day"), _day_options(reading.choices))
    if line.due_text:  # "Diwali ke baad": keep the words, never invent the day
        ask = phrase("ask_reminder_day", words=line.due_text)
        return Question("due", ask, (Option(LATER, phrase("no_day")),))
    return Question("due", phrase("ask_due_day"), _day_options([facts.today + timedelta(days=1)]))


def _parts(line: EntryLine | DueLine, facts: Facts, balance: int = 0) -> Question | None:
    """How many parts. Said, or worked out from the last day or from what the khata says is owed."""
    repeat = line.repeat
    if repeat is None or repeat.times or line.amount_paise is None or line.due_day is None:
        return None
    if repeat.until_text:
        said = repeat.until_text
        last = parse_date(said, facts.today, When.FUTURE).day or month_end(said, facts.today)
        if last and last >= line.due_day:
            repeat.times = how_many(line.due_day, repeat.every, last)
            return None
    owed = line.amount_paise if repeat.each_paise else balance
    each = repeat.each_paise or line.amount_paise
    if owed > each and -(-owed // each) <= MOST:
        repeat.times = -(-owed // each)
        return None
    return Question("times", phrase("ask_times"), (Option(LATER, phrase("only_next_part")),))


def parts_total(line: EntryLine | DueLine, balance: int = 0) -> int:
    """Everything the parts come to. The khata's own figure wins when the last part is only smaller."""
    assert line.amount_paise is not None
    if line.repeat is None or line.repeat.each_paise:
        return line.amount_paise
    full = line.amount_paise * (line.repeat.times or 1)
    return balance if full - line.amount_paise < balance <= full else full


def happened_at(line: EntryLine, facts: Facts) -> datetime:
    """An entry changes the cash only if it happened after the last count."""
    if line.at:
        return line.at
    if line.day and line.day != facts.today:
        return midday(line.day)
    if line.in_last_count and facts.counted_at:
        return facts.counted_at
    return facts.spoken_at


def _in_count(line: EntryLine, facts: Facts) -> Question | None:
    if (
        line.in_last_count is not None
        or facts.counted_at is None
        or line.type is None
        or not moves_money(line.type, line.refunded)
        or (line.pot is Pot.BANK and line.type is not E.TRANSFER)
        or (line.day and line.day != facts.today)
    ):
        return None
    if line.type is E.DAILY_SALES:
        # A day's total was collected all day, so part of it is likely in a count made today.
        unsure = facts.counted_day == facts.today
    else:
        just_now = facts.spoken_at - facts.counted_at < JUST_COUNTED
        unsure = just_now and not {"abhi", "bad"} & set(keys(line.source_words))
    if not unsure:
        return None
    return _yes_no("in_count", phrase("ask_in_count", amount=Rupees(facts.counted_cash)), "in_count_yes", "in_count_no")


# --- all together ---------------------------------------------------------------------------


_HELPERS = frozenset(keys("wala wale vala"))


def _wages_or_bill(line: EntryLine, facts: Facts) -> bool:
    """ "Doodh wale ko 600 diye mahine ke": a monthly bill. "Mazdoor ko 250 diye": wages.

    Not when they are already in the khata."""
    if line.party is None or line.party.id or line.party.is_new or line.type_checked:
        return False
    if line.type not in (None, E.SUPPLIER_PAID, E.CASH_LENT, E.LOAN_REPAID):
        return False
    clause = Clause(line.source_words)
    who = set(keys(line.party.text))
    helper = (clause.has(MONTHLY) and _HELPERS & who) or (WORKER & who and not clause.priced_goods())
    if not (helper and clause.has(KO) and clause.has(GAVE)):
        return False
    match = find(line.party.text, [Known(p.id, p.name) for p in facts.people])
    return not match.same and not match.close


def _settle_entry(line: EntryLine, facts: Facts) -> Question | None:
    if line.type is E.WRITE_OFF:
        if question := _party(line, facts):
            return question
        person = facts.person(line.party.id) if line.party else None
        balance = max(0, person.balance) if person else 0
        said = parse_amount(line.amount_text or "")
        if said and said * 100 < balance:  # only a part of it: "100 chhod diye"
            line.type = E.DISCOUNT_GIVEN
            return _settle_entry(line, facts)
        line.amount_paise = balance or None
        if not balance:
            return Question("nothing_owed", phrase("nothing_owed", name=person.name if person else ""))
        if not line.write_off_checked:
            return _yes_no("write_off", phrase("ask_write_off", name=person.name if person else "",
                                               amount=Rupees(balance)))
        return None

    if question := _amount(line):
        return question
    if _wages_or_bill(line, facts):
        line.type, line.party, line.type_checked = E.EXPENSE, None, True
    needs_party = line.type in NEEDS_PARTY or (line.type is None and line.party is not None)
    if needs_party and (question := _party(line, facts)):
        return question
    if not needs_party and line.type is not None:
        line.party = None
    person = facts.person(line.party.id) if line.party else None
    if question := _direction(line, person):
        return question
    if line.type in NEEDS_PARTY and (question := _party(line, facts)):
        return question
    if line.type is E.OPENING_BALANCE and line.positive is None:
        options = (Option("they_owe", phrase("side_they_owe")), Option("shop_owes", phrase("side_shop_owes")))
        return Question("side", phrase("ask_side"), options)
    if line.type is E.TRANSFER and line.positive is None:
        options = (Option("to_bank", phrase("side_to_bank")), Option("to_cash", phrase("side_to_cash")))
        return Question("side", phrase("ask_transfer"), options)
    return _happened(line, facts) or _due(line, facts) or _parts(line, facts) or _in_count(line, facts)


def _settle_due(line: DueLine, facts: Facts) -> Question | None:
    if question := _party(line, facts):
        return question
    if line.ask_side:
        options = (Option("shop_owes", phrase("side_shop_owes")), Option("they_owe", phrase("side_they_owe")))
        return Question("side", phrase("ask_side"), options)
    person = facts.person(line.party.id) if line.party else None
    balance = person.balance if person else 0
    known = max(0, -balance if line.to_pay else balance)
    if question := _amount(line, known) or _due(line, facts) or _parts(line, facts, known):
        return question
    assert line.amount_paise is not None
    total = parts_total(line, known)
    if line.add_to_khata is None and known < total:
        ask = phrase(
            "ask_add_to_khata",
            name=line.party.text if line.party else "",
            known=Rupees(known),
            missing=Rupees(total - known),
        )
        return _yes_no("add_to_khata", ask, "add_to_khata_yes", "add_to_khata_no")
    return None


def settle(line: Line, facts: Facts) -> Question | None:
    """Fill in what the words make certain, then return the next question, or None when clear."""
    if isinstance(line, EntryLine):
        return _settle_entry(line, facts)
    if isinstance(line, DueLine):
        return _settle_due(line, facts)
    if isinstance(line, CountLine):
        return _amount(line)
    return None


# --- answers --------------------------------------------------------------------------------


def _pick(question: Question, words: str) -> str | None:
    """Match a spoken answer to one option. Two possible options is no answer."""
    values = {o.value for o in question.options}
    if words in values:
        return words
    if values == {YES, NO}:
        reply = read_reply(words)
        return None if reply is Reply.UNCLEAR else reply.value
    heard = set(keys(words))
    hits = [
        o.value for o in question.options
        if heard & {k for v in (*o.label.args.values(), *_SPOKEN.get(o.value, "").split()) for k in keys(str(v))}
    ]
    return hits[0] if len(hits) == 1 else None


# What people say when they pick an option aloud.
_SPOKEN = {
    E.CREDIT_SALE.value: "saman maal", E.CASH_LENT.value: "nakad cash naya",
    E.PAYMENT_RECEIVED.value: "chukaya wapas advance",
    E.LOAN_TAKEN.value: "humne maine liya loan", E.LOAN_REPAID.value: "chukaya wapas loan",
    E.SUPPLIER_PAID.value: "maal bill supplier",
    E.PURCHASE_CREDIT.value: "nahi udhaar baaki no", E.PURCHASE_CASH.value: "haan chukaya nakad cash yes",
    E.EXPENSE.value: "kharcha", NEW: "naya nayi", LATER: "baad pata", "they_owe": "lena", "shop_owes": "dena",
    "to_bank": "bank", "to_cash": "galla nikala",
}


def answer(line: Line, question: Question, words: str, facts: Facts) -> bool:
    """Apply an answer. False means it wasn't understood, so the question stands."""
    words = words.strip()
    picked = _pick(question, words)
    if picked != words and _UUID.fullmatch(words):
        return False  # an id that was never offered, such as another shop's person
    match question.id, line:
        case "amount", EntryLine() | DueLine() if picked and picked.startswith(_PAISE):
            line.amount_paise = int(picked.removeprefix(_PAISE))
        case "amount", EntryLine() | DueLine() | CountLine():
            rupees = parse_amount(words)
            if rupees is None and isinstance(line, CountLine) and words == "0":
                rupees = 0
            if rupees is None:
                return False
            line.amount_paise = rupees * 100
        case "party", EntryLine() | DueLine():
            if picked == NEW and line.party:
                line.party.is_new, line.party.printed = True, False
            elif picked:
                line.party = PartyRef(text=line.party.text if line.party else words, id=UUID(picked))
            elif normal(words) and read_reply(words) is Reply.UNCLEAR:
                line.party = PartyRef(text=words)
            else:
                return False
        case "type", EntryLine() if picked:
            line.type, line.type_checked = E(picked), True
            if line.type is E.PURCHASE_CASH:  # a paid bill has no last date
                line.due_day, line.ask_due = None, False
        case "side", DueLine() if picked:
            line.to_pay, line.ask_side = picked == "shop_owes", False
        case "side", EntryLine() if picked:
            line.positive = picked in ("they_owe", "to_bank")
        case "day", EntryLine():
            day = parse_date(picked or words, facts.today, When.PAST).day
            if day is None or day > facts.today:
                return False
            line.day = day
        case "due", EntryLine() | DueLine():
            if picked != LATER:
                day = parse_date(picked or words, facts.today, When.FUTURE).day
                if day is None and line.due_maybe and read_reply(words) is Reply.YES:
                    day = line.due_maybe
                if day is None or day < facts.today:
                    return False
                line.due_day = day
            line.due_checked = True
        case "times", EntryLine() | DueLine() if line.repeat:
            count = 0 if picked == LATER else parse_amount(words) or 0
            if picked != LATER and not 0 < count <= MOST:
                return False
            if count:
                line.repeat.times = count
            else:
                line.repeat = None  # only the next one is written
        case "in_count", EntryLine() if picked:
            line.in_last_count = picked == YES
        case "write_off", EntryLine() if picked == YES:
            line.write_off_checked = True
        case "add_to_khata", DueLine() if picked:
            line.add_to_khata = picked == YES
        case _:
            return False
    return True


_OPPOSITE = {
    E.PAYMENT_RECEIVED: E.CASH_LENT, E.CASH_LENT: E.PAYMENT_RECEIVED, E.CREDIT_SALE: E.PURCHASE_CREDIT,
    E.PURCHASE_CREDIT: E.CREDIT_SALE, E.LOAN_TAKEN: E.LOAN_REPAID, E.LOAN_REPAID: E.LOAN_TAKEN,
}


def fix(line: Line, words: str) -> bool:
    """ "150 nahi 180", "Ramesh nahi Rakesh", "ulta hai". False when it isn't clear what to change."""
    if isinstance(line, StockLine):
        return False
    clause = Clause(words)
    if clause.has(frozenset(keys("ulta ulti"))):
        if isinstance(line, DueLine):
            line.to_pay, line.add_to_khata = not line.to_pay, None
            return True
        if isinstance(line, EntryLine) and line.type in _OPPOSITE:
            line.type, line.type_checked = _OPPOSITE[line.type], True
            return True
        return False
    said_no = [i for i, k in enumerate(clause.keys) if k in keys("nahi nahin na")]
    new = " ".join(clause.words[said_no[-1] + 1:] if said_no else clause.words)
    if not new:
        return False
    rupees = parse_amount(new)
    if rupees is not None:
        line.amount_paise = rupees * 100
        if isinstance(line, DueLine):
            line.add_to_khata = None
        return True
    if said_no and not isinstance(line, CountLine) and len(new.split()) <= 3 and normal(new):
        line.party = PartyRef(text=new)
        if isinstance(line, DueLine):
            line.add_to_khata = None
        return True
    return False
