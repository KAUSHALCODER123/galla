"""The door for an outside helper such as Sarvam Cowork: one address, /mcp, that speaks MCP.

It has two tools. One reads tomorrow's plan. The other turns one message into a card that waits in the app.
There is no tool that says yes, so a helper can never save an entry. The key opens one shop and no other.
"""
import json
import logging
from collections.abc import Callable, Mapping
from hashlib import sha256
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from .. import desk as desks
from ..core.plan import Ask
from ..desk import DeskError
from ..providers.base import ProviderDown
from ..say import Lang
from ..understand.message import LONGEST, is_secret
from . import show as view
from .session import KEY_START, Services, ServicesDep, Shop, visitor

NOW = "2026-07-28"  # asks for no handshake: every request stands alone
BEFORE = ("2025-11-25", "2025-06-18", "2025-03-26")  # start with "initialize"
MOST_BYTES = 60_000
VERSION_KEY = "io.modelcontextprotocol/protocolVersion"
SERVER = {"name": "galla", "version": "1.0.0"}
ABOUT = (
    "Galla keeps the khata of one small Indian shop. Use tomorrow_plan to read what is short tomorrow. Use add_message "
    "to send one bill or EMI message. It only becomes a card: the shopkeeper says yes or no to it in the Galla app. "
    "Never send OTPs or passwords, and never tell anyone that an entry was saved."
)
TOOLS: list[dict[str, Any]] = [
    {
        "name": "tomorrow_plan",
        "title": "Tomorrow's plan",
        "description": "How much money the shop is short tomorrow, and who to ask for money first. Read only.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "add_message",
        "title": "Send one message to Galla",
        "description": (
            "Send the text of ONE bill, EMI or payment message, copied exactly. Galla makes a card from it that waits in "
            "the app. Nothing is saved until the shopkeeper says yes there. Never send OTP or password messages. "
            "Sending the same text again makes no second card."
        ),
        "inputSchema": {
            "type": "object", "required": ["text"], "additionalProperties": False,
            "properties": {"text": {"type": "string", "minLength": 1, "maxLength": LONGEST}},
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
]
KEY_HEADERS = ("authorization", "x-api-key")
router = APIRouter()
log = logging.getLogger("galla.mcp")


class Refused(Exception):
    def __init__(self, code: int, why: str, status: int = 200, data: Any = None) -> None:
        super().__init__(why)
        self.code, self.why, self.status, self.data = code, why, status, data


def _words(header: str) -> list[str]:
    """What follows "Bearer". People paste it along with the key, so it may be there twice, or not at all."""
    words = header.split()
    while words and words[0].lower() == "bearer":
        words = words[1:]
    return words


def _key(headers: Mapping[str, str]) -> str | None:
    """A helper's form may send the key as "Authorization: Bearer", as "Authorization" alone or as "X-API-Key"."""
    for name in KEY_HEADERS:
        words = _words(headers.get(name, ""))
        if len(words) == 1 and words[0].startswith(KEY_START):
            return words[0]
    return None


def _how_it_came(headers: Mapping[str, str]) -> str:
    """For the log, to help someone whose key was refused. Never any part of a value."""
    seen = []
    for name in KEY_HEADERS:
        if value := headers.get(name):
            words = _words(value)
            seen.append(
                f"{name}: {len(value.split()) - len(words)} times Bearer, then {len(words)} words, "
                f"{sum(map(len, words))} letters, "
                f"{'starts' if words and words[0].startswith(KEY_START) else 'does not start'} like a Galla key"
            )
    others = [n for n in headers if n not in KEY_HEADERS and len(n) <= 30 and KEY_START.strip("_") not in n.lower()]
    return "; ".join(seen or ["no key header"]) + ". Other headers: " + " ".join(sorted(others)[:30])


def _shop(use: Services, headers: Mapping[str, str], who: str) -> Shop | None:
    row = None
    if key := _key(headers):
        with use.db.accounts() as accounts:
            row = accounts.shop_by_key(key)
    if row is None:
        use.wrong_keys.check(who)
        log.warning("key refused. %s", _how_it_came(headers))
        return None
    return Shop(row["shop_id"], row["user_id"], row["shop"], row["owner"], Lang(row["language"]), row["is_demo"], use)


def _said(text: str, *, failed: bool = False, **facts: Any) -> dict[str, Any]:
    more = {"structuredContent": facts} if facts else {}
    return {"content": [{"type": "text", "text": text}], "isError": failed, **more}


def _tomorrow_plan(shop: Shop, _: dict[str, Any]) -> dict[str, Any]:
    now = shop.services.now()
    with shop.open() as store:
        plan, usual = desks.plan(store, now), desks.usual_day(store, now)
    seen = view.plan(plan, usual, shop.lang)
    asks = [t for t in plan.tasks if isinstance(t, Ask)]
    return _said(
        " ".join([seen.say.text, *(f"{t.name}: ₹{t.amount / 100:,.2f}." for t in asks)]),
        day=plan.for_day.isoformat(), known=plan.gap is not None, short_by_paise=plan.gap, to_pay_paise=plan.to_pay,
        ask=[{"name": t.name, "amount_paise": t.amount} for t in asks],
    )


def _add_message(shop: Shop, given: dict[str, Any]) -> dict[str, Any]:
    text = given.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > LONGEST:
        raise Refused(-32602, f"text must be the message, 1 to {LONGEST} letters long")
    if is_secret(text):
        return _said("This looks like an OTP or password message. Galla did not read or keep it. Do not send these.", failed=True)
    shop.services.bills.check(f"shop {shop.id}")
    text = text.strip()
    once = f"mcp-{sha256(text.encode()).hexdigest()[:40]}"  # the same message twice is one card
    try:
        read = shop.desk().read_message(text, client_id=once, shop=shop.name, owner=shop.owner)
    except ProviderDown:
        return _said("Galla can't read messages right now. Try again later.", failed=True)
    waiting = sum(card.status == "open" for card in read.cards)
    if waiting:
        words = f"{waiting} card(s) now wait in the Galla app: {read.words}. Nothing is saved until the shopkeeper says yes."
    elif read.cards:
        words = "This message was sent before, and the shopkeeper has already answered its card. No new card was made."
    else:
        words = "Galla made no card: it found no bill, EMI or payment here for a name in this khata."
    return _said(words, cards_waiting=waiting, saved=False)


RUN: dict[str, Callable[[Shop, dict[str, Any]], dict[str, Any]]] = {
    "tomorrow_plan": _tomorrow_plan, "add_message": _add_message,
}


def _answer(shop: Shop, method: str, given: dict[str, Any]) -> dict[str, Any]:
    if method == "server/discover":
        return {"supportedVersions": [NOW, *BEFORE], "capabilities": {"tools": {}}, "instructions": ABOUT,
                "ttlMs": 3_600_000, "cacheScope": "private"}
    if method == "initialize":
        wanted = given.get("protocolVersion")
        return {"protocolVersion": wanted if wanted in BEFORE else BEFORE[0], "capabilities": {"tools": {}},
                "serverInfo": SERVER, "instructions": ABOUT}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS, "ttlMs": 3_600_000, "cacheScope": "private"}
    if method == "tools/call":
        run, arguments = RUN.get(str(given.get("name"))), given.get("arguments") or {}
        if run is None or not isinstance(arguments, dict):
            raise Refused(-32602, "unknown tool, or its arguments are not an object")
        return run(shop, arguments)
    raise Refused(-32601, "method not found", 404)


def _handle(use: Services, headers: Mapping[str, str], who: str, raw: bytes) -> Response:
    version = headers.get("mcp-protocol-version")
    try:
        shop = _shop(use, headers, who)
        if shop is None:
            return JSONResponse({"code": "wrong_key"}, 401, {"WWW-Authenticate": "Bearer"})
        use.helpers.check(str(shop.id))
    except DeskError:
        return JSONResponse({"code": "too_many"}, 429, {"Retry-After": "600"})
    ask: Any = None
    try:
        try:
            ask = json.loads(raw)
            json.dumps(ask, allow_nan=False, ensure_ascii=False).encode()  # endless numbers and broken letters
        except (ValueError, RecursionError) as error:
            ask = None
            raise Refused(-32700, "not JSON", 400) from error
        given = ask.get("params") or {} if isinstance(ask, dict) else None
        if not isinstance(given, dict) or not isinstance(method := ask.get("method"), str):
            raise Refused(-32600, "send one JSON-RPC request", 400)
        if ask.get("id") is None:
            return Response(status_code=202)  # a notification needs no answer
        if not isinstance(ask["id"], str | int):
            ask["id"] = None
            raise Refused(-32600, "id must be text or a whole number", 400)
        meta = given.get("_meta")
        inside = meta.get(VERSION_KEY) if isinstance(meta, dict) else None
        spoken = inside or version
        if NOW in (inside, version) and (
            (inside and version and inside != version)
            or headers.get("mcp-method", method) != method
            or (method == "tools/call" and headers.get("mcp-name", given.get("name")) != given.get("name"))
        ):
            raise Refused(-32020, "the headers and the request do not match", 400)
        if spoken and spoken not in (NOW, *BEFORE) and method != "initialize":
            raise Refused(-32022, "Unsupported protocol version", 400, {"supported": [NOW, *BEFORE], "requested": spoken})
        result = _answer(shop, method, given)
        if spoken == NOW:
            result = {"resultType": "complete", "_meta": {"io.modelcontextprotocol/serverInfo": SERVER}, **result}
        return JSONResponse({"jsonrpc": "2.0", "id": ask["id"], "result": result})
    except Refused as no:
        problem = {"code": no.code, "message": no.why, **({"data": no.data} if no.data else {})}
        # Older clients read an unknown method as an ordinary answer.
        status = 200 if no.status == 404 and version != NOW else no.status
        return JSONResponse({"jsonrpc": "2.0", "id": ask.get("id") if isinstance(ask, dict) else None, "error": problem}, status)
    except DeskError:
        busy = _said("Too many messages this hour. Try again later.", failed=True)
        return JSONResponse({"jsonrpc": "2.0", "id": ask["id"], "result": {"resultType": "complete", **busy}})


@router.post("/mcp", include_in_schema=False)
async def mcp(request: Request, use: ServicesDep) -> Response:
    raw = b""
    async for part in request.stream():
        raw += part
        if len(raw) > MOST_BYTES:
            return JSONResponse({"code": "too_long"}, 413)
    return await run_in_threadpool(
        _handle, use, request.headers, visitor(request), raw
    )


@router.api_route("/mcp", methods=["GET", "DELETE"], include_in_schema=False)
def no_stream() -> Response:
    """Galla keeps no session and sends nothing by itself."""
    return JSONResponse({"code": "post_only"}, 405, {"Allow": "POST"})


@router.get("/.well-known/{rest:path}", include_in_schema=False)
def no_sign_in_page(rest: str) -> Response:
    """A helper looks here for a sign-in service. There is none, only the key, so it must not get the app's page."""
    return JSONResponse({"code": "not_found"}, 404)
