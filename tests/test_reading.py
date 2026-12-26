"""Apni bhasha mein padhein: a message in the shop's language, only to be read."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from galla.api.session import Services
from galla.providers.base import ProviderDown
from galla.understand.reading import language_of, same_facts

EMI = "The EMI of Rs. 4,250.00 for your loan account 50200012344821 is due on 5 January 2027. Pay at www.saral-pay.in"
HINDI = "आपके लोन खाते XX4821 की 4,250 रुपये की ईएमआई 5 जनवरी 2027 को देनी है। [link]"


@pytest.mark.parametrize("text, language", [
    (EMI, "en"), (HINDI, "hi"), ("Aapka bijli ka bill 1,950 rupaye hai", "hi"), ("तुमचे वीज बिल 1,950 रुपये आहे", "mr"),
    ("உங்கள் EMI ரூ. 4,250 due", "ta"), ("మీ బిల్లు 1,950", "te"), ("আপনার বিল 1,950", "bn"), ("ਤੁਹਾਡਾ ਬਿੱਲ", "pa"),
])
def test_the_language_of_a_message(text: str, language: str) -> None:
    assert language_of(text) == language


@pytest.mark.parametrize("text, translated, language, same", [
    ("EMI Rs. 4,250.00 due 5 January 2027", "4250 रुपये की ईएमआई 5 जनवरी 2027 को", "hi", True),
    ("EMI Rs. 4,250.00 due 5 January 2027", "ரூ. 4,250.00 EMI ஜனவரி 5, 2027 அன்று", "ta", True),
    ("Rs 640 on 26/12/2026", "২৬/১২/২০২৬ তারিখে ৬৪০ টাকা", "bn", True),
    ("Rs 1.5 lakh by Monday", "सोमवार तक 1.5 लाख रुपये", "hi", True),
    ("A charge of Rs 118 may apply on 20 December", "20শে ডিসেম্বর 118 টাকা চার্জ লাগতে পারে", "bn", True),
    ("EMI Rs. 4,250.00 due 5 January 2027", "4,520 रुपये की ईएमआई 5 जनवरी 2027 को", "hi", False),  # amount
    ("EMI Rs. 4,250.00 due 5 January 2027", "4,250 रुपये की ईएमआई 5 फरवरी 2027 को", "hi", False),  # month
    ("Rs 10 on 5 January, Rs 20 on 9 March", "9 जनवरी को 10 रुपये, 5 मार्च को 20 रुपये", "hi", False),  # days swapped
    ("Rs 640 on 05/12/2026", "12/05/2026 को 640 रुपये", "hi", False),  # day and month swapped
    ("Rs 5 lakh", "5 हज़ार रुपये", "hi", False),
    ("Rs 500 by Monday", "मंगलवार तक 500 रुपये", "hi", False),
    ("Rs 500 and Rs 500", "500 रुपये", "hi", False),  # one went missing
    ("Pay Rs 500 tomorrow", "कल 500 रुपये दें", "hi", True),
    ("Pay Rs 500 tomorrow", "आज 500 रुपये दें", "hi", False),
    ("Pay Rs 500 tomorrow", "நேற்று ரூ. 500 செலுத்தவும்", "ta", False),
    ("Pay fifty rupees", "साठ रुपये दें", "hi", False),
    ("Rupees Fifty only", "केवल साठ रुपये", "hi", False),
    ("EMI Rs 500, fee Rs 20", "ईएमआई 500 रुपये, शुल्क 20 रुपये", "hi", True),
    ("EMI Rs 500, fee Rs 20", "ईएमआई 20 रुपये, शुल्क 500 रुपये", "hi", False),  # they changed places
    ("Bill 2 January, pay by 9 March", "9 मार्च का बिल, 2 जनवरी तक दें", "hi", False),
    ("Bill 22 December 2026, Rs. 12,400", "22 दिसंबर 2026, 12,400 रुपये का बिल", "hi", True),
    ("भाडे 8,500 रुपये 1 जानेवारी 2027 पर्यंत भरा आहे", "1 जनवरी, 2027 तक ₹8,500 दें", "hi", True),
    ("Pay Rs 500 by 5. January", "5 जनवरी तक 500 रुपये दें", "hi", True),
    ("Four thousand rupees due", "चालीस हज़ार रुपये", "hi", False),  # in words, so it can't be compared
])
def test_a_changed_amount_or_date_is_noticed(text: str, translated: str, language: str, same: bool) -> None:
    assert same_facts(text, translated, language) is same


def _read(client: TestClient, text: str) -> str | None:
    response = client.post("/api/messages/translate", json={"text": text})
    assert response.status_code == 200, response.text
    found: str | None = response.json()["text"]
    return found


def test_only_the_cleaned_message_is_sent_and_nothing_is_written(
    demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []

    def translate(text: str, *_: object, **__: object) -> str:
        sent.append(text)
        return HINDI
    monkeypatch.setattr(services.provider, "translate", translate)
    before = demo.get("/api/home").json()
    assert _read(demo, EMI) == HINDI
    assert "XX4821" in sent[0] and "5020001234" not in sent[0] and "saral-pay" not in sent[0]
    assert demo.get("/api/home").json() == before  # no card waits and no entry was made


def test_a_translation_with_another_amount_is_not_shown(
    demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(services.provider, "translate", lambda *_, **__: HINDI.replace("4,250", "4,520"))
    assert _read(demo, EMI) is None


def test_an_otp_is_never_sent_to_be_translated(
    demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(services.provider, "translate", lambda *_, **__: pytest.fail("sent an OTP"))
    otp = "482913 is your OTP for Rs 9,999"
    assert _read(demo, otp) is None
    heard = demo.post("/api/messages", json={"text": otp, "client_id": str(uuid4())}).json()
    assert heard["other_language"] is False


def test_the_button_is_offered_only_for_another_language(demo: TestClient) -> None:
    def offered(text: str) -> bool:
        found: bool = demo.post("/api/messages", json={"text": text, "client_id": str(uuid4())}).json()["other_language"]
        return found
    assert offered(EMI) and not offered("Aapka bijli ka bill 1,950 rupaye hai")


def test_when_sarvam_is_down_it_says_so(demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch) -> None:
    def down(*_: object, **__: object) -> str:
        raise ProviderDown("HTTP 500")
    monkeypatch.setattr(services.provider, "translate", down)
    response = demo.post("/api/messages/translate", json={"text": EMI})
    assert response.status_code == 503 and response.json()["code"] == "translate_down"
