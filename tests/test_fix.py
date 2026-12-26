"""Fixing an entry after it is saved: a reversing entry and the right one, together, after a yes."""
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from galla.core.names import Known
from galla.understand.correction import Correction, read_correction

from .helpers import answer, balance, confirm, person_id, say, write

RAMESH, RAKESH, GUPTA = (Known(UUID(int=n), name) for n, name in enumerate(("Ramesh", "Rakesh", "Gupta Traders")))
PEOPLE = [RAMESH, RAKESH, GUPTA]


@pytest.mark.parametrize("words, meant", [
    ("150 nahi 180", Correction(new_amount=180, amount=150)),
    ("डेढ़ सौ नहीं एक सौ अस्सी", Correction(new_amount=180, amount=150)),
    ("Ramesh wala 150 nahi, 180 hai", Correction(new_amount=180, amount=150, party=RAMESH)),
    ("Ramesh nahi Rakesh", Correction(new_name="Rakesh", party=RAMESH)),
    ("रमेश नहीं राकेश था", Correction(new_name="Rakesh", party=RAMESH)),
    ("ulta hai", Correction(flip=True)),
    ("Ramesh wali entry ulti hai", Correction(flip=True, party=RAMESH)),
    ("last wala hata do", Correction(remove=True)),
    ("Ramesh wali 500 ki entry hata do", Correction(remove=True, amount=500, party=RAMESH)),
    ("आखिरी वाली एंट्री हटा दो", Correction(remove=True)),
    ("last wala 180 karo", Correction(new_amount=180)),
])
def test_what_is_a_fix(words: str, meant: Correction) -> None:
    assert read_correction(words, PEOPLE) == meant


@pytest.mark.parametrize("words", [
    "Ramesh nahi aaya", "Ramesh ko 700 nahi 800 diye", "paisa nahi hai", "kharab doodh hata diya", "nahi",
    "Ramesh nahi dega", "Ramesh ne 500 diye", "500 nahi mile", "Ramesh ka 500 baaki nahi hai", "aaj 500 ki bikri",
    "Ramesh nahi Suresh",  # a name the khata doesn't have needs the model to agree
])
def test_what_is_not_a_fix(words: str) -> None:
    assert read_correction(words, PEOPLE) is None


def test_a_new_name_is_believed_when_the_model_also_calls_it_a_fix() -> None:
    assert read_correction("Ramesh nahi Suresh", PEOPLE, told=True) == Correction(new_name="Suresh", party=RAMESH)
    assert read_correction("रमेश नहीं सुरेश", PEOPLE, told=True) == Correction(new_name="सुरेश", party=RAMESH)


def history(client: TestClient, name: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = client.get(f"/api/people/{person_id(client, name)}").json()["entries"]
    return entries


def test_a_wrong_amount_is_reversed_and_written_again(demo: TestClient) -> None:
    write(demo, "Ramesh ko 150 ka saman udhaar diya")
    [card] = say(demo, "150 nahi 180")["cards"]
    assert card["question"] is None and card["lines"][0]["amount"] == 18000
    assert "₹150" in " ".join(card["lines"][0]["notes"]) and "₹2,680" in card["lines"][0]["after"]
    assert balance(demo, "Ramesh") == 2650, "nothing changes before the yes"
    assert confirm(demo, card).status_code == 200
    assert balance(demo, "Ramesh") == 2680
    rows = history(demo, "Ramesh")[:3]
    assert {(r["amount"], r["undone"], r["is_undo"]) for r in rows} == {
        (15000, True, False), (15000, False, True), (18000, False, False)}
    [new] = [r for r in rows if r["amount"] == 18000]
    assert "₹150" in new["was"] and all(r["was"] is None for r in rows if r is not new)
    assert confirm(demo, card).status_code == 200
    assert balance(demo, "Ramesh") == 2680, "a second yes changes nothing"


def test_a_wrong_person_moves_the_amount(demo: TestClient) -> None:
    before = balance(demo, "Imran")
    write(demo, "Ramesh ko 150 ka saman udhaar diya")
    [card] = say(demo, "Ramesh nahi Imran")["cards"][:1]
    confirm(demo, card)
    assert (balance(demo, "Ramesh"), balance(demo, "Imran")) == (2500, before + 150)


def test_the_last_entry_can_be_removed_and_only_after_a_yes(demo: TestClient) -> None:
    write(demo, "Ramesh ko 150 ka saman udhaar diya")
    [card] = say(demo, "last wala hata do")["cards"]
    assert card["removes"] and card["lines"][0]["pot"] is None
    assert not answer(demo, card, "600")["understood"], "a removal has nothing to change"
    assert balance(demo, "Ramesh") == 2650
    assert answer(demo, card, "hata do")["card"] is None
    assert balance(demo, "Ramesh") == 2500


def test_a_no_leaves_the_entry_alone_and_shows_the_next_match(demo: TestClient) -> None:
    write(demo, "Ramesh ko 150 ka saman udhaar diya")
    write(demo, "Imran ko 150 ka saman udhaar diya")
    first, second = say(demo, "150 nahi 180")["cards"]
    assert "Imran" in first["lines"][0]["title"] and "Ramesh" in second["lines"][0]["title"]
    answer(demo, first, "nahi")
    assert confirm(demo, second).status_code == 200
    assert balance(demo, "Ramesh") == 2680


def test_a_yes_to_one_match_puts_the_others_away(demo: TestClient) -> None:
    write(demo, "Ramesh ko 150 ka saman udhaar diya")
    write(demo, "Imran ko 150 ka saman udhaar diya")
    first, _ = say(demo, "150 nahi 180")["cards"]
    confirm(demo, first)
    assert demo.get("/api/home").json()["open_cards"] == []
    assert balance(demo, "Ramesh") == 2650


def test_undoing_the_entry_puts_the_waiting_fix_away(demo: TestClient) -> None:
    write(demo, "Ramesh ko 150 ka saman udhaar diya")
    [card] = say(demo, "150 nahi 180")["cards"]
    demo.post(f"/api/entries/{history(demo, 'Ramesh')[0]['id']}/reverse")
    assert confirm(demo, card).status_code == 409
    assert balance(demo, "Ramesh") == 2500


def test_a_fix_keeps_the_promise_and_the_other_line(demo: TestClient) -> None:
    write(demo, "Ramesh ko 150 ka saman udhaar diya, somvar ko dega")
    dues = demo.get(f"/api/people/{person_id(demo, 'Ramesh')}").json()["dues"]
    [card] = say(demo, "150 nahi 180")["cards"]
    confirm(demo, card)
    after = demo.get(f"/api/people/{person_id(demo, 'Ramesh')}").json()["dues"]
    assert sorted((d["day"], d["amount"]) for d in after) == sorted(
        (d["day"], 18000 if d["amount"] == 15000 else d["amount"]) for d in dues)


def test_a_cash_entry_fixed_after_a_count_does_not_change_the_counted_cash(demo: TestClient, clock: Any) -> None:
    write(demo, "Bijli ka bill 150 diya")
    clock.forward(minutes=30)
    write(demo, "Galle mein 5000 cash hai")
    clock.forward(minutes=30)
    [card] = say(demo, "150 nahi 180")["cards"]
    assert card["question"] is None
    confirm(demo, card)
    assert demo.get("/api/home").json()["plan"]["in_hand"] == 500000


def test_nothing_to_fix_says_so(demo: TestClient) -> None:
    said = say(demo, "77 nahi 78")
    assert said["cards"] == [] and said["reply"]["text"]


def test_a_fix_from_the_persons_page(demo: TestClient) -> None:
    write(demo, "Ramesh ko 150 ka saman udhaar diya")
    entry = history(demo, "Ramesh")[0]
    url = f"/api/entries/{entry['id']}/fix"
    same = demo.post(url, json={"client_id": str(uuid4()), "amount": 15000, "name": "Ramesh"})
    assert same.json() == {"code": "nothing_changed"}
    card = demo.post(url, json={"client_id": str(uuid4()), "amount": 18050, "name": "Ramesh"}).json()
    assert card["lines"][0]["amount"] == 18050
    assert confirm(demo, card).status_code == 200
    again = demo.post(url, json={"client_id": str(uuid4()), "amount": 100, "name": "Ramesh"})
    assert again.status_code == 409


def test_a_big_amount_is_said_again_and_a_usual_one_is_not(demo: TestClient) -> None:
    [big] = say(demo, "Ramesh ko pachees hazaar ka saman udhaar diya")["cards"]
    assert "₹25,000" in big["warnings"][0] and "₹25,000" in big["say"]["text"]
    assert say(demo, "Ramesh ko nau hazaar ka saman udhaar diya")["cards"][0]["warnings"] == []
    write(demo, "Imran ko 150 ka saman udhaar diya")
    [slip] = say(demo, "150 nahi 18000")["cards"]
    assert "₹18,000" in slip["warnings"][0]
