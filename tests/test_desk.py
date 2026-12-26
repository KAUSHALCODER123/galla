"""The promises made to a shopkeeper, checked through the API and a real Postgres."""
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from galla.api.session import Services
from galla.core.entries import EntryType, Pot, effect
from galla.providers.base import ProviderDown
from galla.store.shop import NewEntry, Row, ShopStore
from galla.understand import rules
from galla.understand.heard import Heard, HeardEntry, Intent

from .conftest import Clock
from .helpers import answer, balance, confirm, only_card, person_id, say, write

CREDIT = "Ramesh ko paanch sau ka saman udhaar diya"


def test_home_reads_balances_once_for_all_waiting_cards(demo: TestClient, clock: Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    first = only_card(demo, CREDIT + ", kal dega")
    clock.forward(days=2)
    second = only_card(demo, CREDIT + ", kal dega")
    reads = 0
    people = ShopStore.people

    def counted(store: ShopStore) -> list[Row]:
        nonlocal reads
        reads += 1
        return people(store)

    monkeypatch.setattr(ShopStore, "people", counted)
    assert demo.get("/api/home").json()["open_cards"] == [first, second]
    assert reads <= 2  # once for the plan and once for the cards


def test_nothing_is_written_before_a_yes(demo: TestClient) -> None:
    before = balance(demo, "Ramesh")
    card = only_card(demo, CREDIT)
    assert balance(demo, "Ramesh") == before
    demo.post(f"/api/drafts/{card['id']}/reject")
    assert balance(demo, "Ramesh") == before
    assert confirm(demo, card).status_code == 409


def test_the_card_shows_the_balance_that_saving_gives(demo: TestClient) -> None:
    card = only_card(demo, CREDIT)
    assert "₹3,000" in card["lines"][0]["after"]
    assert "₹3,000" in confirm(demo, card).json()["say"]["text"]
    assert balance(demo, "Ramesh") == 3000


def test_an_unclear_card_cannot_be_saved(demo: TestClient) -> None:
    card = only_card(demo, "Ramesh ko do teen sau ka saman udhaar diya")
    assert card["question"]["id"] == "amount"
    assert confirm(demo, card).json() == {"code": "not_clear_yet"}
    fixed = answer(demo, card, "teen sau")
    assert fixed["understood"] and fixed["card"]["question"] is None
    assert confirm(demo, fixed["card"]).status_code == 200
    assert balance(demo, "Ramesh") == 2800


@pytest.mark.parametrize("words, saved, open_after", [
    ("haan", 500, 0), ("हाँ लिख दो", 500, 0), ("nahi", 0, 0), ("hmm", 0, 1), ("", 0, 1), ("haan nahi", 0, 1),
])
def test_a_spoken_reply_to_a_clear_card(demo: TestClient, words: str, saved: int, open_after: int) -> None:
    answer(demo, only_card(demo, CREDIT), words)
    assert balance(demo, "Ramesh") == 2500 + saved
    assert len(demo.get("/api/home").json()["open_cards"]) == open_after


def test_a_spoken_yes_never_saves_an_unclear_card(demo: TestClient) -> None:
    card = only_card(demo, "Ramesh ko do teen sau ka saman udhaar diya")
    assert answer(demo, card, "haan")["card"]["question"]["id"] == "amount"
    assert balance(demo, "Ramesh") == 2500


def test_confirming_twice_at_once_saves_once(demo: TestClient) -> None:
    card = only_card(demo, CREDIT)
    with ThreadPoolExecutor(6) as pool:
        codes = [r.status_code for r in pool.map(lambda _: confirm(demo, card), range(6))]
    assert codes == [200] * 6
    assert balance(demo, "Ramesh") == 3000


def test_sending_the_same_note_twice_makes_one_card(demo: TestClient) -> None:
    client_id = str(uuid4())
    first, second = (say(demo, CREDIT, client_id=client_id) for _ in range(2))
    assert first["cards"][0]["id"] == second["cards"][0]["id"]
    assert len(demo.get("/api/home").json()["open_cards"]) == 1


def test_a_card_changed_on_another_phone_is_not_saved_blindly(demo: TestClient) -> None:
    card = only_card(demo, CREDIT)
    answer(demo, card, "500 nahi 600")
    assert confirm(demo, card).json() == {"code": "changed_elsewhere"}


def test_undo_keeps_both_entries_and_restores_everything(demo: TestClient) -> None:
    page = f"/api/people/{person_id(demo, 'Ramesh')}"
    before = demo.get(page).json()
    write(demo, "Ramesh ko paanch sau ka saman udhaar diya, somvar ko dega")
    during = demo.get(page).json()
    entry = during["entries"][0]
    for _ in range(2):  # twice changes nothing more
        assert demo.post(f"/api/entries/{entry['id']}/reverse").status_code == 200
    after = demo.get(page).json()
    assert len(during["dues"]) == len(before["dues"]) + 1
    assert after["person"] == before["person"] and after["dues"] == before["dues"]
    assert len(after["entries"]) == len(before["entries"]) + 2
    undo = next(e for e in after["entries"] if e["is_undo"])
    assert demo.post(f"/api/entries/{undo['id']}/reverse").json() == {"code": "already_an_undo"}


def test_part_paid_sale_is_saved_and_undone_together(demo: TestClient) -> None:
    card = only_card(demo, "Nilesh ko 500 ka saman diya, 200 diya")
    assert card["question"]["id"] == "party"
    ready = answer(demo, card, "new")["card"]
    assert ready["question"] is None and len(ready["lines"]) == 2
    confirm(demo, ready)
    assert balance(demo, "Nilesh") == 300
    entries = demo.get(f"/api/people/{person_id(demo, 'Nilesh')}").json()["entries"]
    demo.post(f"/api/entries/{entries[0]['id']}/reverse")
    assert balance(demo, "Nilesh") == 0


def test_a_new_person_is_added_only_after_a_yes(demo: TestClient) -> None:
    card = only_card(demo, "Rakesh ko sau ka saman udhaar diya")
    assert [o["label"] for o in card["question"]["options"]] == ["Ramesh, Gali 4", "Naya: Rakesh"]
    assert "Rakesh" not in [p["name"] for p in demo.get("/api/people").json()]
    confirm(demo, answer(demo, card, "new")["card"])
    assert balance(demo, "Rakesh") == 100


def test_letting_a_debt_go_asks_first(demo: TestClient) -> None:
    card = only_card(demo, "Sunita ka paisa ab nahi aayega")
    assert card["question"]["id"] == "write_off"
    ready = answer(demo, card, "haan")["card"]
    confirm(demo, ready)
    assert balance(demo, "Sunita") == 0


def test_the_same_entry_again_is_warned_about(demo: TestClient) -> None:
    write(demo, CREDIT)
    assert only_card(demo, CREDIT)["warnings"]
    assert only_card(demo, "Ramesh ko chhe sau ka saman udhaar diya")["warnings"] == []


def test_when_sarvam_is_down_typing_still_works(demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch) -> None:
    def down(*_: object) -> None:
        raise ProviderDown("test")

    for name in ("understand", "movements", "entry_types", "transcribe", "speak"):
        monkeypatch.setattr(services.provider, name, down)
    write(demo, CREDIT)
    assert balance(demo, "Ramesh") == 3000
    note = {"audio": ("n.webm", b"x", "audio/webm")}
    response = demo.post("/api/voice", files=note, data={"client_id": str(uuid4())})
    assert (response.status_code, response.json()) == (503, {"code": "voice_down"})
    assert demo.post("/api/speech", json={"speech": "कल"}).status_code == 204


def test_prism_disagreeing_means_a_question(demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(services.provider, "movements", lambda sentences: [("money_came_in_from_person", 0.97)] * len(sentences))
    assert only_card(demo, CREDIT)["question"]["id"] == "type"
    monkeypatch.setattr(services.provider, "movements", lambda sentences: [("other", 0.6)] * len(sentences))
    assert only_card(demo, CREDIT)["question"] is None  # the model and our rules agree, and Prism is unsure
    monkeypatch.setattr(services.provider, "movements", lambda sentences: [("goods_went_out", 0.97)] * len(sentences))
    assert only_card(demo, CREDIT)["question"] is None


PAID = "Sunita ne 500 diya"


def heard_as(words: str, model: str) -> Heard:
    read = rules.understand(words)
    read.entries[0].type = model  # type: ignore[assignment]
    return read


@pytest.mark.parametrize("choice, model, asks", [
    (("payment_received", 0.97), "unclear", None),
    (("payment_received", 0.94), "unclear", "type"),  # not sure enough
    (("credit_sale", 0.99), "unclear", "type"),  # our rules read a payment
    (None, "unclear", "type"),
    (("payment_received", 0.97), "credit_sale", None),  # the model disagreed with our rules, and Prism sided with the rules
    (("credit_sale", 0.99), "credit_sale", "type"),
])
def test_an_unsure_type_needs_prism_and_our_rules(
    demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch,
    choice: tuple[str, float] | None, model: str, asks: str | None,
) -> None:
    monkeypatch.setattr(services.provider, "understand", lambda words: heard_as(words, model))
    monkeypatch.setattr(services.provider, "entry_types", lambda sentences: [choice] * len(sentences))
    card = only_card(demo, PAID)
    assert (card["question"] or {}).get("id") == asks
    assert balance(demo, "Sunita") == 2000  # nothing is saved without a yes


@pytest.mark.parametrize("words, model, asks", [
    ("गुप्ता जी के खाते में 2000 online डाल दिए", "opening_balance", None),  # our rules read a payment, and so does Prism
    ("गुप्ता जी का हिसाब 3000 कम किया, नकद देकर", "discount_given", "type"),
    ("Gupta ji ka purana 2000 udhaar hai", "opening_balance", None),  # no money moved, so nothing to doubt
])
def test_money_that_moved_is_not_an_old_balance_or_a_discount(
    demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch, words: str, model: str, asks: str | None,
) -> None:
    rupees = 3000 if "3000" in words else 2000
    entry = HeardEntry(type=EntryType(model), party_text="Gupta ji", amount_text=str(rupees), amount_rupees=rupees,
                       side="shop_owes_them", source_words=words)
    monkeypatch.setattr(services.provider, "understand", lambda _: Heard(intent=Intent.RECORD, entries=[entry]))
    monkeypatch.setattr(services.provider, "entry_types", lambda sentences: [("supplier_paid", 0.97)] * len(sentences))
    assert (only_card(demo, words)["question"] or {}).get("id") == asks


def test_prism_cannot_overrule_the_khata(demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch) -> None:
    """Kavita owes nothing, so her 500 may be an advance or a loan. Only the shopkeeper knows."""
    monkeypatch.setattr(services.provider, "understand", lambda words: heard_as(words, "unclear"))
    monkeypatch.setattr(services.provider, "entry_types", lambda sentences: [("payment_received", 0.99)] * len(sentences))
    assert only_card(demo, "Kavita ne 500 diya")["question"]["id"] == "type"


def test_voice_note(demo: TestClient) -> None:
    body = {"client_id": str(uuid4())}
    response = demo.post("/api/voice", files={"audio": ("n.webm", b"x", "audio/webm;codecs=opus")}, data=body)
    assert response.json()["cards"][0]["lines"][0]["amount"] == 250000
    assert demo.post("/api/voice", files={"audio": ("n.exe", b"x", "text/html")},
                     data={"client_id": str(uuid4())}).status_code == 415


# --- the plan ---


def test_the_shortfall_from_the_plan_document(demo: TestClient) -> None:
    write(demo, "Galle mein chhe hazaar hai")
    plan = demo.get("/api/home").json()["plan"]
    assert (plan["in_hand"], plan["to_pay"], plan["gap"]) == (600000, 1000000, 400000)
    assert [(t["kind"], t["name"]) for t in plan["tasks"]] == [("ask", "Ramesh"), ("ask", "Sunita"), ("pay", "Suresh")]

    write(demo, "Ramesh ne hazaar abhi de diya, cash")
    plan = demo.get("/api/home").json()["plan"]
    assert (plan["in_hand"], plan["gap"], balance(demo, "Ramesh")) == (700000, 300000, 1500)


def test_money_already_in_the_count_is_not_added_twice(demo: TestClient) -> None:
    write(demo, "Galle mein chhe hazaar hai")
    card = only_card(demo, "Ramesh ne hazaar wapas diya")
    assert card["question"]["id"] == "in_count"
    confirm(demo, answer(demo, card, "haan")["card"])
    assert demo.get("/api/home").json()["plan"]["in_hand"] == 600000
    assert balance(demo, "Ramesh") == 1500


def test_an_undo_after_a_count_leaves_the_counted_cash_alone(demo: TestClient, clock: Clock) -> None:
    write(demo, "Ramesh ne paanch sau wapas diya")
    clock.forward(minutes=1)
    write(demo, "Galle mein chhe hazaar hai")
    entry = demo.get(f"/api/people/{person_id(demo, 'Ramesh')}").json()["entries"][0]
    demo.post(f"/api/entries/{entry['id']}/reverse")
    assert demo.get("/api/home").json()["plan"]["in_hand"] == 600000


def test_a_new_promise_replaces_the_old_one(demo: TestClient) -> None:
    page = f"/api/people/{person_id(demo, 'Ramesh')}"
    [old] = demo.get(page).json()["dues"]
    card = only_card(demo, "Ramesh ne bola dhai hazaar somvar ko dega")
    while card["question"]:
        card = answer(demo, card, card["question"]["options"][0]["value"])["card"]
    confirm(demo, card)
    [new] = demo.get(page).json()["dues"]
    assert new["day"] != old["day"] and new["amount"] == 250000


def test_quiet_people_are_never_suggested(demo: TestClient) -> None:
    write(demo, "Galle mein chhe hazaar hai")
    demo.put(f"/api/people/{person_id(demo, 'Ramesh')}", json={"detail": "", "dont_remind": True})
    assert "Ramesh" not in [t["name"] for t in demo.get("/api/home").json()["plan"]["tasks"]]


# --- asking and stock ---


@pytest.mark.parametrize("words, expected", [
    ("Ramesh ka kitna baaki hai?", "Ramesh ka ₹2,500 baaki hai."),
    ("Suresh ka kitna baaki hai?", "Suresh ko ₹10,000 dena hai."),
    ("Ramesh par kul kitna bakaya hai?", "Ramesh ka ₹2,500 baaki hai."),
    ("Kal kisko dena hai?", "Suresh ko ₹10,000 dena hai."),
    ("Sabse zyada kiska baaki hai?", "Ramesh"),
    ("Kul kitna udhaar baaki hai?", "₹5,140"),
    ("Is hafte kitna kharcha hua?", "₹1,050"),
    ("Mahesh ka kitna baaki hai?", "Mahesh naam khate mein nahi mila."),
    ("Kal mausam kaisa hai, kya lagta hai?", "Yeh abhi main nahi bata sakta."),
])
def test_questions(demo: TestClient, words: str, expected: str) -> None:
    heard = say(demo, words)
    assert heard["cards"] == [] and expected in heard["reply"]["text"]


def test_entry_and_question_together(demo: TestClient) -> None:
    heard = say(demo, "Ramesh ne 500 wapas diya, ab kitna baaki hai?")
    assert len(heard["cards"]) == 1 and "Ramesh" in heard["reply"]["text"]


def test_order_list(demo: TestClient) -> None:
    write(demo, "Cheeni khatam ho rahi hai")
    write(demo, "cheeni khatam")
    page = demo.get("/api/stock").json()
    assert [o["name"] for o in page["orders"]] == ["Cheeni"]
    assert [i["name"] for i in page["fast"]] == ["Maggi"]
    assert [i["name"] for i in page["stuck"]] == ["Biscuit"]
    assert [i["name"] for i in page["wanted"]] == ["Oats"]
    demo.post(f"/api/orders/{page['orders'][0]['id']}", json={"status": "ordered"})
    assert demo.get("/api/stock").json()["orders"] == []


# --- the books ---


def test_entries_cannot_be_changed_even_by_our_own_code(demo: TestClient, services: Services) -> None:
    write(demo, CREDIT)
    for sql in ("UPDATE entries SET amount_paise = 1", "DELETE FROM entries", "TRUNCATE entries CASCADE"):
        with pytest.raises(psycopg.errors.RaiseException), services.db._pool.connection() as conn:
            conn.execute(sql)


_MOVES = st.lists(
    st.tuples(
        st.sampled_from([E for E in EntryType if E is not EntryType.WRITE_OFF]), st.integers(1, 10**8),
        st.sampled_from(list(Pot)), st.booleans(), st.booleans(), st.booleans(),
    ),
    max_size=12,
)


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(moves=_MOVES)
def test_totals_always_equal_the_entries(services: Services, moves: list[tuple[EntryType, int, Pot, bool, bool, bool]]) -> None:
    """After any mix of entries and undos, balances and cash are the sum of what was not undone."""
    with services.db.accounts() as accounts:
        shop, user = accounts.create_shop(shop="t", owner="t", phone=None, pin_hash=None, language="en")
    now = services.now()
    cash = owed = 0
    with services.db.shop(shop) as store:
        party = store.add_person("P")
        written = []
        for kind, amount, pot, refunded, positive, undo in moves:
            change = effect(kind, amount, pot, refunded=refunded, positive=positive)
            written.append((store.add_entry(NewEntry(kind, amount, change, party, now, now.date()), user_id=user, via="t"), undo))
            if not undo:
                cash, owed = cash + change.cash, owed + change.balance
    from galla.desk import Desk

    desk = Desk(lambda: services.db.shop(shop), services.provider, user, services.now)
    for entry_id, undo in written:
        if undo:
            desk.reverse(entry_id, "t")
    with services.db.shop(shop) as store:
        person = store.person(party)
        assert person and int(person["balance"]) == owed
        assert store.moved_since(now - timedelta(days=1))[0] == cash


def test_after_a_yes_the_app_knows_whose_parchi_to_offer(demo: TestClient) -> None:
    ramesh = person_id(demo, "Ramesh")
    assert confirm(demo, only_card(demo, CREDIT)).json()["person"] == ramesh
    assert answer(demo, only_card(demo, "Ramesh ne do sau wapas diya"), "haan")["person"] == ramesh
    assert answer(demo, only_card(demo, CREDIT), "nahi")["person"] is None
    assert confirm(demo, only_card(demo, "Bijli ka bill 800 diya")).json()["person"] is None


def test_the_plan_names_who_pays_and_who_is_paid(demo: TestClient) -> None:
    plan = demo.get("/api/home").json()["plan"]
    assert sum(p["amount"] for p in plan["pays"]) == plan["to_pay"] > 0
    assert sum(p["amount"] for p in plan["gets"]) == plan["will_get"]
    assert all(p["name"] for p in plan["pays"] + plan["gets"])


def test_an_ordinary_day_is_known_only_after_seven(visit: Callable[[], TestClient], clock: Clock) -> None:
    demo = visit()
    demo.post("/api/demo", json={"language": "hi-Latn", "empty": True})
    known = None
    for day in range(8):
        card = only_card(demo, f"aaj {4000 + 100 * day} ki bikri hui")
        while card["question"]:
            card = answer(demo, card, "nahi")["card"]
        confirm(demo, card)
        known = demo.get("/api/home").json()["plan"]["usual"]
        assert (known is None) == (day < 7), "today is not over, so it does not count yet"
        clock.forward(days=1)
    assert known == 430000
