"""A new khata's first names, said in one go."""
from collections.abc import Callable
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from galla.understand.first_names import read_names

from .helpers import balance, confirm


@pytest.mark.parametrize("words, people", [
    ("Ramesh 2500, Sunita 2000", [("Ramesh", 2500), ("Sunita", 2000)]),
    ("Ramesh se dhai hazaar lena hai aur Sunita se do hazaar", [("Ramesh", 2500), ("Sunita", 2000)]),
    ("रमेश ढाई हज़ार, सुनीता दो हज़ार, इमरान छह सौ चालीस", [("रमेश", 2500), ("सुनीता", 2000), ("इमरान", 640)]),
    ("Gupta ji 4,500 rupaye. Raju mistri 300", [("Gupta ji", 4500), ("Raju mistri", 300)]),
    ("ரமேஷ் 2500, சுனிதா 2000", [("ரமேஷ்", 2500), ("சுனிதா", 2000)]),
    ("Ramesh, Sunita 2000", [("Ramesh Sunita", 2000)]),
    ("Ramesh do teen sau", [("Ramesh", None)]),  # unclear, so its card asks
    ("haan", []), ("500", []), ("", []),
])
def test_names_and_amounts(words: str, people: list[tuple[str, int | None]]) -> None:
    lines = read_names(words)
    assert [(x.party and x.party.text, x.amount_paise and x.amount_paise // 100) for x in lines] == people


def names(client: TestClient, words: str) -> list[dict]:  # type: ignore[type-arg]
    body = client.post("/api/first-names", json={"client_id": str(uuid4()), "words": words}).json()
    return list(body["cards"])


@pytest.fixture
def empty(visit: Callable[[], TestClient]) -> TestClient:
    client = visit()
    client.post("/api/demo", json={"language": "hi-Latn", "empty": True})
    return client


def test_each_person_gets_a_card_and_nothing_is_written_before_the_yes(empty: TestClient) -> None:
    cards = names(empty, "Ramesh 2500, Rakesh 300, Sunita 2000")
    assert [c["question"] for c in cards] == [None] * 3
    assert empty.get("/api/people").json() == []
    assert [confirm(empty, c).status_code for c in cards] == [200] * 3, "Rakesh is not asked about because of Ramesh"
    assert (balance(empty, "Ramesh"), balance(empty, "Rakesh"), balance(empty, "Sunita")) == (2500, 300, 2000)


def test_the_same_name_twice_is_one_person(empty: TestClient) -> None:
    for card in names(empty, "Ramesh 2500, Sunita 100, Ramesh 300"):
        assert confirm(empty, card).status_code == 200
    assert balance(empty, "Ramesh") == 2800


def test_no_names_says_how(empty: TestClient) -> None:
    said = empty.post("/api/first-names", json={"client_id": str(uuid4()), "words": "haan"}).json()
    assert said["cards"] == [] and "2500" in said["reply"]["text"]
