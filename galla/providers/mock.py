"""Stands in for Sarvam so the whole app runs without keys. It proves our code, not Sarvam's."""
import re
from decimal import Decimal
from itertools import cycle

from ..understand import rules
from ..understand.bill import Bill, BillItem, BillKind
from ..understand.heard import Heard
from ..understand.message import Message, Paper, PaperKind

SAMPLES = (
    "Ramesh ko dhai hazaar ka saman udhaar diya, kal dega",
    "Cheeni khatam ho rahi hai",
    "Sunita ne paanch sau wapas diya",
)


# What Document AI read from web/public/samples/bill.jpg on 26 December 2026.
SAMPLE_BILL = Bill(
    kind=BillKind.SUPPLIER, from_name="Gupta Traders", to_name="Sharma General Store", bill_number="GT/1187",
    bill_date="24/12/2026", due_date="02/01/2027", total_text="6,840.00", total=Decimal(6840), payment="credit",
    items=[
        BillItem(name="Aata 10 kg", quantity="10 bori", amount=Decimal(3900)),
        BillItem(name="Cheeni / चीनी", quantity="50 kg", amount=Decimal(2100)),
        BillItem(name="Tel 1 L", quantity="6", amount=Decimal(840)),
    ],
)


class MockSarvam:
    def __init__(self) -> None:
        self._samples = cycle(SAMPLES)

    def transcribe(self, audio: bytes, mime: str, names: list[str], language: str | None) -> str:
        return next(self._samples)

    def split_day(self, audio: bytes, mime: str, names: list[str], language: str | None) -> tuple[list[str], str]:
        return list(SAMPLES), ". ".join(SAMPLES)

    def understand(self, words: str) -> Heard:
        return rules.understand(words)

    def movements(self, sentences: list[str]) -> list[tuple[str, float] | None]:
        return [None for _ in sentences]

    def entry_types(self, sentences: list[str]) -> list[tuple[str, float] | None]:
        return [None for _ in sentences]

    def read_bill(self, file: bytes, mime: str, pages: int, once: str) -> Bill:
        return SAMPLE_BILL

    def read_message(self, text: str) -> Message:
        """Good enough for the example inbox: one item for each line with an amount in it."""
        found = []
        for line in text.splitlines():
            amount = re.search(r"Rs\.? ?([\d,]+(?:\.\d\d)?)", line)
            who = re.search(r"/(?:CR|DR)/([A-Z ]+)/|from ([A-Z]+)\b|your (\w+ \w+) loan|to (\w+ \w+) now", line)
            due = re.search(r"due on ([\d/]+)", line)
            if not amount or not who:
                continue
            kind = PaperKind.LOAN if due else PaperKind.PAID if "/DR/" in line else PaperKind.RECEIVED
            kind = PaperKind.UTILITY if "electricity" in line else kind
            day = re.search(r"\d\d/\d\d/\d{4}", line)
            found.append(Paper(
                kind=kind, name=next(g for g in who.groups() if g), amount_text=amount[1],
                due_text=due[1] if due else None, date_text=day[0] if day else None,
            ))
        return Message(papers=found)

    def translate(self, text: str, source: str, target: str, *, roman: bool) -> str:
        """The mock knows no languages: it only shows where the translation goes."""
        return f"[{target}] {text}"

    def speak(self, speech: str, language: str) -> bytes | None:
        return None
