"""Our side of the Sarvam calls, against a fake server. `python -m galla live` runs the real ones."""
import json
import threading
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from galla.core.entries import EntryType
from galla.providers.base import ProviderDown
from galla.providers.sarvam import Sarvam

Handler = Callable[[httpx.Request], httpx.Response]


def sarvam(handler: Handler, charge: Callable[[int], None] = lambda paise: None) -> Sarvam:
    client = Sarvam("test-key", charge)
    client._http = httpx.Client(base_url="https://test", headers=client._http.headers, transport=httpx.MockTransport(handler))
    return client


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("time.sleep", lambda seconds: None)


def chat(content: str) -> Handler:
    return lambda request: httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_a_short_reply_is_filled_in() -> None:
    reply = {"intent": "record", "entries": [{"type": "expense", "amount_text": "800", "amount_rupees": 800}]}
    [entry] = sarvam(chat(json.dumps(reply))).understand("bijli 800").entries
    assert (entry.type, entry.money_pot, entry.due_text) == (EntryType.EXPENSE, "unknown", None)


def test_the_goods_named_in_an_entry_do_not_spoil_the_reply() -> None:
    entry = {"type": "credit_sale", "party_text": "Kavita", "amount_text": "120", "amount_rupees": 120, "item_text": "doodh"}
    reply = {"intent": "record", "entries": [entry]}
    assert sarvam(chat(json.dumps(reply))).understand("Kavita 120 ka doodh le gayi").entries[0].item_text == "doodh"


@pytest.mark.parametrize("content", [
    "", "{", "[]", '{"intent":"record","entries":[{"type":"gift"}]}', '{"intent":"record","x":1}',
])
def test_a_reply_we_cannot_read_is_never_guessed_at(content: str) -> None:
    with pytest.raises(ProviderDown):
        sarvam(chat(content)).understand("x")


@pytest.mark.parametrize("trouble", ["slow", "down", "busy", "unreadable"])
def test_the_backup_model_reads_when_sarvam_105b_cannot(trouble: str) -> None:
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        model = json.loads(request.read())["model"]
        asked.append(model)
        if model != "sarvam-105b":
            return chat(json.dumps({"intent": "confirm"}))(request)
        if trouble == "slow":
            raise httpx.ReadTimeout("slow", request=request)
        return chat("{")(request) if trouble == "unreadable" else httpx.Response({"down": 503, "busy": 429}[trouble])

    assert sarvam(answer).understand("haan").intent == "confirm"
    assert asked == ["sarvam-105b", "gemma4"]


@pytest.mark.parametrize("status, calls", [(429, 3), (503, 3), (402, 1), (403, 1), (400, 1)])
def test_only_passing_problems_are_retried(status: int, calls: int) -> None:
    seen = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, text="test-key")

    with pytest.raises(ProviderDown) as problem:
        sarvam(answer).movements(["x"])
    assert len(seen) == calls and "test-key" not in str(problem.value)


def test_over_the_daily_limit_nothing_is_sent() -> None:
    def limit(paise: int) -> None:
        raise ProviderDown("daily limit")

    def never(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a call was made")

    client = sarvam(never, limit)
    calls: list[Callable[[], object]] = [
        lambda: client.transcribe(b"x", "audio/wav", [], None), lambda: client.understand("x"),
        lambda: client.movements(["x"]), lambda: client.entry_types(["x"]), lambda: client.speak("x", "hi-IN"),
    ]
    for call in calls:
        with pytest.raises(ProviderDown, match="daily limit"):
            call()


def test_prism_answers_we_do_not_know_are_dropped() -> None:
    answers = {"s0": {"choice": "goods_went_out", "probabilities": {"goods_went_out": 0.9}}, "s1": {"choice": "surprise"}}
    client = sarvam(lambda request: httpx.Response(200, json={"answers": answers}))
    assert client.movements(["a", "b"]) == [("goods_went_out", 0.9), None]


def test_prism_may_choose_only_between_seven_entry_types() -> None:
    asked = list[dict[str, Any]]()

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(json.loads(request.content))
        return httpx.Response(200, json={"answers": {
            "s0": {"choice": "expense", "probabilities": {"expense": 0.97}},
            "s1": {"choice": "loan_taken", "probabilities": {"loan_taken": 0.99}}}})

    assert sarvam(answer).entry_types(["a", "b"]) == [("expense", 0.97), None]
    assert set(asked[0]["questions"]["s0"]["criteria"]) == {
        "credit_sale", "payment_received", "supplier_paid", "loan_repaid", "customer_return", "supplier_return", "expense"}


def test_bulbul_reads_the_whole_sentence_in_the_shops_language() -> None:
    asked: list[dict[str, str]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(json.loads(request.content))
        return httpx.Response(200, json={"audios": ["c291bmQ="]})

    assert sarvam(answer).speak("Ramesh ne ₹500 diye.", "ta-IN") == b"sound"
    assert asked[0]["text"] == "Ramesh ne ₹500 diye."
    assert (asked[0]["language_code"], asked[0]["model"]) == ("ta-IN", "bulbul:v4-flash")


def test_a_slow_answer_is_asked_for_once_more_and_the_first_one_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("galla.providers.sarvam.HURRY", 0.05)
    stuck, asked, cost = threading.Event(), list[int](), list[int]()

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(1)
        if len(asked) == 1:
            stuck.wait(5)
        return httpx.Response(200, json={"transcript": "haan"})

    try:
        assert sarvam(answer, cost.append).transcribe(b"x", "audio/wav", [], None) == "haan"
        assert not stuck.is_set() and len(asked) == 2 and cost == [25, 25]  # both are counted
    finally:
        stuck.set()


def test_a_slow_reading_is_asked_for_once_more_from_the_same_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("galla.providers.sarvam.HURRY", 0.05)
    stuck, models = threading.Event(), list[str]()

    def answer(request: httpx.Request) -> httpx.Response:
        models.append(json.loads(request.content)["model"])
        if len(models) == 1:
            stuck.wait(5)
        return chat('{"intent": "record", "entries": []}')(request)

    try:
        assert sarvam(answer).understand("x").entries == [] and models == ["sarvam-105b", "sarvam-105b"]
    finally:
        stuck.set()


def test_a_second_recording_is_not_sent_over_the_daily_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("galla.providers.sarvam.HURRY", 0.01)
    asked, cost = list[int](), list[int]()

    def limit(paise: int) -> None:
        cost.append(paise)
        if len(cost) > 1:
            raise ProviderDown("daily limit")

    def slow(request: httpx.Request) -> httpx.Response:
        asked.append(1)
        threading.Event().wait(0.1)
        return httpx.Response(200, json={"transcript": "haan"})

    assert sarvam(slow, limit).transcribe(b"x", "audio/wav", [], None) == "haan"
    assert len(asked) == 1
