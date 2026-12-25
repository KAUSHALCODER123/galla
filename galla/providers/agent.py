"""Sarvam Voice Agents: opens a live call. The agent listens and speaks. What it says comes from Galla's server."""
import logging
from collections.abc import Callable

import httpx

from .base import ProviderDown

BASE = "https://apps.sarvam.ai/api/app-runtime"
MINUTE_PAISE = 413  # ₹3.50 with tax. The agent hangs up after 3 minutes
log = logging.getLogger("galla.agent")


class VoiceAgent:
    def __init__(self, api_key: str, org: str, workspace: str, agent: str, version: int, charge: Callable[[int], None]) -> None:
        self._charge = charge
        self._url = f"{BASE}/orgs/{org}/workspaces/{workspace}/apps/{agent}/url"
        self._version = version  # without one, Sarvam answers 404
        self._http = httpx.Client(headers={"X-API-Key": api_key}, timeout=8)

    def more_minutes(self, minutes: int) -> None:
        try:
            self._charge(minutes * MINUTE_PAISE)
        except ProviderDown:
            log.warning("live calls are over today's limit")  # this one ends by itself, and no new one starts

    def open(self) -> str:
        """An address the phone can use once, for a few minutes. The key stays here."""
        self._charge(MINUTE_PAISE)
        try:
            response = self._http.get(self._url, params={"interaction_type": "call", "version": self._version})
        except httpx.TransportError as error:
            raise ProviderDown("network") from error
        if not response.is_success:  # 429 when somebody else is on a call: the free plan has few lines
            log.warning("voice agent gave HTTP %s", response.status_code)
            raise ProviderDown(f"HTTP {response.status_code}")
        address = response.json().get("url")
        if not isinstance(address, str) or not address.startswith("wss://"):
            raise ProviderDown("no address")
        return address
