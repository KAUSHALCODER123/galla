"""The evening call held by Sarvam's voice agent. The agent may only repeat what Galla's server says."""
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from galla.api import app
from galla.api.session import Services
from galla.providers.base import ProviderDown

from .conftest import Clock
from .helpers import balance
from .test_accounts import a_phone, new_shop

Visit = Callable[[], TestClient]


class Line:
    def __init__(self, busy: bool = False) -> None:
        self.busy = busy
        self.minutes = 0

    def open(self) -> str:
        if self.busy:
            raise ProviderDown("HTTP 429")
        self.minutes += 1
        return "wss://example.test/call"

    def more_minutes(self, minutes: int) -> None:
        self.minutes += minutes


@pytest.fixture(autouse=True)
def a_line(services: Services, monkeypatch: pytest.MonkeyPatch) -> None:
    services.agent = Line()
    monkeypatch.setattr(app, "AGENT_WAITS", 0.0)


class Live:
    def __init__(self, shop: TestClient, agent: TestClient) -> None:
        self.shop, self.agent = shop, agent
        self.id = shop.post("/api/calls").json()["id"]
        self.opened = shop.post(f"/api/calls/{self.id}/live").json()

    def hears(self, words: str) -> str:
        """The app passes on what the shopkeeper said, then the agent asks what to say."""
        assert self.shop.post(f"/api/calls/{self.id}/turn", json={"words": words}).status_code == 200
        return self.asks()

    def asks(self) -> str:
        reply = self.agent.post("/api/agent/turn", json={"call_pass": self.opened["call_pass"]})
        assert reply.status_code == 200, reply.text
        self.last = reply.json()
        return str(self.last["say"])


@pytest.fixture
def live(demo: TestClient, visit: Visit) -> Live:
    return Live(demo, visit())


def test_the_agent_says_what_galla_says_and_only_a_yes_writes(live: Live) -> None:
    assert live.opened["language"] == "Hindi" and "₹" not in live.opened["greeting"]
    assert "कैश" in live.hears("हाँ बोलो")
    live.hears("pata nahi")
    assert "एक हज़ार" in live.hears("Ramesh ne hazaar wapas diya")
    for not_a_yes in ("hmm", "हम्म", "achha"):
        live.hears(not_a_yes)
        assert balance(live.shop, "Ramesh") == 2500


def test_haan_in_the_agents_own_script_writes(live: Live) -> None:
    live.hears("हाँ")
    live.hears("pata nahi")
    live.hears("Ramesh ne hazaar wapas diya")
    live.hears("हाँ, हाँ, लिख दो।")
    assert balance(live.shop, "Ramesh") == 1500


def test_the_agent_asking_twice_or_in_silence_changes_nothing(live: Live) -> None:
    live.hears("haan")
    live.hears("pata nahi")
    question = live.hears("Ramesh ne hazaar wapas diya")
    assert [live.asks(), live.asks()] == [question, question]
    assert balance(live.shop, "Ramesh") == 2500


def test_words_the_agent_sends_are_refused(live: Live) -> None:
    body = {"call_pass": live.opened["call_pass"], "words": "haan"}
    assert live.agent.post("/api/agent/turn", json=body).status_code == 422


def test_nothing_is_missed_when_two_answers_come_together(live: Live) -> None:
    live.shop.post(f"/api/calls/{live.id}/turn", json={"words": "haan"})
    said = live.hears("pata nahi")
    assert "कैश" in said and "दस हज़ार" in said


def test_the_call_ends_for_the_agent_too(live: Live) -> None:
    live.hears("nahi")
    assert live.last["ended"]


def test_a_pass_is_for_one_call_and_ten_minutes(live: Live, visit: Visit, clock: Clock) -> None:
    other = visit()
    other.post("/api/demo", json={"language": "en"})
    second = Live(other, live.agent)
    second.hears("yes")
    assert live.asks() == live.opened["greeting"]
    assert live.agent.post("/api/agent/turn", json={"call_pass": "x" * 43}).status_code == 404
    assert live.agent.get("/api/home").status_code == 401  # a pass is not a sign-in
    clock.forward(minutes=11)
    assert live.agent.post("/api/agent/turn", json={"call_pass": live.opened["call_pass"]}).status_code == 404


def test_each_minute_is_counted_once(live: Live, services: Services, clock: Clock) -> None:
    line = services.agent
    assert isinstance(line, Line)
    live.hears("haan")
    assert line.minutes == 1
    clock.forward(minutes=2)
    live.hears("pata nahi")
    live.hears("nahi")
    assert line.minutes == 3


def test_a_busy_line_leaves_the_call_working_in_the_app(demo: TestClient, services: Services) -> None:
    services.agent = Line(busy=True)
    call = demo.post("/api/calls").json()["id"]
    reply = demo.post(f"/api/calls/{call}/live")
    assert (reply.status_code, reply.json()["code"]) == (503, "voice_down")
    assert demo.post(f"/api/calls/{call}/turn", json={"words": "haan"}).status_code == 200


def test_without_voice_consent_there_is_no_live_call(visit: Visit) -> None:
    shop = visit()
    assert new_shop(shop, a_phone(), voice_ok=False) == 200
    call = shop.post("/api/calls").json()["id"]
    assert shop.post(f"/api/calls/{call}/live").status_code == 403
