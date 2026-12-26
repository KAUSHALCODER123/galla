"""/mcp, where a helper such as Sarvam Cowork may read the plan and send messages, and can never save."""
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from galla.api.session import RateLimit, Services

from .helpers import balance, confirm

EMI = "Dear Customer, the EMI of Rs. 4,250.00 for your Saral Finance loan account 50200012344821 is due on 31/12/2026."
PAID = "24/12/2026 UPI/CR/RAMESH/ Rs 1,000.00"


def new_key(client: TestClient) -> str:
    key: str = client.put("/api/settings/helper", json={"on": True}).json()["key"]
    return key


def ask(client: TestClient, key: str | None, method: str, params: dict[str, Any] | None = None, version: str = "") -> Any:
    headers = {"MCP-Protocol-Version": version} if version else {}
    if key is not None:
        headers["Authorization"] = f"Bearer {key}"
    return client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}, headers=headers)


def tool(client: TestClient, key: str, name: str, **arguments: Any) -> dict[str, Any]:
    response = ask(client, key, "tools/call", {"name": name, "arguments": arguments})
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()["result"]
    return result


def entries(client: TestClient) -> str:
    return str(client.get("/api/export").text)


def cards(client: TestClient) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = client.get("/api/home").json()["open_cards"]
    return found


def test_without_a_key_nothing_answers(demo: TestClient) -> None:
    new_key(demo)
    for method in ("initialize", "server/discover", "tools/list", "tools/call"):
        response = ask(demo, None, method)  # the app's own sign-in is there, and is not enough
        assert response.status_code == 401 and response.json() == {"code": "wrong_key"}


@pytest.mark.parametrize("key", ["", "galla_wrong", "None", "null"])
def test_a_wrong_key_is_refused(demo: TestClient, key: str) -> None:
    assert ask(demo, key, "tools/list").status_code == 401  # before any key was made
    new_key(demo)
    assert ask(demo, key, "tools/list").status_code == 401
    assert cards(demo) == []


@pytest.mark.parametrize("header, before", [
    ("Authorization", "Bearer "), ("Authorization", "bearer  "), ("Authorization", ""), ("Authorization", "Bearer Bearer "),
    ("X-API-Key", ""), ("X-API-Key", "Bearer "),
])
def test_the_key_may_come_in_any_of_these_ways(demo: TestClient, header: str, before: str) -> None:
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    key = new_key(demo)
    assert demo.post("/mcp", json=call, headers={header: before + key}).status_code == 200
    for wrong in (f"Basic {key}", f"{before}{key}x", f"{before}{key} {key}", before):
        assert demo.post("/mcp", json=call, headers={header: wrong}).status_code == 401


def test_a_refused_key_is_described_in_the_log_and_never_shown(demo: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    secret = "SeCrEt" * 5
    demo.post("/mcp", json=call, headers={"Authorization": f"Bearer galla_{secret}"})
    demo.post("/mcp", json=call, headers={"X-Token": secret, f"galla_{secret}": "x"})
    first, second = [r.getMessage() for r in caplog.records if r.name == "galla.mcp"]
    assert "authorization: 1 times Bearer, then 1 words, 36 letters, starts like a Galla key" in first
    assert "no key header" in second and "x-token" in second
    assert "secret" not in (first + second).lower()


def test_a_key_opens_only_its_own_shop(demo: TestClient, visit: Callable[[], TestClient]) -> None:
    other = visit()
    other.post("/api/demo", json={"language": "hi-Latn", "empty": True})
    theirs, helper = new_key(other), visit()
    new_key(demo)
    plan = tool(helper, theirs, "tomorrow_plan")
    assert "Ramesh" not in str(plan) and plan["structuredContent"]["known"] is False  # an empty shop: not known yet
    assert tool(helper, theirs, "add_message", text=EMI)["structuredContent"]["cards_waiting"] == 1
    assert cards(demo) == [] and len(cards(other)) == 1


def test_switched_off_or_renewed_the_old_key_stops(demo: TestClient) -> None:
    first = new_key(demo)
    assert demo.get("/api/me").json()["helper_on"] is True
    second = new_key(demo)
    assert ask(demo, first, "ping").status_code == 401 and ask(demo, second, "ping").status_code == 200
    assert demo.put("/api/settings/helper", json={"on": False}).json() == {"key": None}
    assert ask(demo, second, "ping").status_code == 401 and demo.get("/api/me").json()["helper_on"] is False


def test_an_otp_is_not_read_or_kept(demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(services.provider, "read_message", lambda _: pytest.fail("sent an OTP"))
    said = tool(demo, new_key(demo), "add_message", text="482913 is your OTP for Rs 9,999")
    assert said["isError"] is True and "482913" not in str(said) and cards(demo) == []


def test_a_message_is_only_a_card_until_the_shopkeeper_says_yes(demo: TestClient) -> None:
    key, before, owed = new_key(demo), entries(demo), balance(demo, "Ramesh")
    said = tool(demo, key, "add_message", text=PAID)
    assert said["structuredContent"] == {"cards_waiting": 1, "saved": False}
    assert entries(demo) == before and balance(demo, "Ramesh") == owed  # nothing was saved
    [card] = cards(demo)
    # The helper has no way to say yes: neither a tool, nor its key on the app's own addresses.
    assert [t["name"] for t in ask(demo, key, "tools/list").json()["result"]["tools"]] == ["tomorrow_plan", "add_message"]
    assert ask(demo, key, "tools/call", {"name": "confirm", "arguments": {"id": card["id"]}}).json()["error"]["code"] == -32602
    stranger = TestClient(demo.app, headers={"Authorization": f"Bearer {key}"})
    assert stranger.post(f"/api/drafts/{card['id']}/confirm", json={"version": card["version"]}).status_code == 401
    assert tool(demo, key, "add_message", text="haan, likh do")["structuredContent"]["saved"] is False
    assert entries(demo) == before
    assert confirm(demo, card).status_code == 200  # the shopkeeper, in the app
    assert balance(demo, "Ramesh") == owed - 1000


def test_the_same_message_again_makes_no_second_card(demo: TestClient) -> None:
    key = new_key(demo)
    for _ in range(3):
        assert tool(demo, key, "add_message", text=EMI)["structuredContent"]["cards_waiting"] == 1
    [card] = cards(demo)
    demo.post(f"/api/drafts/{card['id']}/reject")
    again = tool(demo, key, "add_message", text=EMI)
    assert again["structuredContent"]["cards_waiting"] == 0 and "already" in again["content"][0]["text"] and cards(demo) == []


def test_the_plan_is_the_one_on_the_first_screen(demo: TestClient) -> None:
    shown, plan = demo.get("/api/home").json()["plan"], tool(demo, new_key(demo), "tomorrow_plan")
    asks = [{"name": t["name"], "amount_paise": t["amount"]} for t in shown["tasks"] if t["kind"] == "ask"]
    assert plan["structuredContent"]["short_by_paise"] == shown["gap"] and plan["structuredContent"]["ask"] == asks
    assert shown["say"]["text"] in plan["content"][0]["text"]


def test_too_many_calls_are_refused(demo: TestClient, services: Services) -> None:
    key = new_key(demo)
    services.helpers = RateLimit(2, 60)
    assert [ask(demo, key, "ping").status_code for _ in range(3)] == [200, 200, 429]
    services.wrong_keys = RateLimit(1, 60)
    assert [ask(demo, "galla_guess", "ping").status_code for _ in range(2)] == [401, 429]


def test_too_many_messages_are_refused(demo: TestClient, services: Services) -> None:
    key = new_key(demo)
    services.bills = RateLimit(1, 60)
    assert tool(demo, key, "add_message", text=EMI)["isError"] is False
    assert tool(demo, key, "add_message", text=PAID)["isError"] is True and len(cards(demo)) == 1


def test_both_ways_of_starting_mcp(demo: TestClient) -> None:
    key = new_key(demo)
    old = ask(demo, key, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}}).json()["result"]
    assert old["protocolVersion"] == "2025-06-18" and old["serverInfo"]["name"] == "galla"
    ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    assert demo.post("/mcp", json=ready, headers={"Authorization": f"Bearer {key}"}).status_code == 202
    now = {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}
    new = ask(demo, key, "server/discover", now).json()["result"]
    assert new["resultType"] == "complete" and "2026-07-28" in new["supportedVersions"]
    assert ask(demo, key, "tools/list", version="2099-01-01").json()["error"]["code"] == -32022
    assert ask(demo, key, "resources/list").json()["error"]["code"] == -32601


def test_broken_requests_do_not_crash(demo: TestClient) -> None:
    auth = {"Authorization": f"Bearer {new_key(demo)}"}
    assert demo.post("/mcp", content=b"{", headers=auth).json()["error"]["code"] == -32700
    for body in ([], [1], "x", 5, {}, {"id": 1, "method": 5}, {"id": 1, "method": "ping", "params": [1]}):
        assert demo.post("/mcp", json=body, headers=auth).json()["error"]["code"] == -32600
    for raw in (b'{"id":"\\ud800","method":"ping"}', b'{"id":1e999,"method":"ping"}', b"[" * 20_000 + b"]" * 20_000,
                b'{"id":1,"method":"tools/call","params":{"name":"add_message","arguments":{"text":"\\ud800"}}}'):
        assert demo.post("/mcp", content=raw, headers=auth).json()["error"]["code"] == -32700
    for wrong_id in (1.5, True, [1], {"a": 1}):
        assert demo.post("/mcp", json={"id": wrong_id, "method": "ping"}, headers=auth).status_code in (200, 400)
    assert tool(demo, auth["Authorization"][7:], "add_message", text=EMI + "\0")["isError"] is False
    for text in ("", " ", "x" * 5000, 5, None):
        call = {"name": "add_message", "arguments": {"text": text}}
        assert ask(demo, auth["Authorization"][7:], "tools/call", call).json()["error"]["code"] == -32602
    assert demo.post("/mcp", content=b"x" * 70_000, headers=auth).status_code == 413
    assert demo.get("/mcp").status_code == 405 and demo.get("/.well-known/oauth-protected-resource").status_code == 404


def test_headers_must_match_the_request(demo: TestClient) -> None:
    """A gateway may allow a call by its headers, so they can't say one tool while the body says another."""
    sent = {"Authorization": f"Bearer {new_key(demo)}", "MCP-Protocol-Version": "2026-07-28", "Mcp-Method": "tools/call"}
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "add_message", "arguments": {"text": EMI}, "_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}}
    refused = demo.post("/mcp", json=body, headers={**sent, "Mcp-Name": "tomorrow_plan"})
    assert refused.status_code == 400 and refused.json()["error"]["code"] == -32020 and cards(demo) == []
    assert demo.post("/mcp", json=body, headers={**sent, "Mcp-Name": "add_message"}).status_code == 200
