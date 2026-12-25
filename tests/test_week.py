"""Paisa kahan gaya, and the one tip a day."""
from collections.abc import Callable
from datetime import date, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from galla.core import tips
from galla.core.entries import EntryType as E
from galla.core.entries import Pot, effect
from galla.core.plan import Due
from galla.core.week import Moved, Part, week

from .conftest import Clock
from .helpers import balance, person_id, say, write

TODAY = date(2026, 12, 25)


def moved(kind: E, rupees: int, **more: bool) -> Moved:
    change = effect(kind, rupees * 100, Pot.CASH, **more)
    return Moved(kind, change.cash + change.bank, rupees * 100)


def test_the_example_from_the_plan_adds_up() -> None:
    rows = [
        moved(E.DAILY_SALES, 42000), moved(E.PURCHASE_CASH, 20000), moved(E.SUPPLIER_PAID, 5000), moved(E.LOAN_REPAID, 6000),
        moved(E.EXPENSE, 4000), moved(E.OWNER_TOOK, 3000), moved(E.CREDIT_SALE, 3500), moved(E.TRANSFER, 9000),
    ]
    found = week(rows, TODAY, TODAY - timedelta(days=60), [TODAY - timedelta(days=n) for n in (1, 2, 3, 4)])
    assert found
    assert dict(found.parts) == {
        Part.SALES: 4200000, Part.GOODS: -2500000, Part.REPAID: -600000, Part.EXPENSE: -400000, Part.HOME: -300000,
    }
    assert (found.came, found.went, found.left, found.new_udhaar, found.missing_days) == (4200000, 3800000, 400000, 350000, 2)


@pytest.mark.parametrize("kind", list(E))
def test_no_kind_of_money_is_left_out(kind: E) -> None:
    row = moved(kind, 500)
    found = week([row], TODAY, None, [])
    assert (found.left if found else 0) == row.money


def test_nothing_known_is_not_zero() -> None:
    assert week([], TODAY, None, []) is None


def test_a_new_shop_has_no_missing_days_from_before_it_began() -> None:
    found = week([moved(E.EXPENSE, 100)], TODAY, TODAY - timedelta(days=1), [])
    assert found and found.missing_days == 1


def shop(**more: object) -> tips.Shop:
    return tips.Shop(**{"bought": [], "owed": {}, "dues": [], "udhaar": [], **more})  # type: ignore[arg-type]


def ago(days: int) -> date:
    return TODAY - timedelta(days=days)


def due(day: date) -> Due:
    return Due(id=uuid4(), party_id=uuid4(), to_pay=True, amount=100, day=day, in_khata=True)


TEL = [("Tel", ago(3)), ("Tel", ago(1))]


@pytest.mark.parametrize("kind, yes, no", [
    ("same_item", {"bought": [*TEL, ("Tel", ago(6))]}, {"bought": [*TEL, ("Tel", ago(7))]}),
    ("growing", {"udhaar": [(ago(2), 500), (ago(9), 500), (ago(3), -400)]},
     {"udhaar": [(ago(2), 500), (ago(9), 500), (ago(3), -600)]}),
    ("one_person", {"owed": {"A": 40, "B": 20, "C": 20, "D": 20}}, {"owed": {"A": 90, "B": 20, "C": 20}}),
    ("same_day", {"dues": [due(ago(-3))] * 3}, {"dues": [due(ago(-3)), due(ago(-3)), due(ago(-4))]}),
])
def test_a_tip_needs_its_evidence(kind: str, yes: dict[str, object], no: dict[str, object]) -> None:
    found = tips.tip(shop(**yes), TODAY, [])
    assert found and found.kind == kind
    assert tips.tip(shop(**no), TODAY, []) is None


def test_put_away_twice_means_quiet_for_30_days() -> None:
    often = shop(bought=[("Tel", ago(n)) for n in (1, 2, 3)])
    assert tips.tip(often, TODAY, [("same_item", TODAY)]) is None
    assert tips.tip(often, TODAY, [("same_item", ago(1))])
    assert tips.tip(often, TODAY, [("same_item", ago(1)), ("same_item", ago(29))]) is None
    assert tips.tip(often, TODAY, [("same_item", ago(1)), ("same_item", ago(30))])


def test_the_week_on_screen(demo: TestClient) -> None:
    before = demo.get("/api/week").json()
    assert before["left"] == sum(row["amount"] for row in before["rows"]) > 0
    write(demo, "Dukaan ka kharcha 300 diya")
    after = demo.get("/api/week").json()
    assert after["left"] == before["left"] - 30000
    page = demo.get(f"/api/people/{person_id(demo, 'Ramesh')}").json()
    assert demo.post(f"/api/entries/{page['entries'][0]['id']}/reverse").status_code == 200
    assert demo.get("/api/week").json()["new_udhaar"] == before["new_udhaar"] - 150000


def test_an_empty_shop_does_not_know(visit: Callable[[], TestClient]) -> None:
    client = visit()
    client.post("/api/demo", json={"language": "en", "empty": True})
    page = client.get("/api/week").json()
    assert page["rows"] == [] and page["left"] is None and page["tip"] is None and "yet" in page["say"]["text"]


def test_asking_where_the_money_went(demo: TestClient) -> None:
    heard = say(demo, "Is hafte paisa kahan gaya?")
    assert not heard["cards"] and "badha" in heard["reply"]["text"] and "munafa" not in heard["reply"]["text"].lower()
    assert balance(demo, "Ramesh") == 2500


def test_a_tip_can_be_put_away(demo: TestClient, clock: Clock) -> None:
    assert demo.get("/api/week").json()["tip"]
    assert demo.post("/api/tip/put-away").status_code == 204
    assert demo.post("/api/tip/put-away").status_code == 204
    assert demo.get("/api/week").json()["tip"] is None
    clock.forward(days=1)
    assert demo.get("/api/week").json()["tip"]


def test_the_call_ends_with_the_tip(demo: TestClient) -> None:
    call = demo.post("/api/calls").json()
    said = []
    for words in ("haan", "pata nahi", "nahi", "nahi"):
        said.append(demo.post(f"/api/calls/{call['id']}/turn", json={"words": words}).json())
        if said[-1]["ended"]:
            break
    assert said[-1]["ended"] and "Tel is hafte 3 baar" in said[-1]["say"]["text"]
