"""Roz call karo: when it rings, when it leaves the shopkeeper alone, and what each call wrote."""
from datetime import date, datetime, time, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from galla.core.calls import PastCall, Schedule, next_ring
from galla.core.dates import INDIA

from .conftest import Clock
from .test_evening import Call

EVERY_DAY = frozenset(range(7))



def at(clock: str, day: int = 25) -> datetime:
    """25 December 2026 is a Friday."""
    return datetime.combine(date(2026, 12, day), time.fromisoformat(clock), INDIA)


def rings(now: datetime, *past: PastCall, days: frozenset[int] = EVERY_DAY, since: datetime | None = None) -> datetime | None:
    return next_ring(Schedule(time(21), days, since or at("08:00", 20)), past, now)


def missed(when: datetime) -> PastCall:
    return PastCall(when, answered=False, talked=False)


def talked(when: datetime) -> PastCall:
    return PastCall(when, answered=True, talked=True)


@pytest.mark.parametrize(("now", "past", "expected"), [
    ("20:00", [], at("21:00")),
    ("21:10", [], at("21:00")),  # the app was opened a little late: ring now
    ("22:30", [], at("21:00", 26)),  # too late to bother anyone
    ("21:05", [missed(at("21:01"))], at("21:21")),
    ("21:30", [missed(at("21:01")), missed(at("21:22"))], at("21:00", 26)),  # twice is enough
    ("21:05", [talked(at("21:01"))], at("21:00", 26)),
    ("21:05", [PastCall(at("21:01"), answered=True, talked=False)], at("21:00", 26)),
    ("20:30", [talked(at("20:10"))], at("21:00", 26)),  # already done this evening
    ("20:30", [PastCall(at("20:10"), answered=True, talked=False)], at("21:00")),  # only looked at the screen
    ("20:30", [talked(at("10:00"))], at("21:00")),
])
def test_the_next_ring(now: str, past: list[PastCall], expected: datetime) -> None:
    assert rings(at(now), *past) == expected


def test_only_on_the_chosen_days_and_only_when_switched_on() -> None:
    assert rings(at("20:00"), days=frozenset({0})) == at("21:00", 28)
    assert next_ring(None, [], at("20:00")) is None


def test_setting_a_time_that_has_just_gone_does_not_ring_at_once() -> None:
    assert rings(at("21:06"), since=at("21:05")) == at("21:00", 26)


def test_a_late_call_still_rings_again_after_midnight() -> None:
    late = Schedule(time(23, 50), EVERY_DAY, at("08:00", 20))
    assert next_ring(late, [missed(at("23:51"))], at("23:55")) == at("00:11", 26)


def switch(client: TestClient, mode: str, time_: str = "21:30", days: list[int] | None = None) -> dict[str, Any]:
    body = {"mode": mode, "time": time_, "days": days if days is not None else list(range(7))}
    response = client.put("/api/calls/daily", json=body)
    assert response.status_code == 200, response.text
    page: dict[str, Any] = response.json()
    return page


def rings_in(client: TestClient) -> int | None:
    found: int | None = client.get("/api/me").json()["rings_in"]
    return found


def test_it_is_off_until_asked_for_and_can_be_paused_and_stopped(demo: TestClient) -> None:
    assert demo.get("/api/calls").json()["mode"] == "off" and rings_in(demo) is None
    page = switch(demo, "on")
    assert page["next"]["day"] == "Shukravar 25 Dec" and page["next"]["at"].startswith("2026-12-25T21:30")
    assert 29 * 60 <= (rings_in(demo) or 0) <= 30 * 60
    page = switch(demo, "paused")
    assert page["next"] is None and page["time"] == "21:30" and rings_in(demo) is None
    assert switch(demo, "on", days=[0])["next"]["day"].startswith("Somvar 28")
    assert switch(demo, "off")["next"] is None


@pytest.mark.parametrize("change", [{"days": []}, {"days": [7]}, {"time": "25:00"}, {"mode": "always"}])
def test_a_schedule_that_makes_no_sense_is_refused(demo: TestClient, change: dict[str, Any]) -> None:
    assert demo.put("/api/calls/daily", json={"mode": "on", "time": "21:00", "days": [1], **change}).status_code == 422


def test_an_unanswered_ring_tries_once_more_and_shows_in_the_past_calls(demo: TestClient, clock: Clock) -> None:
    switch(demo, "on")
    assert demo.post("/api/calls/missed").status_code == 204  # too early: nothing was ringing
    assert demo.get("/api/calls").json()["past"] == []
    clock.forward(minutes=30)
    for wait in (20 * 60, 24 * 3600 - 20 * 60):
        demo.post("/api/calls/missed")
        demo.post("/api/calls/missed")  # a second tab ringing at the same time
        assert (rings_in(demo) or 0) == pytest.approx(wait, abs=60)
        clock.forward(minutes=20)
    assert [c["answered"] for c in demo.get("/api/calls").json()["past"]] == [False, False]


def test_past_calls_show_what_each_one_wrote(demo: TestClient, clock: Clock) -> None:
    demo.post("/api/calls")  # opened and left without a word
    call = Call(demo)
    call.says("haan")
    call.says("chhe hazaar")
    call.says("haan")
    call.says("Ramesh ne hazaar wapas diya cash")
    call.says("nahi")  # not in the cash just counted
    call.says("nahi")  # and not to be saved
    call.says("Imran ne do sau wapas diya cash")
    call.says("nahi")
    call.says("haan")
    [past] = demo.get("/api/calls").json()["past"]
    assert past["answered"] and past["day"] == "Shukravar 25 Dec"
    changes = [(c["title"], c["amount"]) for c in past["changes"]]
    assert len(changes) == 2 and changes[0][1] == 600000 and "Imran" in changes[1][0] and changes[1][1] == 20000


def test_a_talk_this_evening_means_no_ring_later(demo: TestClient, clock: Clock) -> None:
    switch(demo, "on")
    Call(demo).says("baad mein")
    clock.forward(minutes=5)
    assert (rings_in(demo) or 0) > 24 * 3600
    assert timedelta(seconds=rings_in(demo) or 0) < timedelta(hours=25)
