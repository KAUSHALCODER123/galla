"""Playing back what was really said. Off until the shopkeeper asks for it."""
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from galla.api.session import Services
from galla.store.db import Database

from .conftest import Clock
from .helpers import answer, balance, confirm, person_id

SOUND = b"the shopkeeper's voice"


@pytest.fixture(autouse=True)
def heard(services: Services, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    said = {"words": "Ramesh ko paanch sau ka saman udhaar diya"}
    monkeypatch.setattr(services.provider, "transcribe", lambda *_: said["words"])
    return said


def allow(client: TestClient, keep: bool = True) -> None:
    assert client.put("/api/settings/voice", json={"keep": keep}).status_code == 204


def speak(client: TestClient) -> dict[str, Any]:
    note = {"audio": ("note", SOUND, "audio/webm;codecs=opus")}
    reply = client.post("/api/voice", files=note, data={"client_id": str(uuid4())})
    assert reply.status_code == 200, reply.text
    body: dict[str, Any] = reply.json()
    return body


def last_entry(client: TestClient, name: str = "Ramesh") -> dict[str, Any]:
    page: dict[str, Any] = client.get(f"/api/people/{person_id(client, name)}").json()
    return dict(page["entries"][0])


def write(client: TestClient) -> str:
    [card] = speak(client)["cards"]
    assert confirm(client, card).status_code == 200
    return f"/api/entries/{last_entry(client)['id']}/voice"


def kept(database: Database) -> int:
    with database._pool.connection() as conn:
        row = conn.execute("SELECT count(*) AS n FROM voice_notes").fetchone()
    assert row
    return int(row["n"])


def test_nothing_is_kept_without_the_separate_permission(demo: TestClient) -> None:
    assert demo.get("/api/me").json()["keep_voice"] is False
    url = write(demo)
    assert last_entry(demo)["voice"] is False and demo.get(url).status_code == 404


def test_the_voice_is_played_back_and_can_be_deleted(demo: TestClient) -> None:
    allow(demo)
    assert demo.get("/api/me").json()["keep_voice"] is True
    url = write(demo)
    played = demo.get(url)
    assert (played.content, played.headers["content-type"]) == (SOUND, "audio/webm")
    assert played.headers["cache-control"] == "no-store" and last_entry(demo)["voice"] is True
    assert demo.delete(url).status_code == 204
    assert demo.get(url).status_code == 404 and last_entry(demo)["voice"] is False
    assert balance(demo, "Ramesh") == 3000  # the entry stays


def test_it_deletes_itself_after_30_days(demo: TestClient, database: Database, clock: Clock) -> None:
    allow(demo)
    url = write(demo)
    before = kept(database)
    clock.forward(days=29)
    assert demo.get(url).status_code == 200
    clock.forward(days=1, minutes=1)
    assert demo.get(url).status_code == 404
    demo.get("/api/me")
    assert kept(database) < before


def test_taking_the_permission_back_deletes_everything(demo: TestClient) -> None:
    allow(demo)
    url = write(demo)
    allow(demo, keep=False)
    assert demo.get(url).status_code == 404
    allow(demo)
    assert demo.get(url).status_code == 404


def test_a_card_turned_down_and_a_question_leave_no_voice(
    demo: TestClient, database: Database, heard: dict[str, str]
) -> None:
    allow(demo)
    before = kept(database)
    [card] = speak(demo)["cards"]
    assert kept(database) == before + 1
    demo.post(f"/api/drafts/{card['id']}/reject")
    assert kept(database) == before
    heard["words"] = "Ramesh ka kitna baaki hai?"
    speak(demo)
    assert kept(database) == before


def test_an_answered_card_still_has_its_voice(demo: TestClient, heard: dict[str, str]) -> None:
    allow(demo)
    heard["words"] = "Ramesh ko do teen sau ka saman udhaar diya"
    [card] = speak(demo)["cards"]
    card = answer(demo, card, "teen sau")["card"]
    assert confirm(demo, card).status_code == 200
    assert demo.get(f"/api/entries/{last_entry(demo)['id']}/voice").content == SOUND
