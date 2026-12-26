"""Instalments, quiet people, the day-close difference, buying prices, order sizes, statements and kept bills."""
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from galla.api.session import Services
from galla.core.festivals import festival_time
from galla.core.instalments import Every, how_many, pay_day, schedule
from galla.core.stock import Signal, order_like_last_time
from galla.providers.mock import SAMPLE_BILL
from galla.understand.bill import Bill, BillKind, Row, to_draft
from galla.understand.heard import Heard
from galla.understand.statement import to_papers

from .conftest import Clock
from .helpers import answer, balance, confirm, only_card, person_id, say, write
from .test_bill import PHOTO
from .test_bill import send as send_bill
from .test_evening import Call

JAN_5, NOW = date(2027, 1, 5), datetime(2027, 1, 5, 12, tzinfo=UTC)


def test_parts_add_up_and_the_31st_stays_in_its_month() -> None:
    assert schedule(JAN_5, Every.MONTH, 4, 3000, 10000) == [
        (JAN_5, 3000), (date(2027, 2, 5), 3000), (date(2027, 3, 5), 3000), (date(2027, 4, 5), 1000)]
    assert pay_day(date(2027, 1, 31), Every.MONTH, 1) == date(2027, 2, 28)
    assert pay_day(date(2027, 1, 31), Every.MONTH, 2) == date(2027, 3, 31)
    assert how_many(JAN_5, Every.MONTH, date(2027, 6, 30)) == 6
    assert how_many(JAN_5, Every.WEEK, date(2027, 1, 18)) == 2


def dues(client: TestClient, name: str) -> list[tuple[str, int]]:
    page = client.get(f"/api/people/{person_id(client, name)}").json()
    return [(d["day"], d["amount"] // 100) for d in page["dues"]]


def test_a_loan_already_in_the_khata_is_split_by_our_own_maths(demo: TestClient) -> None:
    card = only_card(demo, "Suresh ko har mahine ki 5 tareekh ko 3000 dena hai")
    assert card["question"] is None, card["question"]
    [note] = card["lines"][0]["notes"]
    assert "4 kist" in note and "5 Jan" in note and "5 Apr" in note  # 10,000 is owed
    confirm(demo, card)
    assert balance(demo, "Suresh") == -10000
    assert [amount for _, amount in dues(demo, "Suresh")] == [3000, 3000, 3000, 1000]
    write(demo, "Suresh ko teen hazaar wapas diya")
    assert [amount for _, amount in dues(demo, "Suresh")] == [3000, 3000, 1000]


def test_a_new_loan_with_parts_is_one_card(demo: TestClient) -> None:
    card = only_card(demo, "Mahesh se 10,000 udhaar liya, har mahine 2,000 dunga")
    card = answer(demo, card, "new")["card"]
    assert card["question"]["id"] == "due"
    card = answer(demo, card, "5 tareekh")["card"]
    if card["question"]:  # asked an hour after a count
        card = answer(demo, card, "no")["card"]
    assert "5 kist" in card["lines"][0]["notes"][0] and card["lines"][0]["amount"] == 1000000
    confirm(demo, card)
    assert balance(demo, "Mahesh") == -10000 and len(dues(demo, "Mahesh")) == 5


def test_an_emi_that_is_not_in_the_khata_asks_how_many(demo: TestClient) -> None:
    card = only_card(demo, "Saral Finance ki har mahine ki 10 tareekh ko kist 4250 deni hai")
    card = answer(demo, card, "new")["card"]
    assert card["question"]["id"] == "times"
    assert not answer(demo, card, "bahut saari")["understood"]
    card = answer(demo, card, "6")["card"]
    assert card["question"]["id"] == "add_to_khata" and "₹25,500" in card["question"]["text"]
    card = answer(demo, card, "nahi")["card"]
    confirm(demo, card)
    assert balance(demo, "Saral Finance") == 0 and len(dues(demo, "Saral Finance")) == 6


def test_an_unknown_end_writes_only_the_next_part(demo: TestClient) -> None:
    card = only_card(demo, "Saral Finance ki har mahine ki 10 tareekh ko kist 4250 deni hai")
    card = answer(demo, answer(demo, card, "new")["card"], "later")["card"]
    card = answer(demo, card, "nahi")["card"]
    confirm(demo, card)
    assert len(dues(demo, "Saral Finance")) == 1


@pytest.mark.parametrize("words", [
    "Suresh ko har mahine ki 5 tareekh ko 2000 dena hai, 5 kist",
    "Suresh ko har mahine ki 5 tareekh ko 2000 dena hai, May tak",
])
def test_the_end_can_be_said(demo: TestClient, words: str) -> None:
    [card] = say(demo, words)["cards"]
    assert "5 kist" in card["lines"][0]["notes"][0] and "5 May" in card["lines"][0]["notes"][0]


def test_nobody_is_suggested_until_their_quiet_time_ends(demo: TestClient, clock: Clock) -> None:
    ramesh = person_id(demo, "Ramesh")
    demo.put(f"/api/people/{ramesh}", json={"detail": "", "dont_remind": True, "dont_remind_until": "2026-12-31"})

    def asked() -> list[str]:
        return [t["name"] for t in demo.get("/api/home").json()["plan"]["tasks"] if t["kind"] == "ask"]

    assert "Ramesh" not in asked()
    assert demo.get(f"/api/people/{ramesh}").json()["person"]["dont_remind_until"] == "2026-12-31"
    clock.forward(days=7)
    assert "Ramesh" in asked()
    assert demo.get(f"/api/people/{ramesh}").json()["person"]["dont_remind"] is False


def close_the_day(demo: TestClient, cash: str, sales: bool = True) -> Call:
    if sales:
        write(demo, "Aaj ki bikri 5000 upi se")
    call = Call(demo)
    call.says("haan")
    call.says(cash)
    call.says("haan")
    call.says("bas")
    return call


def test_the_cash_difference_is_written_only_after_a_yes(demo: TestClient) -> None:
    call = close_the_day(demo, "5800")
    assert "khate se kam" in call.last["say"]["text"] and "₹200" in call.last["say"]["text"]
    assert "count_adjustment" not in demo.get("/api/export").text
    assert "khatam" in call.says("haan")
    assert "count_adjustment" in demo.get("/api/export").text
    assert demo.get("/api/home").json()["plan"]["in_hand"] == 580000  # the count already had it
    call = close_the_day(demo, "5800", sales=False)
    assert "khatam" in call.last["say"]["text"]  # nothing is off any more


def test_no_difference_card_without_todays_sales_or_after_a_no(demo: TestClient) -> None:
    assert "khatam" in close_the_day(demo, "5800", sales=False).last["say"]["text"]
    call = close_the_day(demo, "5700")
    assert "₹100" in call.last["say"]["text"]
    assert "khatam" in call.says("nahi")
    assert "count_adjustment" not in demo.get("/api/export").text


# --- buying prices ---


def test_a_said_price_is_kept_and_answered(demo: TestClient, clock: Clock) -> None:
    write(demo, "Cheeni 50 kilo aayi, 40 rupaye kilo")
    clock.forward(days=8)
    [card] = say(demo, "Cheeni 50 kilo aayi, 44 rupaye kilo")["cards"]
    assert "Rate: ₹44, kg" in card["lines"][0]["notes"]
    confirm(demo, card)
    reply = say(demo, "Cheeni kitne ki aayi thi pichli baar?")["reply"]["text"]
    assert "₹44" in reply and "kg" in reply
    clock.forward(days=1)
    tips = set()
    for _ in range(4):
        tips.add((demo.get("/api/week").json()["tip"] or {"text": ""})["text"])
        clock.forward(days=1)
    assert any("₹40" in t and "₹44" in t for t in tips)


def test_an_unknown_price_is_said_to_be_unknown(demo: TestClient) -> None:
    write(demo, "Cheeni 50 kilo aayi")
    assert "Rate abhi pata nahi" in say(demo, "Cheeni kitne ki aayi thi pichli baar?")["reply"]["text"]


def test_a_bill_gives_prices_only_when_its_rows_add_up() -> None:
    draft = to_draft(SAMPLE_BILL, shop="S", owner="O", today=JAN_5, read_at=NOW)
    assert draft and draft.bill
    [flour, sugar, oil] = draft.bill.items
    assert (flour.price_paise, flour.price_unit) == (39000, "bori (10 kg)")
    assert (sugar.price_paise, sugar.price_unit) == (4200, "kg") and (oil.price_paise, oil.price_unit) == (14000, "piece (1 L)")
    wrong = SAMPLE_BILL.model_copy(update={"total_text": "6,850.00"})
    draft = to_draft(wrong, shop="S", owner="O", today=JAN_5, read_at=NOW)
    assert draft and draft.bill and all(i.price_paise is None for i in draft.bill.items)


# --- "itna mangwa lo" ---


def seen(*signals: tuple[str, int, str | None]) -> list[Signal]:
    start = datetime(2027, 2, 1, 9, tzinfo=UTC)
    return [Signal(kind, start + timedelta(days=day), quantity) for kind, day, quantity in signals]


@pytest.mark.parametrize("signals, quantity, more", [
    ([("arrived", 0, "2 carton"), ("ran_out", 5, None)], "3 carton", True),
    ([("arrived", 0, "do carton"), ("ran_out", 5, None)], "3 carton", True),
    ([("arrived", 0, "10 kilo"), ("ran_out", 7, None)], "13 kilo", True),
    ([("arrived", 0, "2 carton"), ("ran_out", 20, None)], "2 carton", False),
    ([("arrived", 0, "1 bori"), ("ran_out", 3, None)], "1 bori", False),
    ([("arrived", 0, "2 carton")], "2 carton", False),
])
def test_order_the_same_or_a_little_more(signals: list[tuple[str, int, str | None]], quantity: str, more: bool) -> None:
    order = order_like_last_time(seen(*signals))
    assert order and (order.quantity, order.more, order.festival) == (quantity, more, False)


def test_no_last_quantity_means_no_suggestion() -> None:
    assert order_like_last_time(seen(("arrived", 0, None), ("ran_out", 3, None))) is None


def test_the_order_list_suggests_a_quantity_and_mentions_the_festival(demo: TestClient, clock: Clock) -> None:
    write(demo, "Maggi 4 carton aaya")
    clock.forward(days=3)  # 28 December, too late for Christmas
    write(demo, "Maggi khatam ho gaya")
    [order] = [o for o in demo.get("/api/stock").json()["orders"] if o["name"] == "Maggi"]
    assert order["suggest"]["quantity"] == "5 carton" and "tyohar" not in order["suggest"]["say"]
    demo.put(f"/api/orders/{order['id']}/quantity", json={"quantity": "5 carton"})
    [order] = [o for o in demo.get("/api/stock").json()["orders"] if o["name"] == "Maggi"]
    assert order["quantity"] == "5 carton" and order["suggest"] is None
    assert festival_time(date(2026, 12, 25)) and festival_time(date(2027, 3, 16)) and not festival_time(date(2027, 2, 10))


# --- bank statements ---

ROWS = [
    Row(date="24/12/2026", name="RAMESH", paid_in="1,000.00", balance="11,000.00"),
    Row(date="24/12/2026", name="GUPTA TRADERS", paid_out="2,000.00", balance="9,000.00"),
    Row(date="25/12/2026", name=None, paid_out="3,000.00", balance="6,000.00"),
    Row(date="25/12/2026", name="KAVITA", paid_in="350.00", balance="6,850.00"),
    Row(date="25/12/2026", name="BIG BAZAR", paid_out="500.00", balance="6,350.00"),
]


def test_a_statement_amount_is_trusted_only_when_the_balance_agrees() -> None:
    assert [(p.name, sure) for p, sure in to_papers(ROWS)] == [
        ("RAMESH", False), ("GUPTA TRADERS", True), ("KAVITA", False), ("BIG BAZAR", True)]
    backwards = to_papers([*ROWS[1::-1], Row(name="X", paid_in="1", balance="10,000.00")])
    assert [sure for _, sure in backwards] == [True, True, False]


def test_a_statement_pdf_becomes_cards(demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch) -> None:
    bill = Bill(kind=BillKind.STATEMENT, from_name="Nagrik Bank", bill_number="009812345674417", statement=ROWS)
    monkeypatch.setattr(services.provider, "read_bill", lambda *_: bill)
    heard = send_bill(demo).json()
    assert "12345674417" not in str(heard) and heard["cards"][0]["words"] == "Nagrik Bank XX4417"
    assert [c["lines"][0]["title"] for c in heard["cards"]] == [
        "RAMESH se paisa mila", "Gupta Traders ko maal ka paisa diya", "KAVITA se paisa mila"]  # a name settles after its amount
    assert [c["question"] and c["question"]["id"] for c in heard["cards"]] == ["amount", None, "amount"]
    assert "BIG BAZAR" in heard["reply"]["text"]
    before = balance(demo, "Gupta Traders")
    confirm(demo, heard["cards"][1])
    assert balance(demo, "Gupta Traders") == before + 2000


# --- keeping the paper ---


def test_a_bill_is_kept_only_when_asked_and_only_after_it_is_written(demo: TestClient, visit: Callable[[], TestClient]) -> None:
    [card] = send_bill(demo).json()["cards"]

    def keep() -> Any:
        return demo.put(f"/api/originals/{card['id']}", files={"file": ("bill", PHOTO, "image/jpeg")})

    assert keep().status_code == 404 and demo.get("/api/originals").json() == []
    confirm(demo, card)
    assert keep().status_code == 204 and keep().status_code == 204
    [kept] = demo.get("/api/originals").json()
    assert "Gupta Traders" in kept["words"]
    assert demo.get(f"/api/originals/{kept['id']}").content == PHOTO
    assert demo.put(f"/api/originals/{card['id']}", files={"file": ("x", b"<html>", "text/html")}).status_code == 415
    assert demo.delete(f"/api/originals/{kept['id']}").status_code == 204
    assert demo.get(f"/api/originals/{kept['id']}").status_code == 404
    keep()
    assert demo.request("DELETE", "/api/shop", json={}).status_code == 204


# --- what the live model really answered on 26 Dec 2026 ---


@pytest.mark.parametrize(("words", "model", "title", "price"), [
    ("Tel 5 litre aaya, 140 rupaye litre", {"entries": [
        {"type": "purchase_credit", "item_text": "Tel 5 litre", "amount_text": "140 rupaye litre", "amount_rupees": 700,
         "source_words": "Tel 5 litre aaya, 140 rupaye litre"}]}, "Tel aaya", "₹140, litre"),
    ("Tel 5 litre aaya, 140 rupaye litre", {"stock": [
        {"type": "arrived", "item_text": "Tel 5", "quantity_text": "140 rupaye litre"}]}, "Tel aaya", "₹140, litre"),
    ("मैगी के दो पेटी आए, एक पेटी तीन सौ का", {"stock": [
        {"type": "arrived", "item_text": "मैगी", "quantity_text": "दो पेटी"}], "entries": [
        {"type": "unclear", "amount_text": "तीन सौ", "amount_rupees": 300, "source_words": "एक पेटी तीन सौ का"}]},
     "मैगी aaya", "₹300, peti"),
])
def test_a_price_is_not_a_purchase(
    demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch,
    words: str, model: dict[str, Any], title: str, price: str,
) -> None:
    monkeypatch.setattr(services.provider, "understand", lambda _: Heard.model_validate({"intent": "record"} | model))
    card = only_card(demo, words)
    assert (card["lines"][0]["title"], card["question"]) == (title, None)
    assert any(price in note for note in card["lines"][0]["notes"])


def test_what_ran_out_goes_on_the_order_list(demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch) -> None:
    gone = Heard.model_validate({"intent": "record", "stock": [{"type": "ran_out", "item_text": "Maggi"}]})
    monkeypatch.setattr(services.provider, "understand", lambda _: gone)
    write(demo, "Maggi khatam ho gaya")
    assert [o["name"] for o in demo.get("/api/stock").json()["orders"]] == ["Maggi"]


def test_an_amount_that_was_taken_back_is_never_on_the_card(
    demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch,
) -> None:
    words = "Ramesh को 700 नहीं 800 का सामान उधार दिया।"
    slip = Heard.model_validate({"intent": "record", "entries": [
        {"type": "credit_sale", "party_text": "Ramesh", "amount_text": "700", "amount_rupees": 700, "source_words": words}]})
    monkeypatch.setattr(services.provider, "understand", lambda _: slip)
    assert only_card(demo, words)["lines"][0]["amount"] == 80000


def test_a_debt_in_parts_is_not_money_spent(demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch) -> None:
    words = "Suresh ko har mahine 2000 dena hai, 10 kist"
    wrong = Heard.model_validate({"intent": "record", "entries": [
        {"type": "expense", "party_text": "Suresh", "amount_text": "2000", "amount_rupees": 2000, "source_words": words}]})
    monkeypatch.setattr(services.provider, "understand", lambda _: wrong)
    card = only_card(demo, words)
    assert (card["lines"][0]["title"], card["question"]["id"]) == ("Suresh ko dena hai", "due")


def test_the_price_of_one_is_not_the_price_of_all(
    demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch,
) -> None:
    words = "Gupta Traders se tel 5 litre aaya, 140 rupaye litre"
    model = Heard.model_validate({"intent": "record", "entries": [
        {"type": "purchase_credit", "party_text": "Gupta Traders", "amount_text": "140", "amount_rupees": 140,
         "source_words": words}],
        "stock": [{"type": "arrived", "item_text": "tel", "quantity_text": "5 litre"}]})
    monkeypatch.setattr(services.provider, "understand", lambda _: model)
    [owed, goods] = say(demo, words)["cards"]
    assert owed["question"]["id"] == "amount" and any("₹140, litre" in n for n in goods["lines"][0]["notes"])


@pytest.mark.parametrize("words", ["Tel ka bhaav kya tha", "पिछली बार तेल किस रेट में आया था"])
def test_a_price_question_the_model_did_not_know(
    demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch, words: str,
) -> None:
    write(demo, "Tel 5 litre aaya, 140 rupaye litre")
    unsure = Heard.model_validate({"intent": "question", "question": {"kind": "unsupported"}})
    monkeypatch.setattr(services.provider, "understand", lambda _: unsure)
    assert "₹140" in say(demo, words)["reply"]["text"]
    assert "₹" not in say(demo, "Sona ka bhaav kya hai")["reply"]["text"]
