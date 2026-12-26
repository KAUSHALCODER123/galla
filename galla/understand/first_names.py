"""The first names in a new khata: "Ramesh 2500, Sunita se do hazaar lena hai, Imran 640".

A list of people and amounts, so plain code reads it. A name with no clear amount still gets a line,
and its card asks. Nothing here says who is right about a debt: every line waits for a yes.
"""
from ..core.amounts import is_amount_word, parse_amount
from ..core.entries import EntryType
from ..core.native import without_ending
from ..core.reply import Reply, read_reply
from ..core.script import key
from .lines import EntryLine, PartyRef
from .rules import NOT_A_NAME, Clause, as_said

MOST = 30
_LENA = {key(w) for w in "lena lene leni owes owe me".split()}


def read_names(words: str) -> list[EntryLine]:
    clause = Clause(words)
    found: list[tuple[list[str], list[str]]] = []
    name: list[str] = []
    amount: list[str] = []

    def close() -> None:
        nonlocal name, amount
        if name:
            found.append((name, amount))
        name, amount = [], []

    for word, k in zip(clause.words, clause.keys, strict=True):
        if is_amount_word(word) and name:
            amount.append(word)
        elif k in NOT_A_NAME | _LENA or is_amount_word(word) or read_reply(word) is not Reply.UNCLEAR:
            continue
        else:
            if amount:
                close()
            name.append(word)
    close()
    return [_line(who, much, words) for who, much in found[:MOST]]


def _line(name: list[str], amount: list[str], words: str) -> EntryLine:
    rupees = parse_amount(" ".join(amount)) if amount else None
    return EntryLine(
        type=EntryType.OPENING_BALANCE, type_checked=True, positive=True,
        party=PartyRef(text=without_ending(as_said(name, words)), printed=True),
        amount_paise=rupees * 100 if rupees else None, source_words=" ".join([*name, *amount]),
    )
