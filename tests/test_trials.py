from dataclasses import replace

from fastapi.testclient import TestClient

from galla.api.session import Services
from galla.store.db import Database
from galla.trials import report

from .conftest import Clock
from .helpers import balance, confirm, only_card, write

CREDIT = "Ramesh ne 500 ka saman udhaar liya"
PAYMENT = "Sunita ne 300 wapas diye"
BLANK = {"role": None, "daily": None, "feedback": None}


def start(client: TestClient, *, test: bool = True) -> None:
    response = client.post("/api/try", json={"consent": True, "test": test})
    assert response.status_code == 200
    assert response.json()["test"] is True
    client.headers["X-Galla-Trial"] = response.json()["token"]


def act(client: TestClient, task: int, action: str = "check", rupees: int | None = None, screen: str = "home") -> bool | None:
    result = client.post("/api/try/task", json={"task": task, "action": action, "screen": screen, "rupees": rupees})
    assert result.status_code == 200, result.text
    done: bool | None = result.json()["done"]
    return done


def test_explicit_consent_and_fresh_session(demo: TestClient) -> None:
    cookie = demo.cookies["galla_session"]
    for consent in (False, None, 1, "haan"):
        assert demo.post("/api/try", json={"consent": consent, "test": True}).status_code >= 400
    assert demo.post("/api/try/task", json={"task": 1, "action": "skip", "screen": "home"}).status_code == 404
    write(demo, CREDIT)
    start(demo)
    assert balance(demo, "Ramesh") == 2500
    write(demo, CREDIT)
    start(demo)
    assert balance(demo, "Ramesh") == 2500
    assert demo.cookies["galla_session"] == cookie
    demo.headers["X-Galla-Trial"] = cookie
    assert demo.get("/api/me").status_code == 401
    demo.headers["X-Galla-Trial"] = "invalid"
    assert demo.get("/api/me").status_code == 401
    del demo.headers["X-Galla-Trial"]
    assert balance(demo, "Ramesh") == 3000


def test_tasks_require_confirmation_and_current_gap(demo: TestClient) -> None:
    start(demo)
    assert demo.post("/api/try/feedback", json=BLANK).status_code == 404
    assert demo.post("/api/try/task", json={"task": 3, "action": "skip", "screen": "home"}).status_code == 404
    assert act(demo, 1) is None
    card = only_card(demo, CREDIT)
    assert act(demo, 1) is None
    assert confirm(demo, card).status_code == 200
    assert act(demo, 1) is True
    assert act(demo, 1, "skip") is True
    write(demo, PAYMENT)
    assert act(demo, 2, rupees=4000) is None
    assert act(demo, 2, rupees=3700) is True
    assert act(demo, 3) is None
    write(demo, PAYMENT)
    assert act(demo, 3) is True
    assert demo.post("/api/try/feedback", json=BLANK).is_success


def test_test_runs_never_count(demo: TestClient, database: Database, services: Services) -> None:
    with database.accounts() as accounts:
        before = accounts.trial_results()
    start(demo, test=False)  # mock server always forces test
    services.config = replace(services.config, mock_sarvam=False)
    start(demo, test=True)  # explicit test on a non-mock configuration
    for task in range(1, 4):
        assert act(demo, task, "skip") is False
    assert demo.post("/api/try/feedback", json=BLANK).is_success
    with database.accounts() as accounts:
        assert accounts.trial_results() == before
    assert report([]) == "No one has tried it yet"


def test_report_preserves_partial_runs_and_unanswered_questions(demo: TestClient, services: Services, clock: Clock) -> None:
    # Exercise the participant branch in the disposable test database, still using MockSarvam.
    services.config = replace(services.config, mock_sarvam=False)
    result = demo.post("/api/try", json={"consent": True, "test": False}).json()
    assert result["test"] is False
    demo.headers["X-Galla-Trial"] = result["token"]
    clock.forward(seconds=12)
    assert act(demo, 1, "stuck", screen="khata") is None
    assert act(demo, 1, "stuck", screen="khata") is None
    assert act(demo, 1, "stuck", screen="card") is None
    with services.db.accounts() as accounts:
        partial = accounts.trial_results()
    assert partial[-1]["done"] is None and partial[-1]["seconds"] is None
    assert partial[-1]["stuck"] == ["khata", "card"]
    assert act(demo, 1, "skip") is False
    assert act(demo, 2, rupees=4000) is True
    assert act(demo, 3, "skip") is False
    assert demo.post("/api/try/feedback", json=BLANK).is_success
    assert demo.post("/api/try/feedback", json={**BLANK, "daily": "haan"}).is_success
    with services.db.accounts() as accounts:
        rows = accounts.trial_results()[-3:]
    assert rows[0]["seconds"] >= 12
    assert rows[0]["daily"] is None
    assert [r["done"] for r in rows] == [False, True, False]
    assert "khata (1)" in report(rows)
    assert "Would use daily" not in report(rows)
