"""What Galla needs from an AI provider. sarvam.py is the real one, mock.py runs without keys."""
from dataclasses import dataclass
from typing import Protocol

from ..core.month import MonthTotals
from ..understand.bill import Bill
from ..understand.heard import Heard
from ..understand.message import Message


class ProviderDown(Exception):
    """Slow, down, out of credits, or over our own daily limit. The caller must have a way to carry on."""


class LiveLine(Protocol):
    def open(self) -> str:
        """The address of a new live call. Counts its first minute."""
        ...

    def more_minutes(self, minutes: int) -> None:
        """The call went on. Counts the minutes after the first."""
        ...


@dataclass(frozen=True)
class MonthRun:
    """One run of the monthly summary at Sarvam."""

    session: str
    turn: str


@dataclass(frozen=True)
class MonthMade:
    """What the agent says its totals are, and its page. Neither is trusted until our own totals agree."""

    totals: MonthTotals
    pdf: bytes


class MonthMaker(Protocol):
    def start(self, khata: bytes, shop: str, month: str) -> MonthRun:
        """Sends the khata file. Takes a few seconds. The page itself takes a minute or more."""
        ...

    def look(self, run: MonthRun) -> MonthMade | None:
        """None: still working."""
        ...

    def forget(self, run: MonthRun) -> None: ...


class Provider(Protocol):
    def transcribe(self, audio: bytes, mime: str, names: list[str], language: str | None) -> str:
        """`language` is a hint such as ta-IN. Without it a short "yes" can be heard as another language."""
        ...

    def split_day(self, audio: bytes, mime: str, names: list[str], language: str | None) -> tuple[list[str], str]:
        """A recording of up to 5 minutes: one sentence for each thing that happened, and the raw transcript."""
        ...

    def understand(self, words: str) -> Heard: ...

    def movements(self, sentences: list[str]) -> list[tuple[str, float] | None]:
        """For each sentence: which way money or goods moved, and how sure. None: no opinion."""
        ...

    def entry_types(self, sentences: list[str]) -> list[tuple[str, float] | None]:
        """For each sentence: which of a few entry types fits, and how sure. None: no opinion."""
        ...

    def read_bill(self, file: bytes, mime: str, pages: int, once: str) -> Bill:
        """`once` is the same for a file that is sent again, so it is read and paid for once."""
        ...

    def read_message(self, text: str) -> Message:
        """A pasted SMS, email or statement, already cleaned of links and long numbers."""
        ...

    def translate(self, text: str, source: str, target: str, *, roman: bool) -> str:
        """Only for reading a message. `roman`: Hindi in English letters. Never used for who owes whom."""
        ...

    def speak(self, speech: str, language: str) -> bytes | None:
        """WAV audio, or None when the browser should use its own voice."""
        ...
