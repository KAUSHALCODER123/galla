from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient


def say(client: TestClient, words: str, **more: Any) -> dict[str, Any]:
    response = client.post("/api/words", json={"client_id": str(uuid4()), "words": words, **more})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def only_card(client: TestClient, words: str) -> dict[str, Any]:
    [card] = say(client, words)["cards"]
    found: dict[str, Any] = card
    return found


def confirm(client: TestClient, card: dict[str, Any]) -> Any:
    return client.post(f"/api/drafts/{card['id']}/confirm", json={"version": card["version"]})


def answer(client: TestClient, card: dict[str, Any], words: str) -> dict[str, Any]:
    response = client.post(f"/api/drafts/{card['id']}/answer", json={"version": card["version"], "words": words})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def write(client: TestClient, words: str) -> dict[str, Any]:
    card = only_card(client, words)
    assert card["question"] is None, card["question"]
    response = confirm(client, card)
    assert response.status_code == 200, response.text
    return card


def balance(client: TestClient, name: str) -> int:
    """In rupees."""
    [person] = [p for p in client.get("/api/people").json() if p["name"] == name]
    return int(person["balance"]) // 100


def person_id(client: TestClient, name: str) -> str:
    return str(next(p["id"] for p in client.get("/api/people").json() if p["name"] == name))
