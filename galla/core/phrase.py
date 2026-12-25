"""Something to say, before it is put into a language. say.py turns it into words."""
from dataclasses import dataclass, field
from datetime import date


class Rupees(int):
    """An amount in paise. Shown as ₹2,500 and spoken as ढाई हज़ार रुपये."""


type Value = str | int | Rupees | date | "Phrase"


@dataclass(frozen=True)
class Phrase:
    key: str
    args: dict[str, Value] = field(default_factory=dict)


def phrase(key: str, **args: Value) -> Phrase:
    return Phrase(key, args)
