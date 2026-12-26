"""Did money come in or go out? The model, our ne/ko/se rules and Sarvam Prism must agree."""
from ..core.entries import SHAPES, EntryType, Shape
from ..core.names import normal
from . import rules
from .lines import EntryLine
from .settle import doubt

MIN_CONFIDENCE = 0.80  # to be tuned on the voice test set

# Prism sees these as options. Each describes one Shape.
MOVEMENTS: dict[str, tuple[Shape, str]] = {
    "money_came_in_from_person": (Shape(+1, -1), "A person gave, paid or returned money to the shopkeeper"),
    "money_went_out_to_person": (Shape(-1, +1), "The shopkeeper gave, paid or lent money to a person"),
    "goods_went_out": (Shape(0, +1), "The shopkeeper gave goods to a person on credit, or sent goods back"),
    "goods_came_in": (Shape(0, -1), "The shopkeeper got goods on credit, or a customer brought goods back"),
    "other": (Shape(0, 0), "Shop sales, an expense, money taken for home, or none of these"),
}


def wants_opinion(line: EntryLine) -> bool:
    return not line.type_checked and line.type in SHAPES and bool(SHAPES[line.type].balance) and line.type not in (
        EntryType.WRITE_OFF, EntryType.DISCOUNT_GIVEN, EntryType.DISCOUNT_RECEIVED,
    ) and not line.refunded


def check_with_rules(line: EntryLine) -> bool:
    """True when our own rules read the same movement."""
    entries = rules.understand(line.source_words).entries
    name = normal(line.party.text) if line.party else ""
    same_person = [e for e in entries if normal(e.party_text or "") == name] or entries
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
