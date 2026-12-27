"""All SQL for one shop. The shop_id is fixed when the store is opened, so no caller can pass another."""
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any
from uuid import UUID, uuid4

from psycopg import Connection
from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from ..core.calls import PastCall
from ..core.entries import Effect, EntryType
from ..core.plan import CashCount, Due

type Row = dict[str, Any]


@dataclass(frozen=True)
class NewEntry:
    type: EntryType
    amount: int
    effect: Effect
    party_id: UUID | None
    happened_at: datetime
    shop_day: date


@dataclass(frozen=True)
class Counted:
    id: UUID
    cash: int
    at: datetime
    day: date


class ShopStore:
    def __init__(self, conn: Connection[DictRow], shop_id: UUID) -> None:
        self._conn = conn
        self.shop_id = shop_id

    def _all(self, sql: Any, **values: Any) -> list[Row]:
        return self._conn.execute(sql, {"shop": self.shop_id, **values}).fetchall()

    def _one(self, sql: Any, **values: Any) -> Row | None:
        return self._conn.execute(sql, {"shop": self.shop_id, **values}).fetchone()

    def _run(self, sql: Any, **values: Any) -> int:
        return self._conn.execute(sql, {"shop": self.shop_id, **values}).rowcount

    def begin_trial(self, kind: str, version: str, now: datetime) -> None:
        self._run(
            """INSERT INTO trials (shop_id, kind, consent_version, consented_at)
               VALUES (%(shop)s, %(kind)s, %(version)s, %(now)s)""",
            kind=kind, version=version, now=now,
        )
        self.start_task(1, now)

    def start_task(self, task: int, now: datetime) -> None:
        self._run(
            "INSERT INTO trial_tasks (shop_id, task, started_at) VALUES (%(shop)s, %(task)s, %(now)s)",
            task=task, now=now,
        )

    def trial_task(self, task: int) -> Row | None:
        return self._one(
            "SELECT started_at, done FROM trial_tasks WHERE shop_id = %(shop)s AND task = %(task)s FOR UPDATE",
            task=task,
        )

    def stuck_on(self, task: int, screen: str) -> None:
        self._run(
            """UPDATE trial_tasks SET stuck = array_append(stuck, %(screen)s)
               WHERE shop_id = %(shop)s AND task = %(task)s AND NOT (%(screen)s = ANY(stuck))""",
            task=task, screen=screen,
        )

    def trial_entry(self, task: int, name: str, kind: EntryType, amount: int) -> bool:
        return self._one(
            """SELECT e.id FROM entries e JOIN parties p ON p.shop_id = e.shop_id AND p.id = e.party_id
               JOIN trial_tasks t ON t.shop_id = e.shop_id AND t.task = %(task)s
               WHERE e.shop_id = %(shop)s AND e.created_at >= t.entry_cutoff AND p.name = %(name)s
               AND e.type = %(kind)s AND e.amount_paise = %(amount)s AND e.reverses_entry_id IS NULL
               AND NOT EXISTS (SELECT 1 FROM entries r WHERE r.shop_id = e.shop_id AND r.reverses_entry_id = e.id)""",
            task=task, name=name, kind=kind.value, amount=amount,
        ) is not None

    def finish_task(self, task: int, done: bool, seconds: int) -> None:
        self._run(
            """UPDATE trial_tasks SET done = %(done)s, seconds = %(seconds)s
               WHERE shop_id = %(shop)s AND task = %(task)s""",
            task=task, done=done, seconds=seconds,
        )

    def finish_trial(self, role: str | None, feedback: str | None, daily: str | None, now: datetime) -> None:
        self._run(
            """UPDATE trials SET role = %(role)s, feedback = %(feedback)s, daily = %(daily)s, finished_at = %(now)s
               WHERE shop_id = %(shop)s AND finished_at IS NULL""",
            role=role, feedback=feedback, daily=daily, now=now,
        )

    # --- shop ---

    def lock(self) -> None:
        """Writes to one shop wait for each other, so a balance can't change halfway through a save."""
        self._one("SELECT id FROM shops WHERE id = %(shop)s FOR UPDATE")

    def settings(self) -> Row:
        row = self._one("SELECT name, language, keep_aside_paise, is_demo FROM shops WHERE id = %(shop)s")
        assert row
        return row

    def change_settings(self, *, language: str, keep_aside: int) -> None:
        self._run(
            "UPDATE shops SET language = %(lang)s, keep_aside_paise = %(keep)s WHERE id = %(shop)s",
            lang=language, keep=keep_aside,
        )

    def add_consent(self, user_id: UUID, kind: str, version: str) -> None:
        self._run(
            """INSERT INTO consents (id, shop_id, user_id, kind, text_version)
               VALUES (%(id)s, %(shop)s, %(user)s, %(kind)s, %(v)s)""",
            id=uuid4(), user=user_id, kind=kind, v=version,
        )

    def has_consent(self, kind: str) -> bool:
        return self._one(
            "SELECT 1 AS yes FROM consents WHERE shop_id = %(shop)s AND kind = %(kind)s AND withdrawn_at IS NULL LIMIT 1",
            kind=kind,
        ) is not None

    def withdraw_consent(self, kind: str, now: datetime) -> None:
        self._run(
            "UPDATE consents SET withdrawn_at = %(now)s WHERE shop_id = %(shop)s AND kind = %(kind)s AND withdrawn_at IS NULL",
            kind=kind, now=now,
        )

    def erase(self) -> None:
        """Delete everything about this shop. The only path that may delete entries."""
        self._one("SELECT set_config('galla.erase_shop', %(id)s, true)", id=str(self.shop_id))
        for table in (
            "month_runs", "tips_put_away", "calls", "unanswered_questions", "order_items",
            "stock_events", "items", "cash_counts", "asks", "dues", "voice_notes", "originals",
        ):
            self._run(f"DELETE FROM {table} WHERE shop_id = %(shop)s")
        self._run("DELETE FROM entries WHERE shop_id = %(shop)s AND reverses_entry_id IS NOT NULL")
        for table in ("entries", "drafts", "utterances", "parties", "consents", "sessions", "users"):
            self._run(f"DELETE FROM {table} WHERE shop_id = %(shop)s")
        self._run("DELETE FROM shops WHERE id = %(shop)s")

    # --- an outside helper ---

    def set_helper_key(self, key_hash: bytes | None) -> None:
        """A new key ends the old one. None switches the helper off."""
        self._run("UPDATE shops SET helper_key_hash = %(key)s WHERE id = %(shop)s", key=key_hash)

    def has_helper_key(self) -> bool:
        return self._one("SELECT 1 AS yes FROM shops WHERE id = %(shop)s AND helper_key_hash IS NOT NULL") is not None

    # --- people ---

    def people(self) -> list[Row]:
        return self._all(
            """SELECT p.id, p.name, p.detail, p.roles, p.dont_remind, p.dont_remind_until,
                      COALESCE(sum(e.balance_change_paise), 0)::bigint AS balance
               FROM parties p LEFT JOIN entries e ON e.shop_id = p.shop_id AND e.party_id = p.id
               WHERE p.shop_id = %(shop)s GROUP BY p.id ORDER BY lower(p.name), p.id"""
        )

    def person(self, party_id: UUID) -> Row | None:
        return next((p for p in self.people() if p["id"] == party_id), None)

    def add_person(self, name: str, detail: str | None = None) -> UUID:
        party_id = uuid4()
        self._run(
            "INSERT INTO parties (id, shop_id, name, detail) VALUES (%(id)s, %(shop)s, %(name)s, %(detail)s)",
            id=party_id, name=name, detail=detail,
        )
        return party_id

    def add_role(self, party_id: UUID, role: str) -> None:
        self._run(
            """UPDATE parties SET roles = array_append(roles, %(role)s)
               WHERE shop_id = %(shop)s AND id = %(id)s AND NOT %(role)s = ANY (roles)""",
            id=party_id, role=role,
        )

    def change_person(self, party_id: UUID, *, detail: str | None, dont_remind: bool, until: date | None) -> bool:
        return self._run(
            """UPDATE parties SET detail = %(detail)s, dont_remind = %(quiet)s, dont_remind_until = %(until)s
               WHERE shop_id = %(shop)s AND id = %(id)s""",
            id=party_id, detail=detail, quiet=dont_remind, until=until if dont_remind else None,
        ) == 1

    def recent_names(self) -> list[str]:
        """Hints for speech recognition. One-word items are left out: with "Oats" in the list, "diaper" was heard as Oats."""
        rows = self._all(
            """SELECT p.name, max(e.created_at) AS last FROM parties p
               LEFT JOIN entries e ON e.shop_id = p.shop_id AND e.party_id = p.id
               WHERE p.shop_id = %(shop)s GROUP BY p.id ORDER BY last DESC NULLS LAST LIMIT 40"""
        )
        items = self._all("SELECT name FROM items WHERE shop_id = %(shop)s AND name LIKE '%% %%' ORDER BY name LIMIT 5")
        return [r["name"] for r in (*rows, *items)]

    def payment_facts(self) -> dict[UUID, Row]:
        """Per person: since when they have owed, and when they last paid."""
        rows = self._all(
            """WITH running AS (
                 SELECT party_id, shop_day, type, balance_change_paise AS change,
                        row_number() OVER w AS n, sum(balance_change_paise) OVER w AS balance,
                        reverses_entry_id IS NOT NULL
                          OR EXISTS (SELECT 1 FROM entries r WHERE r.shop_id = e.shop_id AND r.reverses_entry_id = e.id) AS undone
                 FROM entries e WHERE shop_id = %(shop)s AND party_id IS NOT NULL
                 WINDOW w AS (PARTITION BY party_id ORDER BY happened_at, created_at, id)
               ), cleared AS (
                 SELECT party_id, max(n) FILTER (WHERE balance <= 0) AS n FROM running GROUP BY party_id
               )
               SELECT r.party_id,
                      min(r.shop_day) FILTER (WHERE r.n > COALESCE(c.n, 0) AND r.change > 0) AS owed_since,
                      max(r.shop_day) FILTER (WHERE r.type = 'payment_received' AND NOT r.undone) AS last_paid
               FROM running r JOIN cleared c USING (party_id) GROUP BY r.party_id"""
        )
        return {r["party_id"]: r for r in rows}

    def mark_asked(self, party_id: UUID, day: date) -> None:
        self._run(
            """INSERT INTO asks (id, shop_id, party_id, asked_on) VALUES (%(id)s, %(shop)s, %(party)s, %(day)s)
               ON CONFLICT DO NOTHING""",
            id=uuid4(), party=party_id, day=day,
        )

    def last_asked(self) -> dict[UUID, date]:
        rows = self._all("SELECT party_id, max(asked_on) AS day FROM asks WHERE shop_id = %(shop)s GROUP BY party_id")
        return {r["party_id"]: r["day"] for r in rows}

    # --- words and drafts ---

    def utterance(self, client_id: str) -> Row | None:
        return self._one(
            "SELECT id, words FROM utterances WHERE shop_id = %(shop)s AND client_id = %(client)s", client=client_id
        )

    def add_utterance(self, client_id: str, channel: str, spoken_at: datetime, words: str, output: str) -> UUID | None:
        """None when the same note was saved a moment ago by another request."""
        utterance_id = uuid4()
        added = self._run(
            """INSERT INTO utterances (id, shop_id, client_id, channel, spoken_at, words, model_output)
               VALUES (%(id)s, %(shop)s, %(client)s, %(channel)s, %(at)s, %(words)s, %(out)s)
               ON CONFLICT (shop_id, client_id) DO NOTHING""",
            id=utterance_id, client=client_id, channel=channel, at=spoken_at, words=words, out=Jsonb(json.loads(output)),
        )
        return utterance_id if added else None

    # --- the shopkeeper's own voice ---

    def keep_voice(self, client_id: str, mime: str, audio: bytes, delete_after: datetime) -> None:
        self._run(
            """INSERT INTO voice_notes (utterance_id, shop_id, mime, audio, delete_after)
               SELECT id, shop_id, %(mime)s, %(audio)s, %(until)s FROM utterances
               WHERE shop_id = %(shop)s AND client_id = %(client)s ON CONFLICT DO NOTHING""",
            client=client_id, mime=mime, audio=audio, until=delete_after,
        )

    _OF_ENTRY = """v.utterance_id = d.utterance_id AND d.shop_id = v.shop_id
                         AND e.shop_id = d.shop_id AND e.draft_id = d.id AND e.id = %(entry)s"""

    def voice(self, entry_id: UUID, now: datetime) -> Row | None:
        return self._one(
            f"""SELECT v.mime, v.audio FROM voice_notes v, drafts d, entries e
                WHERE v.shop_id = %(shop)s AND {self._OF_ENTRY} AND v.delete_after > %(now)s""",
            entry=entry_id, now=now,
        )

    def delete_voice(self, entry_id: UUID) -> bool:
        return self._run(
            f"DELETE FROM voice_notes v USING drafts d, entries e WHERE v.shop_id = %(shop)s AND {self._OF_ENTRY}", entry=entry_id
        ) == 1

    def delete_voice_of_rejected(self, draft_id: UUID) -> None:
        """One recording can make several cards, so it goes when all of them were turned down."""
        self._run(
            """DELETE FROM voice_notes v USING drafts d
               WHERE v.shop_id = %(shop)s AND d.shop_id = v.shop_id AND d.id = %(id)s AND v.utterance_id = d.utterance_id
                 AND NOT EXISTS (SELECT 1 FROM drafts o WHERE o.shop_id = d.shop_id AND o.utterance_id = d.utterance_id
                                 AND o.status <> 'rejected')""",
            id=draft_id,
        )

    def delete_all_voice(self) -> None:
        self._run("DELETE FROM voice_notes WHERE shop_id = %(shop)s")

    def add_draft(self, utterance_id: UUID, position: int, payload: str) -> UUID:
        draft_id = uuid4()
        self._run(
            """INSERT INTO drafts (id, shop_id, utterance_id, position, payload)
               VALUES (%(id)s, %(shop)s, %(utterance)s, %(position)s, %(payload)s)""",
            id=draft_id, utterance=utterance_id, position=position, payload=Jsonb(json.loads(payload)),
        )
        return draft_id

    _DRAFT = """SELECT d.id, d.utterance_id, d.payload, d.status, d.version, u.words
                FROM drafts d JOIN utterances u ON u.shop_id = d.shop_id AND u.id = d.utterance_id
                WHERE d.shop_id = %(shop)s"""

    def draft(self, draft_id: UUID, *, lock: bool = False) -> Row | None:
        return self._one(f"{self._DRAFT} AND d.id = %(id)s{' FOR UPDATE OF d' if lock else ''}", id=draft_id)

    def drafts_of(self, utterance_id: UUID) -> list[Row]:
        return self._all(f"{self._DRAFT} AND d.utterance_id = %(id)s ORDER BY d.position", id=utterance_id)

    def open_drafts(self) -> list[Row]:
        return self._all(f"{self._DRAFT} AND d.status = 'open' ORDER BY d.created_at, d.position LIMIT 50")

    def save_draft(self, draft_id: UUID, payload: str) -> None:
        self._run(
            "UPDATE drafts SET payload = %(payload)s, version = version + 1 WHERE shop_id = %(shop)s AND id = %(id)s",
            id=draft_id, payload=Jsonb(json.loads(payload)),
        )

    def close_draft(self, draft_id: UUID, status: str) -> None:
        self._run("UPDATE drafts SET status = %(status)s WHERE shop_id = %(shop)s AND id = %(id)s", id=draft_id, status=status)

    def close_fixes_of(self, entry_ids: Sequence[UUID]) -> None:
        """A card that would fix these entries has nothing left to fix."""
        self._run(
            """UPDATE drafts SET status = 'rejected' WHERE shop_id = %(shop)s AND status = 'open'
                 AND jsonb_exists_any(payload -> 'replaces', %(ids)s::text[])""",
            ids=[str(i) for i in entry_ids],
        )

    def bill_saved(self, issuer: str, number: str) -> bool:
        """Was this bill already written, and not undone since?"""
        return self._one(
            """SELECT 1 AS yes FROM drafts d WHERE shop_id = %(shop)s AND status = 'confirmed'
                 AND payload -> 'bill' ->> 'issuer' = %(issuer)s AND payload -> 'bill' ->> 'number' = %(number)s
                 AND NOT EXISTS (SELECT 1 FROM entries e JOIN entries r ON r.shop_id = e.shop_id AND r.reverses_entry_id = e.id
                                 WHERE e.shop_id = d.shop_id AND e.draft_id = d.id) LIMIT 1""",
            issuer=issuer, number=number,
        ) is not None

    def last_bill(self, issuer: str) -> int | None:
        """What the last saved bill or due from this sender came to. Money that moved is not a bill."""
        row = self._one(
            """SELECT (payload -> 'lines' -> 0 ->> 'amount_paise')::bigint AS paise FROM drafts
               WHERE shop_id = %(shop)s AND status = 'confirmed' AND payload -> 'bill' ->> 'issuer' = %(issuer)s
                 AND COALESCE(payload -> 'lines' -> 0 ->> 'type', '') NOT IN ('payment_received', 'supplier_paid', 'loan_repaid')
               ORDER BY created_at DESC LIMIT 1""",
            issuer=issuer,
        )
        return row["paise"] if row else None

    # --- a bill's own photo or PDF ---

    def keep_original(self, draft_id: UUID, mime: str, file: bytes, at: datetime, most: int) -> str | None:
        """Only for a bill that was written down. Returns why not, or None when it is kept."""
        self.lock()
        bill = self._one(
            """SELECT 1 AS yes FROM drafts d JOIN utterances u ON u.shop_id = d.shop_id AND u.id = d.utterance_id
               WHERE d.shop_id = %(shop)s AND d.id = %(id)s AND d.status = 'confirmed' AND u.channel = 'bill'""",
            id=draft_id,
        )
        if bill is None:
            return "not_found"
        kept = self._one("SELECT count(*) AS n FROM originals WHERE shop_id = %(shop)s")
        if kept and kept["n"] >= most:
            return "too_many_kept"
        self._run(
            """INSERT INTO originals (draft_id, shop_id, mime, file, kept_at)
               VALUES (%(id)s, %(shop)s, %(mime)s, %(file)s, %(at)s)
               ON CONFLICT DO NOTHING""",
            id=draft_id, mime=mime, file=file, at=at,
        )
        return None

    def originals(self) -> list[Row]:
        return self._all(
            """SELECT o.draft_id AS id, o.mime, o.kept_at, u.words FROM originals o
               JOIN drafts d ON d.shop_id = o.shop_id AND d.id = o.draft_id
               JOIN utterances u ON u.shop_id = d.shop_id AND u.id = d.utterance_id
               WHERE o.shop_id = %(shop)s ORDER BY o.kept_at DESC"""
        )

    def original(self, draft_id: UUID) -> Row | None:
        return self._one("SELECT mime, file FROM originals WHERE shop_id = %(shop)s AND draft_id = %(id)s", id=draft_id)

    def delete_original(self, draft_id: UUID) -> bool:
        return self._run("DELETE FROM originals WHERE shop_id = %(shop)s AND draft_id = %(id)s", id=draft_id) == 1

    # --- entries ---

    def add_entry(
        self, entry: NewEntry, *, user_id: UUID, via: str, draft_id: UUID | None = None, line_no: int = 1,
        reverses: UUID | None = None,
    ) -> UUID:
        entry_id = uuid4()
        self._run(
            """INSERT INTO entries (id, shop_id, draft_id, line_no, type, party_id, amount_paise, cash_change_paise,
                 bank_change_paise, balance_change_paise, happened_at, shop_day, reverses_entry_id, confirmed_by, confirmed_via)
               VALUES (%(id)s, %(shop)s, %(draft)s, %(line)s, %(type)s, %(party)s, %(amount)s, %(cash)s, %(bank)s,
                 %(balance)s, %(at)s, %(day)s, %(reverses)s, %(user)s, %(via)s)""",
            id=entry_id, draft=draft_id, line=line_no, type=entry.type.value, party=entry.party_id, amount=entry.amount,
            cash=entry.effect.cash, bank=entry.effect.bank, balance=entry.effect.balance, at=entry.happened_at,
            day=entry.shop_day, reverses=reverses, user=user_id, via=via,
        )
        return entry_id

    _ENTRY = """SELECT e.id, e.draft_id, e.type, e.party_id, p.name, p.detail,
                  e.amount_paise AS amount, e.cash_change_paise AS cash, e.bank_change_paise AS bank,
                  e.balance_change_paise AS balance, e.happened_at, e.shop_day,
                  e.reverses_entry_id AS reverses, r.id AS reversed_by, e.created_at,
                  EXISTS (SELECT 1 FROM drafts d JOIN voice_notes v ON v.shop_id = d.shop_id AND v.utterance_id = d.utterance_id
                          WHERE d.shop_id = e.shop_id AND d.id = e.draft_id) AS voice,
                  w.type AS was_type, w.amount_paise AS was_amount, wp.name AS was_name
                FROM entries e LEFT JOIN parties p ON p.shop_id = e.shop_id AND p.id = e.party_id
                LEFT JOIN entries r ON r.shop_id = e.shop_id AND r.reverses_entry_id = e.id
                LEFT JOIN drafts f ON f.shop_id = e.shop_id AND f.id = e.draft_id AND e.reverses_entry_id IS NULL
                LEFT JOIN entries w ON w.shop_id = e.shop_id AND w.id = (f.payload -> 'replaces' ->> (e.line_no - 1))::uuid
                LEFT JOIN parties wp ON wp.shop_id = w.shop_id AND wp.id = w.party_id
                WHERE e.shop_id = %(shop)s"""

    def entry(self, entry_id: UUID) -> Row | None:
        return self._one(f"{self._ENTRY} AND e.id = %(id)s", id=entry_id)

    def entries_of_draft(self, draft_id: UUID) -> list[Row]:
        return self._all(f"{self._ENTRY} AND e.draft_id = %(id)s AND e.reverses_entry_id IS NULL ORDER BY e.line_no", id=draft_id)

    def entries(self, party_id: UUID | None = None, limit: int = 200) -> list[Row]:
        return self._all(
            f"""{self._ENTRY} AND (%(party)s::uuid IS NULL OR e.party_id = %(party)s)
                ORDER BY e.happened_at DESC, e.created_at DESC LIMIT %(limit)s""",
            party=party_id, limit=limit,
        )

    def written_since(self, kind: EntryType, party_id: UUID | None, amount: int, since: datetime) -> bool:
        return self._one(
            """SELECT 1 AS yes FROM entries e WHERE shop_id = %(shop)s AND type = %(type)s AND amount_paise = %(amount)s
                 AND party_id IS NOT DISTINCT FROM %(party)s AND created_at > %(since)s AND reverses_entry_id IS NULL
                 AND NOT EXISTS (SELECT 1 FROM entries r WHERE r.shop_id = e.shop_id AND r.reverses_entry_id = e.id)
               LIMIT 1""",
            type=kind.value, amount=amount, party=party_id, since=since,
        ) is not None

    def usual_amount(self) -> int:
        row = self._one(
            """SELECT percentile_disc(0.5) WITHIN GROUP (ORDER BY amount_paise) AS paise FROM entries
               WHERE shop_id = %(shop)s AND reverses_entry_id IS NULL"""
        )
        return int(row["paise"] or 0) if row else 0

    def spent_since(self, day: date) -> int:
        row = self._one(
            """SELECT COALESCE(-sum(cash_change_paise + bank_change_paise), 0)::bigint AS paise FROM entries
               WHERE shop_id = %(shop)s AND type IN ('expense', 'interest_paid') AND shop_day >= %(day)s""",
            day=day,
        )
        return int(row["paise"]) if row else 0

    def moved_by_type(self, since: date) -> list[Row]:
        """Money moved and amounts written per type. An undone entry and its undo cancel out."""
        return self._all(
            """SELECT type, sum(cash_change_paise + bank_change_paise)::bigint AS money,
                      sum(CASE WHEN reverses_entry_id IS NULL THEN amount_paise ELSE -amount_paise END)::bigint AS amount
               FROM entries WHERE shop_id = %(shop)s AND shop_day >= %(day)s GROUP BY type""",
            day=since,
        )

    def began(self) -> date | None:
        row = self._one("SELECT min(shop_day) AS day FROM entries WHERE shop_id = %(shop)s")
        return row["day"] if row else None

    def sales_days(self, since: date) -> list[date]:
        rows = self._all(
            """SELECT shop_day FROM entries WHERE shop_id = %(shop)s AND type = 'daily_sales' AND shop_day >= %(day)s
               GROUP BY shop_day HAVING sum(cash_change_paise + bank_change_paise) > 0""",
            day=since,
        )
        return [r["shop_day"] for r in rows]

    def takings(self, since: date, before: date) -> list[int]:
        """Cash and UPI sales of each day that has them, without today, which may not be over."""
        rows = self._all(
            """SELECT sum(cash_change_paise + bank_change_paise)::bigint AS paise FROM entries
               WHERE shop_id = %(shop)s AND type = 'daily_sales' AND shop_day >= %(since)s AND shop_day < %(before)s
               GROUP BY shop_day HAVING sum(cash_change_paise + bank_change_paise) > 0""",
            since=since, before=before,
        )
        return [r["paise"] for r in rows]

    def udhaar_by_day(self, since: date) -> list[tuple[date, int]]:
        rows = self._all(
            """SELECT shop_day, sum(balance_change_paise)::bigint AS paise FROM entries
               WHERE shop_id = %(shop)s AND shop_day >= %(day)s
                 AND type IN ('credit_sale', 'cash_lent', 'payment_received', 'customer_return') GROUP BY shop_day""",
            day=since,
        )
        return [(r["shop_day"], r["paise"]) for r in rows]

    def tips_put_away(self) -> list[tuple[str, date]]:
        return [(r["kind"], r["day"]) for r in self._all("SELECT kind, day FROM tips_put_away WHERE shop_id = %(shop)s")]

    def put_tip_away(self, kind: str, day: date) -> None:
        self._run(
            "INSERT INTO tips_put_away (shop_id, kind, day) VALUES (%(shop)s, %(kind)s, %(day)s) ON CONFLICT DO NOTHING",
            kind=kind, day=day,
        )

    # --- cash ---

    def last_count(self) -> tuple[CashCount, date] | None:
        row = self._one(
            """SELECT cash_paise, bank_paise, counted_at, shop_day FROM cash_counts WHERE shop_id = %(shop)s
               ORDER BY counted_at DESC LIMIT 1"""
        )
        return (CashCount(row["counted_at"], row["cash_paise"], row["bank_paise"]), row["shop_day"]) if row else None

    def last_counts(self) -> list[Counted]:
        """The last two, newest first."""
        rows = self._all(
            """SELECT id, cash_paise, counted_at, shop_day FROM cash_counts WHERE shop_id = %(shop)s
               ORDER BY counted_at DESC LIMIT 2"""
        )
        return [Counted(r["id"], r["cash_paise"], r["counted_at"], r["shop_day"]) for r in rows]

    def moved_since(self, moment: datetime) -> tuple[int, int]:
        """Cash and bank changes after a count. Entries from before it are already in the box."""
        row = self._one(
            """SELECT COALESCE(sum(cash_change_paise), 0)::bigint AS cash, COALESCE(sum(bank_change_paise), 0)::bigint AS bank
               FROM entries WHERE shop_id = %(shop)s AND happened_at > %(at)s""",
            at=moment,
        )
        assert row
        return row["cash"], row["bank"]

    def add_count(
        self, *, cash: int, bank: int | None, expected: int | None, at: datetime, day: date, draft_id: UUID | None
    ) -> None:
        self._run(
            """INSERT INTO cash_counts (id, shop_id, draft_id, cash_paise, bank_paise, expected_cash_paise, counted_at, shop_day)
               VALUES (%(id)s, %(shop)s, %(draft)s, %(cash)s, %(bank)s, %(expected)s, %(at)s, %(day)s)""",
            id=uuid4(), draft=draft_id, cash=cash, bank=bank, expected=expected, at=at, day=day,
        )

    # --- dues ---

    def add_due(
        self, *, party_id: UUID, to_pay: bool, amount: int, day: date | None, words: str | None,
        in_khata: bool = True, entry_id: UUID | None = None, moved_from: UUID | None = None,
    ) -> None:
        self._run(
            """INSERT INTO dues (id, shop_id, party_id, entry_id, to_pay, amount_paise, due_day, spoken_date,
                 in_khata, moved_from)
               VALUES (%(id)s, %(shop)s, %(party)s, %(entry)s, %(pay)s, %(amount)s, %(day)s, %(words)s, %(khata)s, %(moved)s)""",
            id=uuid4(), party=party_id, entry=entry_id, pay=to_pay, amount=amount, day=day, words=words,
            khata=in_khata, moved=moved_from,
        )

    def open_dues(self, party_id: UUID | None = None) -> list[Due]:
        rows = self._all(
            """SELECT id, party_id, to_pay, amount_paise, due_day, in_khata FROM dues
               WHERE shop_id = %(shop)s AND status = 'open' AND (%(party)s::uuid IS NULL OR party_id = %(party)s)""",
            party=party_id,
        )
        return [Due(r["id"], r["party_id"], r["to_pay"], r["amount_paise"], r["due_day"], r["in_khata"]) for r in rows]

    def close_dues(self, due_ids: Sequence[UUID], status: str) -> int:
        return self._run(
            "UPDATE dues SET status = %(status)s WHERE shop_id = %(shop)s AND id = ANY(%(ids)s) AND status = 'open'",
            ids=list(due_ids), status=status,
        )

    def due_of(self, entry_id: UUID) -> Row | None:
        return self._one(
            """SELECT to_pay, amount_paise AS amount, due_day, spoken_date FROM dues
               WHERE shop_id = %(shop)s AND entry_id = %(id)s AND status = 'open' ORDER BY due_day LIMIT 1""",
            id=entry_id,
        )

    def cancel_dues_of(self, entry_id: UUID) -> None:
        self._run(
            "UPDATE dues SET status = 'cancelled' WHERE shop_id = %(shop)s AND entry_id = %(id)s AND status = 'open'",
            id=entry_id,
        )

    def broken_promises(self) -> dict[UUID, int]:
        rows = self._all(
            "SELECT party_id, count(*) AS n FROM dues WHERE shop_id = %(shop)s AND status = 'broken' GROUP BY party_id"
        )
        return {r["party_id"]: r["n"] for r in rows}

    # --- stock ---

    def item(self, name: str, match_key: str) -> UUID:
        self._run(
            """INSERT INTO items (id, shop_id, name, match_key) VALUES (%(id)s, %(shop)s, %(name)s, %(key)s)
               ON CONFLICT (shop_id, match_key) DO NOTHING""",
            id=uuid4(), name=name, key=match_key,
        )
        row = self._one("SELECT id FROM items WHERE shop_id = %(shop)s AND match_key = %(key)s", key=match_key)
        assert row
        found: UUID = row["id"]
        return found

    def add_stock_event(
        self, item_id: UUID, kind: str, quantity: str | None, at: datetime, draft_id: UUID | None,
        price: tuple[int, str] | None = None,
    ) -> None:
        self._run(
            """INSERT INTO stock_events (id, shop_id, item_id, draft_id, type, quantity, happened_at, price_paise, price_unit)
               VALUES (%(id)s, %(shop)s, %(item)s, %(draft)s, %(type)s, %(quantity)s, %(at)s, %(price)s, %(unit)s)""",
            id=uuid4(), item=item_id, draft=draft_id, type=kind, quantity=quantity, at=at,
            price=price[0] if price else None, unit=price[1] if price else None,
        )

    def stock_events(self) -> list[Row]:
        return self._all(
            """SELECT i.id AS item_id, i.name, i.match_key, s.type, s.quantity, s.happened_at, s.price_paise, s.price_unit
               FROM stock_events s
               JOIN items i ON i.shop_id = s.shop_id AND i.id = s.item_id
               WHERE s.shop_id = %(shop)s ORDER BY s.happened_at"""
        )

    def add_order(self, item_id: UUID, quantity: str | None) -> None:
        self._run(
            """INSERT INTO order_items (id, shop_id, item_id, quantity) VALUES (%(id)s, %(shop)s, %(item)s, %(quantity)s)
               ON CONFLICT (shop_id, item_id) WHERE status = 'open'
               DO UPDATE SET quantity = COALESCE(EXCLUDED.quantity, order_items.quantity)""",
            id=uuid4(), item=item_id, quantity=quantity,
        )

    def open_orders(self) -> list[Row]:
        return self._all(
            """SELECT o.id, o.item_id, i.name, o.quantity FROM order_items o
               JOIN items i ON i.shop_id = o.shop_id AND i.id = o.item_id
               WHERE o.shop_id = %(shop)s AND o.status = 'open' ORDER BY o.created_at"""
        )

    def set_order_quantity(self, order_id: UUID, quantity: str) -> bool:
        return self._run(
            "UPDATE order_items SET quantity = %(quantity)s WHERE shop_id = %(shop)s AND id = %(id)s AND status = 'open'",
            id=order_id, quantity=quantity,
        ) == 1

    def close_order(self, order_id: UUID, status: str) -> bool:
        return self._run(
            "UPDATE order_items SET status = %(status)s WHERE shop_id = %(shop)s AND id = %(id)s AND status = 'open'",
            id=order_id, status=status,
        ) == 1

    # --- calls and questions ---

    def daily_call(self) -> Row:
        row = self._one("SELECT call_mode, call_time, call_days, call_set_at FROM shops WHERE id = %(shop)s")
        assert row
        return row

    def set_daily_call(self, mode: str, at: time, days: list[int], now: datetime) -> None:
        self._run(
            """UPDATE shops SET call_mode = %(mode)s, call_time = %(at)s, call_days = %(days)s::smallint[], call_set_at = %(now)s
               WHERE id = %(shop)s""",
            mode=mode, at=at, days=days, now=now,
        )

    def calls_since(self, since: datetime) -> list[PastCall]:
        rows = self._all(
            """SELECT started_at, answered, jsonb_array_length(turns) > 1 AS talked FROM calls
               WHERE shop_id = %(shop)s AND started_at >= %(since)s""",
            since=since,
        )
        return [PastCall(r["started_at"], r["answered"], r["talked"]) for r in rows]

    def add_call(self, state: str, at: datetime) -> UUID:
        call_id = uuid4()
        self._run(
            "INSERT INTO calls (id, shop_id, state, started_at) VALUES (%(id)s, %(shop)s, %(state)s, %(at)s)",
            id=call_id, state=Jsonb(json.loads(state)), at=at,
        )
        return call_id

    def add_missed_call(self, at: datetime) -> None:
        self._run(
            """INSERT INTO calls (id, shop_id, state, started_at, ended_at, answered)
               VALUES (%(id)s, %(shop)s, '{}', %(at)s, %(at)s, FALSE)""",
            id=uuid4(), at=at,
        )

    def call(self, call_id: UUID) -> Row | None:
        return self._one(
            """SELECT id, state, turns, started_at, ended_at, agent_heard, agent_minutes FROM calls
               WHERE shop_id = %(shop)s AND id = %(id)s FOR UPDATE""",
            id=call_id,
        )

    def save_call(self, call_id: UUID, state: str, turns: list[Row], ended_at: datetime | None) -> None:
        self._run(
            "UPDATE calls SET state = %(state)s, turns = %(turns)s, ended_at = %(end)s WHERE shop_id = %(shop)s AND id = %(id)s",
            id=call_id, state=Jsonb(json.loads(state)), turns=Jsonb(turns), end=ended_at,
        )

    def give_call_to_agent(self, call_id: UUID, pass_hash: bytes) -> None:
        """The agent opens with the last thing Galla said, so it has everything up to now."""
        self._run(
            """UPDATE calls SET agent_pass = %(pass_hash)s, agent_heard = jsonb_array_length(turns)
               WHERE shop_id = %(shop)s AND id = %(id)s""",
            id=call_id, pass_hash=pass_hash,
        )

    def agent_has(self, call_id: UUID, turns: int, minutes: int) -> None:
        self._run(
            "UPDATE calls SET agent_heard = %(turns)s, agent_minutes = %(minutes)s WHERE shop_id = %(shop)s AND id = %(id)s",
            id=call_id, turns=turns, minutes=minutes,
        )

    def past_calls(self) -> list[Row]:
        """Without the ones opened and left before a word was said."""
        return self._all(
            """SELECT id, state, started_at, answered FROM calls
               WHERE shop_id = %(shop)s AND (NOT answered OR jsonb_array_length(turns) > 1)
               ORDER BY started_at DESC LIMIT 30"""
        )

    # --- the monthly summary ---

    def add_month_run(self, month: str, totals: Row, at: datetime, day: date) -> UUID:
        """Keeps no page but the newest."""
        self._run("UPDATE month_runs SET pdf = NULL WHERE shop_id = %(shop)s")
        run_id = uuid4()
        self._run(
            """INSERT INTO month_runs (id, shop_id, month, totals, started_at, shop_day)
               VALUES (%(id)s, %(shop)s, %(month)s, %(totals)s, %(at)s, %(day)s)""",
            id=run_id, month=month, totals=Jsonb(totals), at=at, day=day,
        )
        return run_id

    def month_runs_on(self, day: date) -> int:
        row = self._one("SELECT count(*) AS runs FROM month_runs WHERE shop_id = %(shop)s AND shop_day = %(day)s", day=day)
        return int(row["runs"]) if row else 0

    def last_month_run(self) -> Row | None:
        return self._one(
            """SELECT id, month, totals, state, session, turn, started_at, shop_day FROM month_runs
               WHERE shop_id = %(shop)s ORDER BY started_at DESC LIMIT 1"""
        )

    def month_page(self, day: date) -> bytes | None:
        row = self._one(
            """SELECT pdf FROM month_runs WHERE shop_id = %(shop)s AND shop_day = %(day)s AND state = 'done' AND pdf IS NOT NULL
               ORDER BY started_at DESC LIMIT 1""",
            day=day,
        )
        return bytes(row["pdf"]) if row else None

    def month_run_started(self, run_id: UUID, session: str, turn: str) -> None:
        self._run(
            "UPDATE month_runs SET session = %(session)s, turn = %(turn)s WHERE shop_id = %(shop)s AND id = %(id)s",
            id=run_id, session=session, turn=turn,
        )

    def end_month_run(self, run_id: UUID, state: str, pdf: bytes | None) -> None:
        self._run(
            """UPDATE month_runs SET state = %(state)s, pdf = %(pdf)s
               WHERE shop_id = %(shop)s AND id = %(id)s AND state = 'working'""",
            id=run_id, state=state, pdf=pdf,
        )

    def drop_month_run(self, run_id: UUID) -> None:
        self._run("DELETE FROM month_runs WHERE shop_id = %(shop)s AND id = %(id)s", id=run_id)

    def month_runs_to_forget(self, *, open_too: bool) -> list[Row]:
        return self._all(
            """SELECT id, session, turn FROM month_runs
               WHERE shop_id = %(shop)s AND session IS NOT NULL AND (%(open_too)s OR state <> 'working')""",
            open_too=open_too,
        )

    def month_run_forgotten(self, run_id: UUID) -> None:
        self._run("UPDATE month_runs SET session = NULL, turn = NULL WHERE shop_id = %(shop)s AND id = %(id)s", id=run_id)

    def add_unanswered(self, words: str) -> None:
        self._run(
            "INSERT INTO unanswered_questions (id, shop_id, words) VALUES (%(id)s, %(shop)s, %(words)s)", id=uuid4(), words=words
        )
