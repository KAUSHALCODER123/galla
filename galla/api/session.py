"""Who is asking. Every shop route gets its shop from the session cookie and from nowhere else."""
import threading
from collections import OrderedDict, defaultdict, deque
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from ipaddress import ip_address, ip_network
from time import monotonic
from typing import Annotated
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends, Request, Response

from ..config import Config
from ..desk import Desk, DeskError
from ..month import MonthDesk
from ..providers.base import LiveLine, MonthMaker, Provider
from ..say import Lang
from ..store.db import Database
from ..store.shop import ShopStore

COOKIE = "galla_session"
KEY_START = "galla_"  # of the private key for an outside helper
_hasher = PasswordHasher()


def utc_now() -> datetime:
    return datetime.now(UTC)


class RateLimit:
    """At most `times` in `seconds` for each visitor. Kept in memory: Galla runs as one server."""

    def __init__(self, times: int, seconds: float) -> None:
        self._times, self._seconds = times, seconds
        self._seen: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, who: str) -> None:
        now = monotonic()
        with self._lock:
            for name in [n for n, seen in self._seen.items() if not seen or now - seen[-1] > self._seconds]:
                del self._seen[name]
            seen = self._seen[who]
            while seen and now - seen[0] > self._seconds:
                seen.popleft()
            if len(seen) >= self._times:
                raise DeskError("too_many")
            seen.append(now)


class Voices:
    """The last sentences in Sarvam's voice. One that is still being made is waited for, not made and paid for twice."""

    def __init__(self, provider: Provider) -> None:
        self._provider, self._lock = provider, threading.Lock()
        self._made: OrderedDict[tuple[str, str], Future[bytes | None]] = OrderedDict()
        self._makers = ThreadPoolExecutor(8, thread_name_prefix="voice")

    def ask(self, speech: str, language: str) -> Future[bytes | None]:
        key = (speech, language)
        with self._lock:
            made = self._made.get(key)
            if made is None or (made.done() and made.exception()):
                made = self._made[key] = self._makers.submit(self._provider.speak, speech, language)
            self._made.move_to_end(key)
            if len(self._made) > 256:
                self._made.popitem(last=False)
        return made


@dataclass(eq=False)
class Services:
    config: Config
    db: Database
    provider: Provider
    now: Callable[[], datetime] = utc_now
    agent: LiveLine | None = None  # without it, the evening check runs in the app
    month: MonthMaker | None = None  # without it, Settings shows only the guide for Cowork
    new_shops: RateLimit = field(default_factory=lambda: RateLimit(20, 3600))
    bills: RateLimit = field(default_factory=lambda: RateLimit(20, 3600))
    reading: RateLimit = field(default_factory=lambda: RateLimit(20, 3600))
    helpers: RateLimit = field(default_factory=lambda: RateLimit(60, 3600))  # for each shop's helper
    wrong_keys: RateLimit = field(default_factory=lambda: RateLimit(30, 3600))
    months: RateLimit = field(default_factory=lambda: RateLimit(6, 3600))
    voice: RateLimit = field(default_factory=lambda: RateLimit(30, 60))

    def __post_init__(self) -> None:
        self.voices = Voices(self.provider)


def hash_pin(pin: str) -> str:
    return _hasher.hash(pin)


def pin_matches(pin_hash: str | None, pin: str) -> bool:
    try:
        return bool(pin_hash) and _hasher.verify(pin_hash or "", pin)
    except VerifyMismatchError:
        return False


@dataclass(frozen=True)
class Shop:
    """The signed-in shop and everything a route may do with it."""

    id: UUID
    user_id: UUID
    name: str
    owner: str
    lang: Lang
    is_demo: bool
    services: Services

    def open(self) -> AbstractContextManager[ShopStore]:
        return self.services.db.shop(self.id)

    def desk(self) -> Desk:
        return Desk(self.open, self.services.provider, self.user_id, self.services.now)


    def month(self) -> MonthDesk | None:
        use = self.services
        return MonthDesk(self.open, use.month, use.now) if use.month else None


def services(request: Request) -> Services:
    found: Services = request.app.state.services
    return found


ServicesDep = Annotated[Services, Depends(services)]


def signed_in(request: Request, use: ServicesDep, galla_session: Annotated[str | None, Cookie()] = None) -> Shop:
    row = None
    # A trial uses an in-memory session in this tab, never the regular shop cookie.
    trial = request.headers.get("X-Galla-Trial")
    token = trial if trial is not None else galla_session
    if token:
        with use.db.accounts() as accounts:
            row = accounts.session(token, use.now(), trial=trial is not None)
    if row is None:
        raise DeskError("signed_out")
    return Shop(row["shop_id"], row["user_id"], row["shop"], row["owner"], Lang(row["language"]), row["is_demo"], use)


ShopDep = Annotated[Shop, Depends(signed_in)]


def visitor(request: Request) -> str:
    """One phone's address. A phone on IPv6 can use any address in its own /64, so count those as one."""
    host = request.client.host if request.client else "unknown"
    try:
        address = ip_address(host)
    except ValueError:
        return host
    return str(ip_network((address, 64), strict=False)) if address.version == 6 else host


def set_session(response: Response, use: Services, shop_id: UUID, user_id: UUID) -> None:
    with use.db.accounts() as accounts:
        token = accounts.start_session(shop_id, user_id, use.now())
    response.set_cookie(
        COOKIE, token, max_age=60 * 24 * 3600, httponly=True, samesite="lax", secure=use.config.secure_cookies
    )
