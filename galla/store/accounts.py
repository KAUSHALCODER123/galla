"""Shops, sign-in and the shared spending meter: the only queries not limited to one shop."""
import hashlib
import secrets
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from psycopg import Connection
from psycopg.errors import UniqueViolation
from psycopg.rows import DictRow

SESSION_LENGTH = timedelta(days=60)
MAX_WRONG_PINS = 5
LOCKED_FOR = timedelta(minutes=15)


class PhoneTaken(Exception):
    pass


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


class Accounts:
    def __init__(self, conn: Connection[DictRow]) -> None:
        self._conn = conn

    def trial_results(self) -> list[dict[str, Any]]:
        """For the private results command only. Never expose this through a shop route."""
        return self._conn.execute(
            """SELECT t.shop_id, t.role, t.feedback, t.daily, t.finished_at, a.task, a.done, a.seconds, a.stuck
               FROM trials t JOIN trial_tasks a USING (shop_id)
               WHERE t.kind = 'participant' ORDER BY t.consented_at, t.shop_id, a.task"""
        ).fetchall()

    def create_shop(
        self, *, shop: str, owner: str, phone: str | None, pin_hash: str | None, language: str, demo: bool = False
    ) -> tuple[UUID, UUID]:
        shop_id, user_id = uuid4(), uuid4()
        self._conn.execute(
            "INSERT INTO shops (id, name, language, is_demo) VALUES (%s, %s, %s, %s)", (shop_id, shop, language, demo)
        )
        try:
            self._conn.execute(
                "INSERT INTO users (id, shop_id, name, phone_e164, pin_hash) VALUES (%s, %s, %s, %s, %s)",
                (user_id, shop_id, owner, phone, pin_hash),
            )
        except UniqueViolation as error:
            raise PhoneTaken from error
        return shop_id, user_id

    def user_by_phone(self, phone: str) -> dict[str, Any] | None:
        return self._conn.execute(
            "SELECT id, shop_id, pin_hash, wrong_pins, locked_until FROM users WHERE phone_e164 = %s FOR UPDATE",
            (phone,),
        ).fetchone()

    def wrong_pin(self, user_id: UUID, now: datetime) -> None:
        self._conn.execute(
            """UPDATE users SET
                 locked_until = CASE WHEN wrong_pins + 1 >= %(max)s THEN %(until)s ELSE locked_until END,
                 wrong_pins = CASE WHEN wrong_pins + 1 >= %(max)s THEN 0 ELSE wrong_pins + 1 END
               WHERE id = %(id)s""",
            {"max": MAX_WRONG_PINS, "until": now + LOCKED_FOR, "id": user_id},
        )

    def right_pin(self, user_id: UUID) -> None:
        self._conn.execute("UPDATE users SET wrong_pins = 0, locked_until = NULL WHERE id = %s", (user_id,))

    def start_session(self, shop_id: UUID, user_id: UUID, now: datetime) -> str:
        token = secrets.token_urlsafe(32)
        self._conn.execute("DELETE FROM sessions WHERE expires_at < %s", (now,))
        self._conn.execute(
            "INSERT INTO sessions (token_hash, shop_id, user_id, expires_at) VALUES (%s, %s, %s, %s)",
            (hash_token(token), shop_id, user_id, now + SESSION_LENGTH),
        )
        return token

    def session(self, token: str, now: datetime, *, trial: bool = False) -> dict[str, Any] | None:
        return self._conn.execute(
            """SELECT s.shop_id, s.user_id, u.name AS owner, h.name AS shop, h.language, h.is_demo
               FROM sessions s JOIN users u ON u.id = s.user_id JOIN shops h ON h.id = s.shop_id
               WHERE s.token_hash = %s AND s.expires_at > %s
               AND EXISTS (SELECT 1 FROM trials t WHERE t.shop_id = s.shop_id) = %s""",
            (hash_token(token), now, trial),
        ).fetchone()

    def call_by_pass(self, call_pass: str, since: datetime) -> dict[str, Any] | None:
        """The one call this pass was made for. The voice agent has no session, only this."""
        return self._conn.execute(
            "SELECT id, shop_id FROM calls WHERE agent_pass = %s AND started_at > %s", (hash_token(call_pass), since)
        ).fetchone()

    def shop_by_key(self, key: str) -> dict[str, Any] | None:
        """The one shop this private key opens. An outside helper has no session, only this."""
        return self._conn.execute(
            """SELECT h.id AS shop_id, u.id AS user_id, u.name AS owner, h.name AS shop, h.language, h.is_demo
               FROM shops h JOIN users u ON u.shop_id = h.id
               WHERE h.helper_key_hash = %s ORDER BY u.id LIMIT 1""",
            (hash_token(key),),
        ).fetchone()

    def shop_of(self, user_id: UUID) -> dict[str, Any]:
        row = self._conn.execute(
            """SELECT u.name AS owner, u.pin_hash, h.name AS shop, h.language, h.is_demo
               FROM users u JOIN shops h ON h.id = u.shop_id WHERE u.id = %s""",
            (user_id,),
        ).fetchone()
        assert row
        return row

    def delete_old_voice(self, now: datetime) -> None:
        """Every shop's recordings that are past their 30 days."""
        self._conn.execute("DELETE FROM voice_notes WHERE delete_after <= %s", (now,))

    def delete_old_month_pages(self, before: date) -> None:
        """Every shop's monthly PDF from an earlier day."""
        self._conn.execute("UPDATE month_runs SET pdf = NULL WHERE pdf IS NOT NULL AND shop_day < %s", (before,))

    def ping(self) -> None:
        self._conn.execute("SELECT 1")

    def end_session(self, token: str) -> None:
        self._conn.execute("DELETE FROM sessions WHERE token_hash = %s", (hash_token(token),))

    def spend(self, day: date, paise: int, limit: int) -> bool:
        """Count an API cost against today's limit. False means the limit would be crossed."""
        self._conn.execute("INSERT INTO api_spend (day, paise) VALUES (%s, 0) ON CONFLICT DO NOTHING", (day,))
        updated = self._conn.execute(
            "UPDATE api_spend SET paise = paise + %(cost)s WHERE day = %(day)s AND paise + %(cost)s <= %(limit)s",
            {"cost": paise, "day": day, "limit": limit},
        )
        return updated.rowcount == 1
