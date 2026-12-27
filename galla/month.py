"""The one-page monthly summary. Sarvam's agent makes the page, and it is shown only when it agrees with our own totals."""
import csv
import io
import logging
from calendar import month_name
from collections import defaultdict
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .core.dates import shop_day
from .core.month import MonthRow, MonthTotals, month_totals, page_agrees
from .desk import DeskError
from .providers.base import MonthMade, MonthMaker, MonthRun, ProviderDown
from .store.shop import Row, ShopStore

RUNS_A_DAY = 3
PATIENCE = timedelta(minutes=4)  # a run takes about half a minute
log = logging.getLogger("galla.month")


def _safe_cell(value: str) -> str:
    """Spreadsheets run cells that start like a formula, so make them plain text."""
    return f"'{value}" if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def _names(rows: list[Row]) -> dict[UUID | None, str]:
    """Two people called Ramesh stay two people in the file: "Ramesh (Gali 4)" and "Ramesh (2)"."""
    same: defaultdict[str, dict[UUID, str | None]] = defaultdict(dict)
    for r in rows:
        if r["party_id"]:
            same[r["name"]][r["party_id"]] = r["detail"]
    names: dict[UUID | None, str] = {None: ""}
    used = set(same)
    for name, people in same.items():
        for number, (party_id, detail) in enumerate(people.items(), 1):
            label = name
            if len(people) > 1:
                label = f"{name} ({detail or number})"
                while label in used:
                    label += f" ({number})"
                used.add(label)
            names[party_id] = _safe_cell(label)
    return names


def khata_file(rows: list[Row]) -> bytes:
    """`rows` are newest first, as the store gives them. The file is oldest first."""
    names = _names(rows)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["day", "type", "name", "amount_rupees", "cash_change", "bank_change", "balance_change", "undo"])
    for r in reversed(rows):
        money = [f"{r[k] / 100:.2f}" for k in ("amount", "cash", "bank", "balance")]
        writer.writerow([r["shop_day"], r["type"], names[r["party_id"]], *money, "yes" if r["reverses"] else ""])
    return ("\ufeff" + out.getvalue()).encode()  # the BOM lets Excel show Hindi names correctly


def our_totals(rows: list[Row], month: str) -> MonthTotals:
    names = _names(rows)
    return month_totals((
        MonthRow(f"{r['shop_day']:%Y-%m}", r["type"], names[r["party_id"]], r["amount"], r["cash"] + r["bank"], r["balance"])
        for r in rows
    ), month)


def can_be_shown(made: MonthMade, ours: MonthTotals, month: str) -> bool:
    if made.totals != ours:
        log.warning("the agent's totals differ from ours")
        return False
    try:
        pages = PdfReader(io.BytesIO(made.pdf)).pages
        text = pages[0].extract_text() if len(pages) == 1 else ""
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError):
        text = ""
    title = f"{month_name[int(month[5:])]} {month[:4]}"
    if title in " ".join(text.split()) and page_agrees(text, ours):
        return True
    log.warning("the page does not agree with our totals")
    return False


@dataclass(frozen=True)
class MonthPage:
    state: str
    month: str
    totals: dict[str, Any]


class MonthDesk:
    def __init__(self, open_store: Callable[[], AbstractContextManager[ShopStore]], maker: MonthMaker,
                 now: Callable[[], datetime]) -> None:
        self._open, self._maker, self._now = open_store, maker, now

    def start(self, shop: str) -> MonthPage:
        self.latest()  # a run that is over makes room for a new one
        self.forget_old()
        with self._open() as store:
            store.lock()
            now = self._now()
            last = store.last_month_run()
            if last and last["state"] == "working":
                return _page(last)  # a second tap
            if store.month_runs_on(shop_day(now)) >= RUNS_A_DAY:
                raise DeskError("month_too_many")
            rows = store.entries(limit=1_000_000)
            if not rows:
                raise DeskError("month_empty")
            month = f"{max(r['shop_day'] for r in rows):%Y-%m}"
            ours = our_totals(rows, month)
            run_id = store.add_month_run(month, asdict(ours), now, shop_day(now))
        try:
            run = self._maker.start(khata_file(rows), shop, month)
        except ProviderDown as error:
            with self._open() as store:
                store.drop_month_run(run_id)
            raise DeskError("month_down") from error
        with self._open() as store:
            store.month_run_started(run_id, run.session, run.turn)
        return MonthPage("working", month, asdict(ours))

    def latest(self) -> MonthPage | None:
        """Today's last run. Asks Sarvam how it is going while it is still open."""
        with self._open() as store:
            row = store.last_month_run()
        now = self._now()
        if row is None or (row["state"] != "working" and row["shop_day"] != shop_day(now)):
            return None
        if row["state"] != "working":
            return _page(row)
        made, state = None, "working"
        try:
            made = self._maker.look(MonthRun(row["session"], row["turn"])) if row["session"] else None
        except ProviderDown as error:
            log.warning("no monthly page: %s", error)
            state = "down"
        if made:
            state = "done" if can_be_shown(made, _totals(row["totals"]), row["month"]) else "wrong"
        elif now - row["started_at"] > PATIENCE:
            state = "down"
        if state != "working":
            with self._open() as store:
                store.end_month_run(row["id"], state, made.pdf if made and state == "done" else None)
            self.forget_old()
        return _page({**row, "state": state}) if row["shop_day"] == shop_day(now) else None

    def forget_old(self, *, open_too: bool = False) -> None:
        """Deletes the khata file at Sarvam once its run is over. One that fails is tried again next time."""
        with self._open() as store:
            old = store.month_runs_to_forget(open_too=open_too)
        for row in old:
            try:
                self._maker.forget(MonthRun(row["session"], row["turn"]))
            except ProviderDown:
                log.warning("a finished month was not deleted at Sarvam")
                continue
            with self._open() as store:
                store.month_run_forgotten(row["id"])


def _totals(saved: dict[str, Any]) -> MonthTotals:
    people = {key: tuple((name, paise) for name, paise in saved[key]) for key in ("who_owes_shop", "whom_shop_owes")}
    return MonthTotals(**{**saved, **people})


def _page(row: Row) -> MonthPage:
    return MonthPage(row["state"], row["month"], row["totals"])
