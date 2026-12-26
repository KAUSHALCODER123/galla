"""Is the shopkeeper fixing something already written? "150 nahi 180", "last wala hata do".

Plain code, because a wrong guess here would offer to change the khata. A sentence with any word left
over is not a fix: "Sunita nahi aayi" and "Ramesh ko 700 nahi 800 diye" are ordinary sentences.
"""
from collections.abc import Sequence
from dataclasses import dataclass

from ..core.amounts import is_amount_word, parse_amount
from ..core.names import Known, find
from ..core.script import key
from .rules import CAME, GAVE, GOODS, NOT, TOOK, WILL, Clause


def _w(words: str) -> frozenset[str]:
    return frozenset(key(w) for w in words.split())


_REMOVE = _w("hata hatao hatado hatana hataiye mita mitao mitado delete remove kaat")
_LAST = _w("last pichla pichli pichle aakhri akhri aakhiri shevatcha")
_ENTRY = _w("entry entri wala wali wale vala vali likha likhi likhe galat wrong")
_ULTA = _w("ulta ulti")
_FILLER = _w("hai hain tha thi the do dijiye dena de kar karo karna karein likh likho ka ki ke ko ne se rupaye rupaya"
             " rupees rs yeh woh wo ye ji bhai nahi nahin abhi jo usko isko please the it entry"
             " sahi kijiye kariye is") | _LAST | _ENTRY
_MAKE = _w("kar likh")
_DONE = _w("diya di gaya gayi chuka")  # "hata diya" tells what happened, it does not ask
_VERBS = GAVE | TOOK | CAME | WILL | GOODS | _w("aaya aayi aaye gaya gayi gaye bola boli mila paisa paise baaki udhaar cash")


@dataclass(frozen=True)
class Correction:
    remove: bool = False
    flip: bool = False  # the direction was wrong
    new_amount: int | None = None  # rupees
    new_name: str | None = None
    amount: int | None = None  # rupees in the entry to look for
    party: Known | None = None  # the person in the entry to look for


def _named(words: Sequence[str], known: Sequence[Known]) -> tuple[Known | None, list[str]]:
    """The one known person in these words, and the words that are left."""
    for size in (3, 2, 1):
        for start in range(len(words) - size + 1):
            part = words[start:start + size]
            if any(key(w) in _FILLER or is_amount_word(w) for w in (part[0], part[-1])):
                continue
            same = find(" ".join(part), known).same
            if len(same) == 1:
                return next(p for p in known if p.id == same[0]), [*words[:start], *words[start + size:]]
    return None, list(words)


def read_correction(words: str, known: Sequence[Known], *, told: bool = False) -> Correction | None:
    """`told`: the model also thinks this is a fix, so a new name after "nahi" may be believed."""
    clause = Clause(words)
    if clause.keys[-1:] == [key("do")] and clause.keys[-2:-1] and clause.keys[-2] in _REMOVE | _MAKE:
        clause = Clause(" ".join(clause.words[:-1]))  # "hata do": this "do" is not a two
    if clause.has(_REMOVE):
        party, left = _named([w for w in clause.words if key(w) not in _REMOVE], known)
        amount, left = _amount(left)
        points = clause.has(_LAST | _ENTRY)
        if not points or clause.keys[-1] in _DONE or any(key(w) not in _FILLER for w in left):
            return None
        return Correction(remove=True, amount=amount, party=party)

    if clause.has(_ULTA):
        party, left = _named([w for w in clause.words if key(w) not in _ULTA], known)
        amount, left = _amount(left)
        return None if any(key(w) not in _FILLER for w in left) else Correction(flip=True, amount=amount, party=party)

    nos = [i for i, k in enumerate(clause.keys) if k in NOT]
    if not nos:  # "last wala 180 karo"
        amount, left = _amount(clause.words)
        if amount and clause.has(_LAST) and clause.has(_ENTRY) and all(key(w) in _FILLER for w in left):
            return Correction(new_amount=amount)
        return None
    party, old = _named(clause.words[:nos[0]], known)
    new = clause.words[nos[-1] + 1:]
    old_amount, old = _amount(old)
    new_amount, new_left = _amount(new)
    if any(key(w) not in _FILLER for w in old):
        return None
    if old_amount and new_amount and all(key(w) in _FILLER for w in new_left):
        return Correction(new_amount=new_amount, amount=old_amount, party=party)
    name = [w for w in new if key(w) not in _FILLER - _ENTRY]
    if party is None or new_amount or not 1 <= len(name) <= 3 or any(key(w) in _VERBS for w in name):
        return None
    same = find(" ".join(name), known).same
    if not told and not same:
        return None
    said = next((p.name for p in known if [p.id] == list(same)), None) or _as_said(name, words)
    return Correction(new_name=said, amount=old_amount, party=party)


def _as_said(name: Sequence[str], words: str) -> str:
    """The name in the script it was spoken in, not as we spell it to compare."""
    raw = {tuple(Clause(w).words): w.strip(".,!?।") for w in words.split()}
    return " ".join(raw.get((w,), w) for w in name)


def is_remove(words: str) -> bool:
    """ "Hata do" in reply to "Hata doon?"."""
    said = Clause(words).keys
    return bool(said) and said[0] in _REMOVE and all(k == key("do") or k in _REMOVE | _FILLER - NOT for k in said)


def _amount(words: Sequence[str]) -> tuple[int | None, list[str]]:
    """One amount, said once. The words around it are given back."""
    at = [i for i, w in enumerate(words) if is_amount_word(w)]
    if not at or at[-1] - at[0] + 1 != len(at):
        return None, list(words)
    amount = parse_amount(" ".join(words[at[0]:at[-1] + 1]))
    return (amount, [*words[:at[0]], *words[at[-1] + 1:]]) if amount else (None, list(words))
