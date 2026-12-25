"""A whole day in one recording, against a fake Dictate. The live check is `python -m galla live`."""
import json
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from galla.api.session import Services
from galla.core.entries import EntryType
from galla.providers.base import ProviderDown
from galla.understand.heard import Heard, HeardEntry, Intent

from .helpers import balance, confirm
from .test_sarvam import sarvam

RAW = "Ramesh ko ₹500 ka saman udhaar diya. Sunita ne ₹300, nahi nahi, ₹200 wapas diya. Cheeni khatam ho rahi hai."
LINES = ["Ramesh ko ₹500 ka saman udhaar diya", "Sunita ne ₹200 wapas diya", "Cheeni khatam ho rahi hai"]


def send(client: TestClient, client_id: str | None = None) -> Any:
    audio = {"audio": ("day", b"sound", "audio/webm")}
    return client.post("/api/day", files=audio, data={"client_id": client_id or str(uuid4())})


@pytest.fixture
def said(services: Services, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    day: dict[str, Any] = {"lines": LINES, "raw": RAW, "calls": 0}

    def split(audio: bytes, mime: str, names: list[str], language: str | None) -> tuple[list[str], str]:
        day["calls"] += 1
        return day["lines"], day["raw"]

    monkeypatch.setattr(services.provider, "split_day", split)
    return day


def test_each_thing_is_its_own_card_and_needs_its_own_yes(demo: TestClient, said: dict[str, Any]) -> None:
    heard = send(demo).json()
    assert [c["lines"][0]["amount"] for c in heard["cards"]] == [50000, 20000, None]
    assert heard["reply"]["text"].startswith("3 card")
    assert (balance(demo, "Ramesh"), balance(demo, "Sunita")) == (2500, 2000)
    confirm(demo, heard["cards"][0])
    assert (balance(demo, "Ramesh"), balance(demo, "Sunita")) == (3000, 2000)
    assert len(demo.get("/api/home").json()["open_cards"]) == 2


def test_the_same_recording_sent_twice_is_read_once(demo: TestClient, said: dict[str, Any]) -> None:
    note = str(uuid4())
    first, second = send(demo, note).json(), send(demo, note).json()
    assert [c["id"] for c in first["cards"]] == [c["id"] for c in second["cards"]] and said["calls"] == 1


def test_an_amount_that_was_not_said_is_asked(demo: TestClient, said: dict[str, Any]) -> None:
    said["lines"] = ["Ramesh ko ₹5000 ka saman udhaar diya"]
    [card] = send(demo).json()["cards"]
    assert card["question"]["id"] == "amount" and card["lines"][0]["amount"] is None


def test_talk_between_entries_makes_no_card(
    demo: TestClient, said: dict[str, Any], services: Services, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sarvam 105B read "இன்னைக்கு கணக்கு சொல்றேன்" (now for today's accounts) as an opening balance."""
    said["lines"], said["raw"] = ["Aaj ka hisaab bolta hoon"], "Aaj ka hisaab bolta hoon"
    talk = Heard(intent=Intent.RECORD, entries=[HeardEntry(type=EntryType.OPENING_BALANCE)])
    monkeypatch.setattr(services.provider, "understand", lambda words: talk)
    assert send(demo).json()["cards"] == []


def test_money_that_was_not_understood_is_said_out_loud(
    demo: TestClient, said: dict[str, Any], services: Services, monkeypatch: pytest.MonkeyPatch,
) -> None:
    said["lines"], said["raw"] = ["Namaste", "Wahan 700 tha"], "Namaste. Wahan 700 tha."
    monkeypatch.setattr(services.provider, "understand", lambda words: Heard(intent=Intent.UNCLEAR))
    heard = send(demo).json()
    assert heard["cards"] == [] and "Wahan 700 tha" in heard["reply"]["text"] and "Namaste" not in heard["reply"]["text"]


def test_dictate_down_or_too_big(demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch) -> None:
    def down(*_: object) -> None:
        raise ProviderDown("slow")

    monkeypatch.setattr(services.provider, "split_day", down)
    assert send(demo).json() == {"code": "voice_down"}
    big = demo.post("/api/day", files={"audio": ("day", b"0" * 5_000_001, "audio/webm")}, data={"client_id": str(uuid4())})
    assert big.json() == {"code": "bad_audio"}


def test_the_recording_is_uploaded_once_and_deleted_after(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    seen: list[tuple[str, str]] = []
    paid: list[int] = []
    states = iter(["Accepted", "Running", "Completed"])

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        if request.method == "POST":
            assert b"or-IN" in request.read()  # Dictate has its own code for Odia
            return httpx.Response(202, json={"job_id": "j1", "job_state": "Accepted"})
        if request.method == "DELETE":
            return httpx.Response(204)
        result = {"text": "- one\n\n- two 5", "transcript": "one two 5", "usage": {"audio_duration_s": 300.0}}
        return httpx.Response(200, json={"job_state": next(states), "result": result})

    client = sarvam(answer, paid.append)
    assert client.split_day(b"x", "audio/webm", ["Ramesh"], "od-IN") == (["one", "two 5"], "one two 5")
    assert [m for m, _ in seen] == ["POST", "GET", "GET", "GET", "DELETE"] and sum(paid) == 300


def test_a_failed_upload_is_not_paid_for_twice() -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(503, text=json.dumps({}))

    with pytest.raises(ProviderDown):
        sarvam(answer).split_day(b"x", "audio/webm", [], None)
    assert len(seen) == 1
