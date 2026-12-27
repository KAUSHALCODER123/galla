"""Sarvam Managed Agents: runs our Cowork agent "Galla hisaab" from Galla itself.

`python -m galla month-agent` creates and deploys the agent once from cowork/agent.md. The app only uses it.
"""
import hashlib
import logging
from collections.abc import Callable
from decimal import Decimal
from typing import Any
from uuid import uuid4

import httpx
from pydantic import BaseModel

from ..core.month import MonthTotals
from .base import MonthMade, MonthRun, ProviderDown

BASE = "https://chat.sarvamclaw.sarvam.ai"
NAME, FILE, PAGE = "galla-hisaab", "galla-khata.csv", "galla-hisaab.pdf"
MODEL = "deepseekv4.1-flash-1017"  # Managed Agents' default. On 27 Dec 2026 sarvam-105b got 1 page of 4 right, this one 4 of 4
MOST_TOKENS = 400_000  # in one run, counted by Sarvam
RUN_PAISE = 100  # counted at the start. A run cost about ₹0.70 with tax, and what goes over is counted at the end
# Paise for a million tokens, with 18% tax: new, read from Sarvam's cache, written.
PRICES = (1652, 30, 6490)
LONGEST_PAGE = 5_000_000
log = logging.getLogger("galla.month")

# cowork/agent.md is written for a person in Cowork. This is what changes when Galla's server asks.
FROM_GALLA = f"""
This time Galla's server is asking, and nobody is there to answer a question. The message has the shop name and the
month, and {FILE} is attached. Do it in these three steps, with no others. Don't open a skill, make a plan or look for fonts.

1. Write and run one Python script. It finds the file under /scratch/input, reads it with csv.DictReader (encoding
   utf-8-sig), does all the maths above with Decimal, and prints the totals and the two lists as JSON. The same script fills in
   this page and saves it with weasyprint.HTML(string=page).write_pdf("/scratch/output/{PAGE}"). weasyprint and the
   fonts are installed. Use html.escape on the shop name and on every name.

<html><head><meta charset="utf-8"><style>
@page {{ size: A4; margin: 2cm }}
body {{ font-family: "Noto Sans", sans-serif; font-size: 11pt; color: #222 }}
h1 {{ font-size: 20pt; margin: 0 }} h2 {{ font-size: 13pt; margin: 18pt 0 4pt; border-bottom: 1pt solid #222 }}
table {{ width: 100%; border-collapse: collapse }} td {{ padding: 3pt 0 }} td + td {{ text-align: right }}
.total {{ font-weight: bold; border-top: 1pt solid #999 }} footer {{ margin-top: 24pt; font-size: 9pt }}
</style></head><body><h1>SHOP NAME</h1><p>Monthly summary, December 2026</p>
<table><tr><td>Money in</td><td>AMOUNT</td></tr><tr><td>Money out</td><td>AMOUNT</td></tr>
<tr><td>Left</td><td>AMOUNT</td></tr><tr><td>Udhaar given</td><td>AMOUNT</td></tr></table>
<h2>Who owes the shop</h2><table>one row for each name whose total is above zero, then
<tr class="total"><td>Total</td><td>AMOUNT</td></tr></table>
<h2>Whom the shop owes</h2><table>one row for each name whose total is below zero, then
<tr class="total"><td>Total</td><td>AMOUNT</td></tr></table>
<footer>the sentence from step 9 above</footer></body></html>

   An AMOUNT is ₹ and the number with Indian commas, like ₹1,25,000 or ₹99.50. Leave out .00. Only Left can have a minus,
   like -₹500. What the shop owes is written without a minus. The page must fit on one A4 sheet: with more than 25 names,
   use a smaller font-size.
2. If the script failed, fix it and run it again. Then share {PAGE} and no other file.
3. Answer with the numbers the script printed. What the shop owes is a plus number here too. Copy each name letter for
   letter from the file.
"""
_PEOPLE = {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["name", "rupees"],
    "properties": {"name": {"type": "string"}, "rupees": {"type": "number", "minimum": 0}},
}}
_TOTALS = ("money_in", "money_out", "left", "udhaar_given", "owed_to_shop", "shop_owes")
SETTINGS: dict[str, Any] = {
    "version": 1,
    "model": MODEL,
    "reasoning": "low",
    "temperature": 0,
    "limits": {"max_turns": 25, "max_tool_calls_per_turn": 25, "max_tokens_per_turn": MOST_TOKENS},
    # No connectors, no web and nobody to ask. Only code on the one file.
    "builtin_tools": {"sandbox": True, "web_search": False, "code_mode": False, "todo": False, "schedules": False,
                      "clarify": False, "subagents": False},
    "output_schema": {
        "type": "object", "additionalProperties": False, "required": [*_TOTALS, "who_owes_shop", "whom_shop_owes"],
        "properties": {
            **{name: {"type": "number", "description": "In rupees"} for name in _TOTALS},
            "who_owes_shop": _PEOPLE, "whom_shop_owes": _PEOPLE,
        },
    },
}


class _Owes(BaseModel):
    name: str
    rupees: Decimal


class _Answer(BaseModel):
    money_in: Decimal
    money_out: Decimal
    left: Decimal
    udhaar_given: Decimal
    owed_to_shop: Decimal
    shop_owes: Decimal
    who_owes_shop: list[_Owes]
    whom_shop_owes: list[_Owes]

    def totals(self) -> MonthTotals:
        def people(owes: list[_Owes]) -> tuple[tuple[str, int], ...]:
            return tuple(sorted((one.name, _paise(one.rupees)) for one in owes))

        return MonthTotals(
            _paise(self.money_in), _paise(self.money_out), _paise(self.left), _paise(self.udhaar_given),
            _paise(self.owed_to_shop), _paise(self.shop_owes), people(self.who_owes_shop), people(self.whom_shop_owes),
        )


def _paise(rupees: Decimal) -> int:
    return round(rupees * 100)


class _TryAgain(ProviderDown):
    """This one request failed. The run at Sarvam may still be fine."""


class _Api:
    def __init__(self, api_key: str) -> None:
        self._http = httpx.Client(
            base_url=BASE, headers={"Authorization": f"Bearer {api_key}", "X-Panja-Origin": "managed_agents"}, timeout=20
        )
        self._files = httpx.Client(timeout=30, follow_redirects=True)  # signed addresses: our key must not go there

    def ask(self, method: str, path: str, body: dict[str, Any] | None = None, fine: tuple[int, ...] = ()) -> dict[str, Any]:
        try:
            response = self._http.request(method, path, json=body, headers={"Idempotency-Key": str(uuid4())} if body else {})
        except httpx.TransportError as error:
            raise _TryAgain("network") from error
        if not response.is_success and response.status_code not in fine:
            log.warning("managed agents gave HTTP %s", response.status_code)
            raise _TryAgain(f"HTTP {response.status_code}")
        return dict(response.json()) if response.content else {}

    def put_file(self, url: str, data: bytes) -> None:
        self._signed("PUT", url, content=data, headers={"Content-Type": "text/csv"})

    def get_file(self, url: str) -> bytes:
        return self._signed("GET", url).content

    def _signed(self, method: str, url: str, **more: Any) -> httpx.Response:
        try:
            return self._files.request(method, url, **more).raise_for_status()
        except httpx.HTTPError as error:
            raise _TryAgain("file") from error


def deploy(api_key: str, instructions: str) -> str:
    """Make the agent, or bring the one we have up to date. Returns its id, for MONTH_AGENT_ID."""
    api = _Api(api_key)
    text = instructions.strip() + "\n" + FROM_GALLA
    found = [agent for agent in api.ask("GET", "/v2/agents")["data"] if agent["name"] == NAME]
    if found:
        agent = str(found[0]["id"])
        api.ask("PUT", f"/v1/agents/{agent}/instructions", {"data": text})
        api.ask("PATCH", f"/v1/agents/{agent}/settings", SETTINGS)
    else:
        agent = str(api.ask("POST", "/v2/agents", {"name": NAME, "instructions": text, "settings": SETTINGS})["id"])
    api.ask("POST", f"/v2/agents/{agent}/versions", {"note": "From cowork/agent.md"}, fine=(409,))  # 409: nothing changed
    api.ask("POST", f"/v2/agents/{agent}/deploy", {})
    return agent


class MonthAgent:
    def __init__(self, api_key: str, agent: str, charge: Callable[[int], None]) -> None:
        self._api, self._agent, self._charge = _Api(api_key), agent, charge

    def start(self, khata: bytes, shop: str, month: str) -> MonthRun:
        self._charge(RUN_PAISE)
        try:
            session = str(self._api.ask("POST", "/v1/conversations", {"agentId": self._agent})["id"])
            about = {"conversationId": session, "filename": FILE, "mimeType": "text/csv", "sizeBytes": len(khata)}
            link = self._api.ask("POST", "/v1/artifacts/upload-url", about)
            file = {"artifactId": link["artifactId"], "filename": FILE}
            self._api.put_file(link["uploadUrl"], khata)
            self._api.ask("POST", "/v1/artifacts/commit", {
                **about, **file, "storagePath": link["storagePath"], "sha256Hex": hashlib.sha256(khata).hexdigest(),
            })
            turn = self._api.ask("POST", "/v1/responses", {
                "id": session, "agentId": self._agent, "stream": False,
                "message": {"id": str(uuid4()), "role": "user", "parts": [
                    {"type": "text", "text": f"Shop name: {shop}\nMonth: {month}"},
                    {"type": "file", "mediaType": "text/csv", "filename": FILE, "url": f"artifact://{link['artifactId']}",
                     "providerMetadata": {"custom": file}},
                ]},
            })
            return MonthRun(session, str(turn["responseId"]))
        except (KeyError, TypeError) as error:
            raise ProviderDown("unreadable reply") from error

    def look(self, run: MonthRun) -> MonthMade | None:
        path = f"/v1/conversations/{run.session}"
        try:
            if self._api.ask("GET", f"{path}/responses/{run.turn}/status")["status"] == "in_progress":
                return None
            reply = self._api.ask("GET", f"{path}/responses/{run.turn}")
            files = self._api.ask("GET", f"{path}/artifacts")["data"]
            page = next((f for f in files if f["originalName"] == PAGE), None)
            if reply["status"] == "completed" and reply["structuredOutput"] and page:
                pdf = self._api.get_file(self._api.ask("GET", f"{path}/artifacts/{page['artifactId']}/download-url")["url"])
            else:
                pdf = None
            self._count(reply["usage"])
            if pdf is None or len(pdf) > LONGEST_PAGE:
                raise ProviderDown(f"no page, {reply['status']}, {reply.get('outputSkipped')}")
            return MonthMade(_Answer.model_validate(reply["structuredOutput"]).totals(), pdf)
        except _TryAgain:
            return None  # the next look asks again, until the run is too old
        except (KeyError, TypeError, ValueError) as error:
            raise ProviderDown("unreadable reply") from error

    def _count(self, usage: dict[str, int]) -> None:
        cached = usage["cachedInputTokens"]
        tokens = (usage["inputTokens"] - cached, cached, usage["outputTokens"])
        paise = sum(n * price for n, price in zip(tokens, PRICES, strict=True)) // 1_000_000 + 1
        log.info("a monthly page took %s tokens, about %s paise", sum(tokens), paise)
        if paise > RUN_PAISE:
            try:
                self._charge(paise - RUN_PAISE)
            except ProviderDown:
                log.warning("monthly pages are over today's limit")  # this one is paid for, and no new one starts

    def forget(self, run: MonthRun) -> None:
        """Deletes the khata file, the page and the talk at Sarvam."""
        self._api.ask("DELETE", f"/v1/conversations/{run.session}", fine=(404,))
