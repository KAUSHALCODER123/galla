"""Stands in for Sarvam so the whole app runs without keys. It proves our code, not Sarvam's."""
import csv
import re
from calendar import month_name
from decimal import Decimal
from itertools import cycle
from uuid import uuid4

from ..core.month import MonthRow, MonthTotals, month_totals
from ..understand import rules
from ..understand.bill import Bill, BillItem, BillKind
from ..understand.heard import Heard
from ..understand.message import Message, Paper, PaperKind
from .base import MonthMade, MonthRun, ProviderDown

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


class MockMonthAgent:
    """Adds up the file itself and is busy for one look. Its page is plain text, only for tests and `npm run dev`."""

    def __init__(self) -> None:
        self._runs: dict[str, tuple[MonthMade, int]] = {}

    def start(self, khata: bytes, shop: str, month: str) -> MonthRun:
        def paise(rupees: str) -> int:
            return int(Decimal(rupees) * 100)

        totals = month_totals((
            MonthRow(r["day"][:7], r["type"], r["name"], paise(r["amount_rupees"]),
                     paise(r["cash_change"]) + paise(r["bank_change"]), paise(r["balance_change"]))
            for r in csv.DictReader(khata.decode("utf-8-sig").splitlines())
        ), month)
        run = MonthRun(f"mock-{uuid4()}", "1")
        self._runs[run.session] = (MonthMade(totals, sample_page(totals, month)), 1)
        return run

    def look(self, run: MonthRun) -> MonthMade | None:
        if run.session not in self._runs:
            raise ProviderDown("restarted")
        made, waits = self._runs[run.session]
        self._runs[run.session] = (made, waits - 1)
        return None if waits > 0 else made

    def forget(self, run: MonthRun) -> None:
        self._runs.pop(run.session, None)


def sample_page(totals: MonthTotals, month: str) -> bytes:
    """A small PDF with the amounts in the real page's order. Letter 0x80 stands for the rupee sign."""
    def money(paise: int) -> str:
        return f"{'-' * (paise < 0)}\x80{abs(paise) // 100:,}.{abs(paise) % 100:02}"

    amounts = [
        ("Money in", totals.money_in), ("Money out", totals.money_out), ("Left", totals.left),
        ("Udhaar given", totals.udhaar_given), *(("Owes the shop", paise) for _, paise in totals.who_owes_shop),
        ("Total", totals.owed_to_shop), *(("The shop owes", paise) for _, paise in totals.whom_shop_owes),
        ("Total", totals.shop_owes),
    ]
    lines = [f"Mock page, {month_name[int(month[5:])]} {month[:4]}", *(f"{name} {money(paise)}" for name, paise in amounts)]
    drawn = "BT /F 12 Tf 50 780 Td 16 TL " + " ".join(f"({line}) Tj T*" for line in lines) + " ET"
    letters = "1 begincodespacerange\n<00> <FF>\nendcodespacerange\n" \
              "2 beginbfrange\n<20> <7E> <0020>\n<80> <80> <20B9>\nendbfrange"
    parts = [
        "<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
        "<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F 5 0 R>>>>>>",
        f"<</Length {len(drawn)}>>stream\n{drawn}\nendstream",
        "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/ToUnicode 6 0 R>>",
        f"<</Length {len(letters)}>>stream\n{letters}\nendstream",
    ]
    out, places = "%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        places.append(len(out))
        out += f"{number} 0 obj{part}endobj\n"
    table = "".join(f"{place:010} 00000 n \n" for place in places)
    end = f"xref\n0 7\n0000000000 65535 f \n{table}trailer<</Size 7/Root 1 0 R>>\nstartxref\n{len(out)}\n%%EOF"
    return (out + end).encode("latin-1")
