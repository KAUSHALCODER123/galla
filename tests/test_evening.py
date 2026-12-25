"""The evening call, from the shopkeeper's side."""
import pytest
from fastapi.testclient import TestClient

from .helpers import balance, only_card


class Call:
    def __init__(self, client: TestClient) -> None:
        self._client = client
        self.last = client.post("/api/calls").json()

    def says(self, words: str) -> str:
        response = self._client.post(f"/api/calls/{self.last['id']}/turn", json={"words": words})
        assert response.status_code == 200, response.text
        self.last = response.json()
        return str(self.last["say"]["text"])


def test_the_conversation_from_the_plan_document(demo: TestClient) -> None:
    call = Call(demo)
    hello = call.last["say"]["text"]
    assert "AI" in hello and "₹" not in hello and "Ramesh" not in hello
    assert "kitna cash" in call.says("Haan bolo")
    assert "₹6,000" in call.says("Chhe hazaar")
    plan = call.says("haan")
    assert "₹10,000" in plan and "₹4,000 kam" in plan and "Ramesh se ₹2,500" in plan and "Sunita se ₹2,000" in plan
    assert "₹1,000" in call.says("Ramesh ne hazaar abhi de diya, cash")
    assert balance(demo, "Ramesh") == 2500  # not written yet
    written = call.says("haan")
    assert "Ramesh ka ₹1,500 baaki" in written and "₹3,000 kam" in written
    assert balance(demo, "Ramesh") == 1500
    assert "khatam" in call.says("nahi")
    assert "Cheeni" in call.says("Cheeni khatam ho rahi hai")
    call.says("haan")
    assert call.last["ended"]
    assert [o["name"] for o in demo.get("/api/stock").json()["orders"]] == ["Cheeni"]


@pytest.mark.parametrize("words", ["hmm", "", "achha", "Ramesh ne diya"])
def test_only_a_clear_yes_writes(demo: TestClient, words: str) -> None:
    call = Call(demo)
    call.says("haan")
    call.says("pata nahi")
    call.says("Ramesh ne hazaar wapas diya")
    call.says(words)
    assert balance(demo, "Ramesh") == 2500


@pytest.mark.parametrize("words", ["baad mein", "abhi customer hai", "nahi"])
def test_a_busy_shopkeeper_is_left_alone(demo: TestClient, words: str) -> None:
    call = Call(demo)
    reply = call.says(words)
    assert call.last["ended"] and "₹" not in reply


@pytest.mark.parametrize("words", ["नहीं, बस।", "Bas", "Bas itna hi", "Aur kuch nahi", "Nahi, kuch nahi", "Nothing else, bas"])
def test_enough_moves_the_call_on(demo: TestClient, words: str) -> None:
    call = Call(demo)
    call.says("haan")
    call.says("pata nahi")
    assert "khatam" in call.says(words)
    call.says(words)
    assert call.last["ended"]


def test_a_call_that_understands_nothing_does_not_go_on_for_ever(demo: TestClient) -> None:
    call = Call(demo)
    call.says("haan")
    call.says("pata nahi")
    for _ in range(6):
        if not call.last["ended"]:
            call.says("tring tring")
    assert call.last["ended"]


def test_unfinished_cards_come_first(demo: TestClient) -> None:
    only_card(demo, "Ramesh ko do teen sau ka saman udhaar diya")
    call = Call(demo)
    assert "adhoori" in call.says("haan")
    assert "₹300" in call.says("teen sau")
    assert "kitna cash" in call.says("haan")
    assert balance(demo, "Ramesh") == 2800


def test_a_correction_in_the_middle(demo: TestClient) -> None:
    call = Call(demo)
    call.says("haan")
    call.says("pata nahi")
    call.says("Ramesh ne hazaar wapas diya")
    assert "₹1,200" in call.says("hazaar nahi barah sau")
    call.says("haan")
    assert balance(demo, "Ramesh") == 1300


def test_distress_stops_the_shop_talk(demo: TestClient) -> None:
    call = Call(demo)
    call.says("haan")
    reply = call.says("itna karza hai, main mar jaunga")
    assert "14416" in reply and "₹" not in reply and call.last["ended"]


def test_a_noisy_line_gives_up_politely(demo: TestClient) -> None:
    call = Call(demo)
    for _ in range(3):
        call.says("krrr")
    assert call.last["ended"]
