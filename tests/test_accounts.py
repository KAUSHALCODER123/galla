"""Sign-in, and the wall between shops."""
from collections.abc import Callable
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from galla.api.app import app_routes
from galla.api.session import RateLimit, Services
from galla.month import _safe_cell

from .conftest import Clock
from .helpers import confirm, only_card, person_id, say, write
from .test_bill import PHOTO, send

Visit = Callable[[], TestClient]


def new_shop(client: TestClient, phone: str, **more: object) -> int:
    body = {"shop": "Patil Kirana", "owner": "Patil", "phone": phone, "pin": "4821", "language": "hi",
            "voice_ok": True, "data_ok": True}
    return int(client.post("/api/shops", json={**body, **more}).status_code)


def a_phone() -> str:
    return f"9{uuid4().int % 10**9:09d}"


def test_set_up_and_come_back(visit: Visit) -> None:
    phone = a_phone()
    first, second = visit(), visit()
    assert new_shop(first, phone) == 200
    assert new_shop(second, phone) == 409
    assert second.post("/api/login", json={"phone": phone, "pin": "4821"}).json()["shop"] == "Patil Kirana"
    assert first.get("/api/home").json()["plan"]["tasks"] == []
    first.post("/api/logout")
    assert first.get("/api/me").status_code == 401 and second.get("/api/me").status_code == 200


def test_five_wrong_pins_lock_the_phone(visit: Visit, clock: Clock) -> None:
    phone, client = a_phone(), visit()
    new_shop(client, phone)
    codes = [client.post("/api/login", json={"phone": phone, "pin": "0000"}).status_code for _ in range(5)]
    assert codes == [401] * 5
    assert client.post("/api/login", json={"phone": phone, "pin": "4821"}).json() == {"code": "locked"}
    clock.forward(minutes=16)
    assert client.post("/api/login", json={"phone": phone, "pin": "4821"}).status_code == 200


def test_no_voice_without_permission(visit: Visit) -> None:
    client = visit()
    new_shop(client, a_phone(), voice_ok=False)
    note = {"audio": ("n.webm", b"x", "audio/webm")}
    assert client.post("/api/voice", files=note, data={"client_id": str(uuid4())}).json() == {"code": "no_voice_consent"}
    assert say(client, "hello")["reply"]


OPEN_TO_ALL = {"/api/agent/turn", "/api/shops", "/api/demo", "/api/try", "/api/login", "/api/logout", "/api/health"}


def test_every_other_route_needs_a_session(visit: Visit) -> None:
    client = visit()
    checked = 0
    for path, methods in app_routes.openapi()["paths"].items():
        if path in OPEN_TO_ALL:
            continue
        for method in methods:
            url = path
            while "{" in url:
                url = f"{url[:url.index('{')]}{uuid4()}{url[url.index('}') + 1:]}"
            assert client.request(method, url).status_code == 401, (method, path)
            checked += 1
    assert checked > 15


def test_shop_b_cannot_touch_shop_a(visit: Visit) -> None:
    a, b = visit(), visit()
    for client in (a, b):
        client.post("/api/demo", json={"language": "en"})
    write(a, "Cheeni khatam ho rahi hai")
    card = only_card(a, "Ramesh ko paanch sau ka saman udhaar diya")
    ramesh = person_id(a, "Ramesh")
    page = a.get(f"/api/people/{ramesh}").json()
    call = a.post("/api/calls").json()["id"]
    order = a.get("/api/stock").json()["orders"][0]["id"]
    [bill] = send(a).json()["cards"]
    confirm(a, bill)
    kept = f"/api/originals/{bill['id']}"
    assert a.put(kept, files={"file": ("x", PHOTO)}).status_code == 204
    assert b.put(kept, files={"file": ("x", PHOTO)}).status_code == 404
    before = a.get("/api/export").text

    version = {"version": card["version"]}
    tries = [
        ("GET", f"/api/people/{ramesh}", None),
        ("PUT", f"/api/people/{ramesh}", {"detail": "x", "dont_remind": True}),
        ("POST", f"/api/people/{ramesh}/asked", None),
        ("POST", f"/api/drafts/{card['id']}/confirm", version),
        ("POST", f"/api/drafts/{card['id']}/answer", {**version, "words": "600"}),
        ("POST", f"/api/drafts/{card['id']}/pot", {**version, "bank": True}),
        ("POST", f"/api/drafts/{card['id']}/reject", None),
        ("POST", f"/api/entries/{page['entries'][0]['id']}/reverse", None),
        ("POST", f"/api/entries/{page['entries'][0]['id']}/fix", {"client_id": str(uuid4()), "amount": 100}),
        ("GET", f"/api/entries/{page['entries'][0]['id']}/voice", None),
        ("DELETE", f"/api/entries/{page['entries'][0]['id']}/voice", None),
        ("POST", f"/api/dues/{page['dues'][0]['id']}/done", None),
        ("POST", f"/api/orders/{order}", {"status": "removed"}),
        ("PUT", f"/api/orders/{order}/quantity", {"quantity": "2"}),
        ("GET", kept, None),
        ("DELETE", kept, None),
        ("POST", f"/api/calls/{call}/turn", {"words": "haan"}),
        ("POST", f"/api/calls/{call}/live", None),
    ]
    with_id = {p for p in app_routes.openapi()["paths"] if "{" in p}
    assert len({url.replace(url.split("/")[3], "{}") for _, url, _ in tries}) == len(with_id), "add the new route to tries"
    for method, url, body in tries:
        assert b.request(method, url, json=body).status_code == 404, (method, url)
    assert a.get("/api/export").text == before
    assert a.get(f"/api/people/{ramesh}").json() == page


def test_picking_another_shops_person_by_id_fails(visit: Visit) -> None:
    a, b = visit(), visit()
    for client in (a, b):
        client.post("/api/demo", json={"language": "en"})
    card = only_card(b, "Rakesh ko sau ka saman udhaar diya")
    reply = b.post(f"/api/drafts/{card['id']}/answer", json={"version": card["version"], "words": person_id(a, "Ramesh")})
    assert reply.json()["card"]["question"] is not None


def test_erasing_a_shop_removes_it_and_nothing_else(visit: Visit) -> None:
    a, b, phone = visit(), visit(), a_phone()
    new_shop(a, phone)
    b.post("/api/demo", json={"language": "en"})
    write(a, "Bijli ka bill aath sau diya")
    kept = b.get("/api/export").text
    assert a.request("DELETE", "/api/shop", json={"pin": "0000"}).status_code == 401
    assert a.request("DELETE", "/api/shop", json={"pin": "4821"}).status_code == 204
    assert a.get("/api/me").status_code == 401
    assert a.post("/api/login", json={"phone": phone, "pin": "4821"}).status_code == 401
    assert b.get("/api/export").text == kept


def test_demo_shop_can_be_erased_after_use(demo: TestClient) -> None:
    write(demo, "Ramesh ko paanch sau ka saman udhaar diya, somvar ko dega")
    entry = demo.get(f"/api/people/{person_id(demo, 'Ramesh')}").json()["entries"][0]
    demo.post(f"/api/entries/{entry['id']}/reverse")
    demo.post("/api/calls")
    assert demo.request("DELETE", "/api/shop", json={}).status_code == 204


@pytest.mark.parametrize("cell", ["=HYPERLINK(1)", "+1", "-1", "@x"])
def test_export_cells_are_never_formulas(cell: str) -> None:
    assert _safe_cell(cell) == f"'{cell}"


def test_too_many_new_shops_from_one_place(visit: Visit, services: Services) -> None:
    services.new_shops = RateLimit(2, 60)
    codes = [visit().post("/api/demo", json={"language": "en"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_the_daily_limit_stops_spending(services: Services, clock: Clock) -> None:
    day = clock().date().replace(year=2099)
    results = []
    for _ in range(3):
        with services.db.accounts() as accounts:
            results.append(accounts.spend(day, 40, 100))
    assert results == [True, True, False]


def test_the_demo_opens_on_tomorrows_shortfall_and_a_real_shop_on_the_cash_question(visit: Visit) -> None:
    demo = visit()
    demo.post("/api/demo", json={"language": "hi-Latn"})
    plan = demo.get("/api/home").json()["plan"]
    assert (plan["in_hand"], plan["to_pay"], plan["gap"]) == (600000, 1000000, 400000)
    assert plan["todo"].startswith("Ramesh se ₹2,500") and "Sunita se ₹2,000" in plan["todo"]
    real, empty = visit(), visit()
    new_shop(real, a_phone())
    empty.post("/api/demo", json={"language": "hi-Latn", "empty": True})
    for shop in (real, empty):
        plan = shop.get("/api/home").json()["plan"]
        assert plan["in_hand"] is None and plan["gap"] is None
