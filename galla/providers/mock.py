"""Stands in for Sarvam so the whole app runs without keys. It proves our code, not Sarvam's."""
from itertools import cycle

from ..understand import rules
from ..understand.heard import Heard

SAMPLES = (
    "Ramesh ko dhai hazaar ka saman udhaar diya, kal dega",
    "Cheeni khatam ho rahi hai",
    "Sunita ne paanch sau wapas diya",
)


class MockSarvam:
    def __init__(self) -> None:
        self._samples = cycle(SAMPLES)

    def transcribe(self, audio: bytes, mime: str, names: list[str]) -> str:
        return next(self._samples)

    def understand(self, words: str) -> Heard:
        return rules.understand(words)

    def movements(self, sentences: list[str]) -> list[tuple[str, float] | None]:
        return [None for _ in sentences]

    def speak(self, speech: str, english: bool) -> bytes | None:
        return None
