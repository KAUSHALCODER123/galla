"""Bill aur message: a pasted SMS, email or statement. It may be a trick."""
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from galla.api.session import Services
from galla.understand.message import Message, Paper, PaperKind, clean, is_secret, to_card

from .helpers import balance, confirm, write

STATEMENT = """Nagrik Bank mini statement, A/c 009812345674417
24/12/2026 UPI/CR/RAMESH/ Rs 1,000.00
24/12/2026 UPI/DR/GUPTA TRADERS/ Rs 2,000.00
24/12/2026 ATM WDL Rs 3,000.00
24/12/2026 UPI/CR/VIKRAM/ Rs 350.00"""
EMI = "Dear Customer, the EMI of Rs. 4,250.00 for your Saral Finance loan account 50200012344821 is due on 31/12/2026."
FAKE = "Your electricity will be cut tonight. Pay Rs 1,950 to Suraj Bijli now at http://suraj-bijli-pay.xyz/now"


def paste(client: TestClient, text: str, client_id: str | None = None) -> dict[str, Any]:
    response = client.post("/api/messages", json={"text": text, "client_id": client_id or str(uuid4())})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


@pytest.mark.parametrize("text", [
    "482913 is your OTP for Rs 9,999", "Your one-time password is 4821", "आपका ओटीपी 4821 है", "Your one-time code is 4821",
    "আপনার ওটিপি 4821", "OTP4821 for login", "તમારો ઓટીપી 4821", "உங்கள் ஓடிபி 4821", "మీ ఓటిపి 4821",
    "4821 is your Google verification code", "Login PIN: use code: 4821", "Never share your CVV",
])
def test_an_otp_is_never_read_or_kept(demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    monkeypatch.setattr(services.provider, "read_message", lambda _: pytest.fail("sent an OTP"))
    heard = paste(demo, text)
    assert heard["cards"] == [] and "OTP" in heard["reply"]["text"] and "4821" not in heard["reply"]["text"]


def test_an_ordinary_message_is_not_taken_for_an_otp() -> None:
    assert not is_secret(EMI) and not is_secret(STATEMENT)


@pytest.mark.parametrize("text, safe, linked", [
    ("A/c 009812345674417 Rs 1,25,000.00", "A/c XX4417 Rs 1,25,000.00", False),
    ("card 5020 0012 3448 2100 due", "card XX2100 due", False),
    ("Pay at http://a-b.xyz/now today", "Pay at [link] today", True),
    ("Click www.loan-now.in", "Click [link]", True),
    ("Pay on bijli-pay.xyz/x1", "Pay on [link]", True),
    ("Rs.2000.00 on 26/12/2026", "Rs.2000.00 on 26/12/2026", False),
])
def test_links_and_full_account_numbers_are_not_sent(text: str, safe: str, linked: bool) -> None:
    assert clean(text) == (safe, linked)


def test_an_emi_becomes_a_date_to_pay_only_after_a_yes(demo: TestClient) -> None:
    [card] = paste(demo, EMI)["cards"]
    line = card["lines"][0]
    assert line["amount"] == 425000 and "Saral Finance" in line["title"]
    assert demo.get("/api/home").json()["plan"]["to_pay"] == 1000000  # not yet a part of anything


def test_a_statement_gives_one_card_for_each_known_name(demo: TestClient) -> None:
    before = balance(demo, "Ramesh")
    heard = paste(demo, STATEMENT)
    assert [c["lines"][0]["amount"] for c in heard["cards"]] == [100000, 200000]
    assert "VIKRAM" in heard["reply"]["text"] and "350" in heard["reply"]["text"]
    assert balance(demo, "Ramesh") == before
    card = heard["cards"][0]
    assert card["question"] is None and card["warnings"] == []
    assert confirm(demo, card).status_code == 200
    assert balance(demo, "Ramesh") == before - 1000


def test_money_already_in_the_khata_is_pointed_out(demo: TestClient) -> None:
    write(demo, "Ramesh ne 1000 wapas diye")
    card = paste(demo, STATEMENT)["cards"][0]
    assert any("pehle se likha hai" in w for w in card["warnings"])


def test_a_link_is_called_out_on_the_card(demo: TestClient) -> None:
    [card] = paste(demo, FAKE)["cards"]
    assert card["question"]  # it asks for the last date, but the warning comes first
    assert any("link" in w.lower() for w in card["warnings"])
    card = demo.post(f"/api/drafts/{card['id']}/answer", json={"version": card["version"], "words": "kal"}).json()["card"]
    assert card["question"] is None and any("link" in w.lower() for w in card["warnings"])


def test_a_bill_very_different_from_last_time(demo: TestClient) -> None:
    [first] = paste(demo, EMI)["cards"]
    if first["question"]:
        body = {"version": first["version"], "words": "no"}
        first = demo.post(f"/api/drafts/{first['id']}/answer", json=body).json()["card"]
    assert confirm(demo, first).status_code == 200
    [second] = paste(demo, EMI.replace("4,250", "14,250"))["cards"]
    if second["question"]:
        body = {"version": second["version"], "words": "no"}
        second = demo.post(f"/api/drafts/{second['id']}/answer", json=body).json()["card"]
    assert any("4,250" in w for w in second["warnings"])


@pytest.mark.parametrize("made_up", [{"name": "Rakesh"}, {"amount_text": "50,000"}, {"amount_text": None}])
def test_what_is_not_in_the_message_is_not_written(
    demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch, made_up: dict[str, Any]
) -> None:
    paper = Paper(kind=PaperKind.RECEIVED, name="RAMESH", amount_text="1,000.00").model_copy(update=made_up)
    monkeypatch.setattr(services.provider, "read_message", lambda _: Message(papers=[paper]))
    heard = paste(demo, STATEMENT)
    assert heard["cards"] == [] and heard["reply"]


@pytest.mark.parametrize("copied, text, paise", [
    ("ரூ. 1,840", "உங்கள் மின் கட்டணம் ரூ. 1,840. கடைசி தேதி 05/01/2027. - சூரஜ்", 184000),  # was "no money in this message"
    ("Rs. 4,250", "ಸೂರಜ್: ಸಾಲದ ಕಂತು ರೂ. 4,250 05/01/2027 ರಂದು", 425000),  # Sarvam wrote ರೂ as Rs
    ("১,৮৪০ টাকা", "সূরজ: বিদ্যুৎ বিল ১,৮৪০ টাকা।", 184000),
    ("640", "Rs 640.00 credited", 64000),
    ("250", "ரூ. 4,250", None),  # a part of another number
    ("Rs 5", "Rs 1,950 due on 5/1/2027", None),  # a part of a date
    ("Rs 4417", "A/c XX4417", None),  # an account number
])
def test_an_amount_counts_only_when_it_is_in_the_message(copied: str, text: str, paise: int | None) -> None:
    name = text.split(" ")[0].strip(":")
    paper = Paper(kind=PaperKind.UTILITY, name=name, amount_text=copied)
    read_at = datetime(2026, 12, 26, 12, tzinfo=UTC)
    card = to_card(paper, text, shop="Sharma Store", owner="Mohan", today=read_at.date(), read_at=read_at, linked=False)
    assert (getattr(card.lines[0], "amount_paise", None) if card else None) == paise


def test_sent_twice_makes_one_card_and_keeps_no_message(demo: TestClient, services: Services) -> None:
    once = str(uuid4())
    first, again = paste(demo, EMI, once), paste(demo, EMI, once)
    assert first["cards"][0]["id"] == again["cards"][0]["id"]
    assert "50200012344821" not in str(again) and "Dear Customer" not in str(again)
