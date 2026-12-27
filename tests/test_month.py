"""The monthly page from Sarvam Managed Agents. A page is shown only when every number on it is ours."""
import csv
import io
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient

from galla.api.session import Services
from galla.core.month import MonthRow, MonthTotals, month_totals, page_agrees
from galla.month import can_be_shown, khata_file, our_totals
from galla.providers.base import MonthMade, MonthRun, ProviderDown
from galla.providers.mock import MockMonthAgent, sample_page
from galla.providers.month_agent import MonthAgent

from .conftest import Clock

DEMO = {"money_in": 1_600_000, "money_out": 105_000, "left": 1_495_000, "udhaar_given": 484_000,
        "owed_to_shop": 514_000, "shop_owes": 1_800_000}
SMALL = MonthTotals(100_000, 150_050, -50_050, 20_000, 30_000, 8_000, (("A", 10_000), ("B", 20_000)), (("C", 8_000),))
SMALL_PAGE = "Money in ₹1,000 out ₹1,500.50 Left -₹500.50 Udhaar ₹200 Owe A ₹100 B ₹200 Total ₹300 Owed C ₹80 Total ₹80"


class Agent(MockMonthAgent):
    """The mock, with a way to go wrong."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[tuple[bytes, str, str]] = []
        self.forgotten: list[str] = []
        self.change: Callable[[MonthMade], MonthMade] = lambda made: made
        self.down = self.stuck = self.fails = False

    def start(self, khata: bytes, shop: str, month: str) -> MonthRun:
        if self.down:
            raise ProviderDown("HTTP 503")
        self.sent.append((khata, shop, month))
        return super().start(khata, shop, month)

    def look(self, run: MonthRun) -> MonthMade | None:
        if self.fails:
            raise ProviderDown("no page")
        made = super().look(run)
        return self.change(made) if made and not self.stuck else None

    def forget(self, run: MonthRun) -> None:
        self.forgotten.append(run.session)


@pytest.fixture
def agent(services: Services) -> Agent:
    services.month = made = Agent()
    services.months._times = 1000
    return made


def finish(client: TestClient) -> dict[str, Any]:
    assert client.post("/api/month").json()["state"] == "working"
    assert client.get("/api/month").json()["state"] == "working"
    page: dict[str, Any] = client.get("/api/month").json()
    return page


def test_the_demo_shop_gets_a_page_and_the_khata_stays_the_same(agent: Agent, demo: TestClient) -> None:
    before = demo.get("/api/export").content
    assert finish(demo) == {"state": "done", "month": "2026-12", **DEMO}
    pdf = demo.get("/api/month/page")
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
    assert agent.sent == [(before, "Sharma General Store", "2026-12")]  # the same file as the download
    assert demo.get("/api/export").content == before
    assert len(agent.forgotten) == 1  # the file is deleted at Sarvam


def other_name(t: MonthTotals) -> MonthTotals:
    (_, paise), *rest = t.who_owes_shop
    return replace(t, who_owes_shop=(("Somebody", paise), *rest))


@pytest.mark.parametrize("change", [
    lambda m: replace(m, totals=replace(m.totals, money_in=m.totals.money_in + 1)),
    lambda m: replace(m, totals=replace(m.totals, shop_owes=0)),
    lambda m: replace(m, totals=other_name(m.totals)),
    lambda m: replace(m, pdf=sample_page(replace(m.totals, left=m.totals.left + 100), "2026-12")),  # right data, wrong page
    lambda m: replace(m, pdf=sample_page(m.totals, "2026-11")),
    lambda m: replace(m, pdf=b"not a pdf"),
])
def test_one_different_number_and_no_pdf_is_shown(agent: Agent, demo: TestClient, change: Any) -> None:
    agent.change = change
    assert finish(demo) == {"state": "wrong", "month": "2026-12", **DEMO}
    assert demo.get("/api/month/page").status_code == 404


def test_when_sarvam_is_down_or_slow_the_shopkeeper_still_gets_our_totals(agent: Agent, demo: TestClient, clock: Clock) -> None:
    agent.down = True
    assert demo.post("/api/month").json() == {"code": "month_down"}
    assert demo.get("/api/month").json() is None
    agent.down, agent.fails = False, True
    demo.post("/api/month")
    assert demo.get("/api/month").json() == {"state": "down", "month": "2026-12", **DEMO}
    agent.fails, agent.stuck = False, True
    demo.post("/api/month")
    assert demo.get("/api/month").json()["state"] == "working"
    clock.forward(minutes=5)
    assert demo.get("/api/month").json()["state"] == "down"
    assert len(agent.forgotten) == 2


def test_three_runs_a_day_and_a_second_tap_is_not_a_run(agent: Agent, demo: TestClient, clock: Clock) -> None:
    demo.post("/api/month")
    demo.post("/api/month")
    assert len(agent.sent) == 1
    for _ in range(2):
        demo.get("/api/month")
        finish(demo)
    refused = demo.post("/api/month")
    assert (refused.status_code, refused.json()) == (429, {"code": "month_too_many"}) and len(agent.sent) == 3
    clock.forward(days=1)
    assert demo.get("/api/month").json() is None and demo.get("/api/month/page").status_code == 404
    assert demo.post("/api/month").status_code == 200


def test_another_shop_sees_no_page_and_an_empty_shop_sends_nothing(
    agent: Agent, demo: TestClient, visit: Callable[[], TestClient]
) -> None:
    finish(demo)
    other = visit()
    assert other.get("/api/month").status_code == 401
    other.post("/api/demo", json={"language": "hi-Latn", "empty": True})
    assert other.get("/api/month").json() is None and other.get("/api/month/page").status_code == 404
    assert other.post("/api/month").json() == {"code": "month_empty"} and len(agent.sent) == 1


def test_deleting_the_shop_deletes_an_open_run_at_sarvam(agent: Agent, demo: TestClient) -> None:
    demo.post("/api/month")
    assert demo.request("DELETE", "/api/shop", json={"pin": None}).status_code == 204
    assert len(agent.forgotten) == 1


def test_without_an_agent_there_is_no_button(services: Services, demo: TestClient) -> None:
    assert services.month is None and demo.get("/api/me").json()["month_page"] is False
    assert demo.post("/api/month").status_code == 503


def test_two_people_with_one_name_stay_two_in_the_file(agent: Agent, demo: TestClient) -> None:
    def row(party: int, detail: str | None, balance: int) -> dict[str, Any]:
        return {"shop_day": date(2026, 12, 1), "type": "credit_sale", "party_id": UUID(int=party), "name": "Ramesh",
                "detail": detail, "amount": abs(balance), "cash": 0, "bank": 0, "balance": balance, "reverses": None}

    rows = [row(1, "Gali 4", 50_000), row(2, "Gali 4", 20_000), row(3, None, -30_000)]
    names = [r["name"] for r in csv.DictReader(io.StringIO(khata_file(rows).decode("utf-8-sig")))]
    assert len(set(names)) == 3 and "Ramesh (Gali 4)" in names
    ours = our_totals(rows, "2026-12")
    assert (ours.owed_to_shop, ours.shop_owes) == (70_000, 30_000)


def test_the_real_page_from_the_live_link_passes_the_check() -> None:
    """Made by Sarvam's agent for a demo shop on 27 December 2026."""
    pdf = (Path(__file__).parents[1] / "cowork/sample/galla-hisaab-managed-agents.pdf").read_bytes()
    ours = MonthTotals(
        **DEMO, who_owes_shop=(("Imran", 64_000), ("Ramesh", 250_000), ("Sunita", 200_000)),
        whom_shop_owes=(("Gupta Traders", 800_000), ("Suresh", 1_000_000)),
    )
    assert can_be_shown(MonthMade(ours, pdf), ours, "2026-12")
    assert not can_be_shown(MonthMade(ours, pdf), ours, "2026-11")
    more = replace(ours, money_in=ours.money_in + 100)
    assert not can_be_shown(MonthMade(more, pdf), more, "2026-12")


def test_undo_transfer_and_later_months() -> None:
    rows = [
        MonthRow("2026-11", "credit_sale", "A", 100, 0, 100), MonthRow("2026-12", "credit_sale", "B", 50, 0, 50),
        MonthRow("2026-12", "credit_sale", "B", 50, 0, -50), MonthRow("2026-12", "transfer", "", 900, 0, 0),
        MonthRow("2026-12", "daily_sales", "", 70, 70, 0), MonthRow("2027-01", "daily_sales", "", 5, 5, 0),
        MonthRow("2027-01", "credit_sale", "A", 5, 0, 5),
    ]
    assert month_totals(rows, "2026-12") == MonthTotals(70, 0, 70, 100, 100, 0, (("A", 100),), ())


def test_the_page_has_our_amounts_in_our_order_and_no_others() -> None:
    assert page_agrees(SMALL_PAGE, SMALL)
    assert page_agrees(SMALL_PAGE.replace("A ₹100 B ₹200", "B ₹200 A ₹100"), SMALL)
    for bad in (SMALL_PAGE + " ₹5", SMALL_PAGE.replace("-₹500.50", "₹500.50"), SMALL_PAGE.replace("Total ₹80", "Total ■80"),
                SMALL_PAGE.replace("Total ₹300 Owed C ₹80", "Owed C ₹80 Total ₹300"), ""):
        assert not page_agrees(bad, SMALL)


# --- what we send to Sarvam and what we do with its answers ---

ANSWER = {"money_in": 10.5, "money_out": 0, "left": 10.5, "udhaar_given": 0, "owed_to_shop": 0, "shop_owes": 0,
          "who_owes_shop": [], "whom_shop_owes": []}


def sarvam(replies: dict[str, Any], seen: list[httpx.Request], charged: list[int]) -> MonthAgent:
    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        reply = replies.get(f"{request.method} {request.url.path}")
        if isinstance(reply, int):
            return httpx.Response(reply)
        return httpx.Response(200, content=reply) if isinstance(reply, bytes) else httpx.Response(200, json=reply or {})

    agent = MonthAgent("secret-key", "agent-1", charged.append)
    for name, client in (("_http", agent._api._http), ("_files", agent._api._files)):
        setattr(agent._api, name, httpx.Client(
            transport=httpx.MockTransport(answer), headers=client.headers, base_url=client.base_url))
    return agent


def test_the_file_goes_up_without_our_key() -> None:
    seen: list[httpx.Request] = []
    charged: list[int] = []
    agent = sarvam({
        "POST /v1/conversations": {"id": "s"}, "PUT /up": b"", "POST /v1/responses": {"responseId": "t"},
        "POST /v1/artifacts/upload-url": {"uploadUrl": "https://files.test/up", "artifactId": "a", "storagePath": "p"},
    }, seen, charged)
    assert agent.start(b"khata", "Shop", "2026-12") == MonthRun("s", "t")
    upload = next(r for r in seen if r.method == "PUT")
    assert upload.content == b"khata" and "authorization" not in upload.headers
    assert all(r.headers["authorization"] == "Bearer secret-key" for r in seen if r is not upload)
    assert charged == [100]


def test_a_finished_run_a_failed_run_and_a_bad_moment() -> None:
    turn, usage = "/v1/conversations/s/responses/t", {"inputTokens": 900_000, "cachedInputTokens": 0, "outputTokens": 0}
    done: dict[str, Any] = {
        f"GET {turn}/status": {"status": "completed"},
        f"GET {turn}": {"status": "completed", "structuredOutput": ANSWER, "usage": usage},
        "GET /v1/conversations/s/artifacts": {"data": [
            {"originalName": "galla-khata.csv", "artifactId": "x"}, {"originalName": "galla-hisaab.pdf", "artifactId": "y"}]},
        "GET /v1/conversations/s/artifacts/y/download-url": {"url": "https://files.test/pdf"}, "GET /pdf": b"%PDF",
    }
    charged: list[int] = []
    run = MonthRun("s", "t")
    made = sarvam(done, [], charged).look(run)
    assert made and made.pdf == b"%PDF" and made.totals.money_in == 1050
    assert charged == [1387]  # a dear run is counted in full
    assert sarvam({f"GET {turn}/status": {"status": "in_progress"}}, [], []).look(run) is None
    assert sarvam({f"GET {turn}/status": 503}, [], []).look(run) is None  # not the end of the run
    with pytest.raises(ProviderDown):
        sarvam({**done, f"GET {turn}": {"status": "failed", "structuredOutput": None, "usage": usage}}, [], []).look(run)
    with pytest.raises(ProviderDown):
        sarvam({**done, "GET /v1/conversations/s/artifacts": {"data": []}}, [], []).look(run)
