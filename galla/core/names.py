"""Find the person a shopkeeper means. Similar is never treated as the same."""
from collections.abc import Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher
from uuid import UUID

from .script import key, keys

HONORIFICS = {key(w) for w in "bhai ji seth sir madam uncle aunty wala vala wale bhabhi didi bhaiya".split()}


@dataclass(frozen=True)
class Known:
    id: UUID
    name: str


@dataclass(frozen=True)
class Match:
    same: tuple[UUID, ...] = ()
    close: tuple[UUID, ...] = ()


def normal(name: str) -> str:
    words = [w for w in keys(name) if w.isalnum()]
    return " ".join([w for w in words if w not in HONORIFICS] or words)


def find(name: str, people: Iterable[Known]) -> Match:
    wanted = normal(name)
    if not wanted:
        return Match()
    same: list[UUID] = []
    close: list[tuple[float, UUID]] = []
    for person in people:
        spelling = normal(person.name)
        # "Gupta" is enough for "Gupta Traders", but two Guptas are then two matches.
        if wanted in (spelling, spelling.split(" ")[0]):
            same.append(person.id)
            continue
        score = SequenceMatcher(None, wanted, spelling).ratio()
        if score >= 0.72:
            close.append((score, person.id))
    close.sort(key=lambda pair: -pair[0])
    return Match(tuple(same), tuple(person for _, person in close[:3]))
