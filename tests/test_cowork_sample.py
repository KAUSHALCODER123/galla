"""The khata file the Cowork agent "Galla hisaab" was run on. Our own code must reach the totals in its summary."""
import csv
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

from galla.core.entries import EntryType, effect

SAMPLE = Path(__file__).parents[1] / "cowork/sample/galla-khata.csv"
IN, OUT, LEFT, UDHAAR, OWED_TO_SHOP, SHOP_OWES = 16_000, 1_050, 14_950, 4_840, 5_140, 18_000


def rows() -> list[dict[str, str]]:
    with SAMPLE.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def paise(rupees: str) -> int:
    return round(float(rupees) * 100)


def test_our_own_rules_reach_the_same_totals() -> None:
    """Only the day, type, name and amount come from the file. What each entry moves is worked out again by Galla's rules."""
    money: list[int] = []
    balances: Counter[str] = Counter()
    udhaar = 0
    for row in rows():
        moved = effect(EntryType(row["type"]), paise(row["amount_rupees"]))
        in_file = [paise(row[k]) for k in ("cash_change", "bank_change", "balance_change")]
        assert [moved.cash, moved.bank, moved.balance] == in_file
        balances[row["name"]] += moved.balance
        if row["day"].startswith("2026-12"):
            money.append(moved.cash + moved.bank)
            udhaar += moved.balance * (row["type"] == EntryType.CREDIT_SALE)
    came, went = sum(m for m in money if m > 0), -sum(m for m in money if m < 0)
    assert [came, went, came - went, udhaar] == [n * 100 for n in (IN, OUT, LEFT, UDHAAR)]
    assert sum(b for b in balances.values() if b > 0) == OWED_TO_SHOP * 100
    assert -sum(b for b in balances.values() if b < 0) == SHOP_OWES * 100
    assert balances["Kavita"] == 0  # she paid it all, so she is in neither list


def test_the_app_gives_the_same_file_and_the_same_balances(demo: TestClient) -> None:
    """The sample is the demo shop's own download, and the app itself says who owes what."""
    assert list(csv.DictReader(demo.get("/api/export").content.decode("utf-8-sig").splitlines())) == rows()
    balances = [person["balance"] for person in demo.get("/api/people").json()]
    assert sum(b for b in balances if b > 0) == OWED_TO_SHOP * 100
    assert -sum(b for b in balances if b < 0) == SHOP_OWES * 100
