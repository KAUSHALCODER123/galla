"""Did money come in or go out? The model, our ne/ko/se rules and Sarvam Prism must agree.

When the type is still unsure, Prism and our rules can settle it together. Otherwise the shopkeeper is asked."""
from ..core.entries import SHAPES, EntryType, Shape
from ..core.names import normal
from ..core.script import keys
from . import rules
from .heard import HeardEntry
from .lines import EntryLine
from .settle import doubt

MIN_CONFIDENCE = 0.80  # to be tuned on the voice test set
VERY_SURE = 0.95

# Prism sees these as options. Each describes one Shape.
MOVEMENTS: dict[str, tuple[Shape, str]] = {
    "money_came_in_from_person": (Shape(+1, -1), "A person gave, paid or returned money to the shopkeeper"),
    "money_went_out_to_person": (Shape(-1, +1), "The shopkeeper gave, paid or lent money to a person"),
    "goods_went_out": (Shape(0, +1), "The shopkeeper gave goods to a person on credit, or sent goods back"),
    "goods_came_in": (Shape(0, -1), "The shopkeeper got goods on credit, or a customer brought goods back"),
    "other": (Shape(0, 0), "Shop sales, an expense, money taken for home, or none of these"),
}

# The only entry types Prism may choose between when the type is unsure.
TYPES: dict[str, str] = {
    EntryType.CREDIT_SALE.value: "A customer took goods from the shop on credit (udhaar) and will pay later",
    EntryType.PAYMENT_RECEIVED.value: "A customer paid money to the shop for what they owe",
    EntryType.SUPPLIER_PAID.value: "The shop paid money to a supplier for goods",
    EntryType.LOAN_REPAID.value: "The shop paid back money it had borrowed from a person",
    EntryType.CUSTOMER_RETURN.value: "A customer brought goods back to the shop",
    EntryType.SUPPLIER_RETURN.value: "The shop sent goods back to a supplier",
    EntryType.EXPENSE.value: "The shop spent money on a running cost, such as rent, electricity, wages or repairs",
}


def wants_opinion(line: EntryLine) -> bool:
    return not line.type_checked and line.type in SHAPES and bool(SHAPES[line.type].balance) and line.type not in (
        EntryType.WRITE_OFF, EntryType.DISCOUNT_GIVEN, EntryType.DISCOUNT_RECEIVED,
    ) and not line.refunded

_NO_MONEY_MOVED = (EntryType.OPENING_BALANCE, EntryType.DISCOUNT_GIVEN, EntryType.DISCOUNT_RECEIVED, EntryType.WRITE_OFF)
_PAID_WITH = rules.CASH | frozenset(keys("upi online gpay phonepe paytm"))


def doubt_when_money_moved(line: EntryLine) -> None:
    """An old balance or a discount moves no money. "Nakad" or "online" in the words means some did, so forget the type."""
    if line.type in _NO_MONEY_MOVED and rules.Clause(line.source_words).has(_PAID_WITH):
        line.type = None


def _by_rules(line: EntryLine) -> list[HeardEntry]:
    entries = rules.understand(line.source_words).entries
    name = normal(line.party.text) if line.party else ""
    return [e for e in entries if normal(e.party_text or "") == name] or entries


def check_with_rules(line: EntryLine) -> bool:
    """True when our own rules read the same movement."""
    same_person = _by_rules(line)
    if any(e.type == line.type for e in same_person):
        return True
    if len(same_person) == 1 and isinstance(same_person[0].type, EntryType):
        doubt(line, same_person[0].type)
        return line.type is not None
    return False


def check_with_prism(line: EntryLine, movement: str, probability: float, *, agreed: bool) -> None:
    """An unsure Prism raises a question only when the model and our rules don't already agree."""
    if line.type is None or (agreed and probability < MIN_CONFIDENCE):
        return
    if agreed and rules.goods_were_left(line.source_words):
        return  # Prism takes "maal utra" and "saman chhod gaya" for goods that left the shop, 3 times out of 3
    if probability < MIN_CONFIDENCE or MOVEMENTS[movement][0] != SHAPES[line.type]:
        line.type, line.type_checked = None, False


def settle_type(line: EntryLine, choice: str, probability: float) -> None:
    """Fill in an unsure type only when Prism is very sure and our rules read the same type from the same words.

    `type_checked` stays False, so a type that does not fit the person's khata still leads to a question."""
    ours = _by_rules(line)
    if line.type is None and probability >= VERY_SURE and len(ours) == 1 and ours[0].type == choice:
        line.type = EntryType(choice)
