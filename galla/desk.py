"""The desk every channel goes through: propose, answer, confirm, reject, reverse, ask.

Slow provider calls happen before a database transaction opens, never inside one.
"""
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from uuid import UUID

from .core.amounts import in_digits
from .core.calls import Schedule, next_ring
from .core.dates import When, parse_date, shop_day
from .core.entries import NEEDS_PARTY, ROLE_FOR, Effect, EntryType, Pot, effect, moves_money
from .core.instalments import schedule
from .core.names import Known, find, normal
from .core.phrase import Phrase, Rupees, phrase
from .core.plan import Ask, Debtor, Due, Order, Plan, Reason, make_plan, rank, still_open, usual_takings
from .core.reply import Reply, read_reply
from .core.script import key, keys, tokens
from .core.tips import Price, Tip, tip
from .core.tips import Shop as TipFacts
from .core.week import Moved, Week, first_day, week
from .providers.base import Provider, ProviderDown
from .store.shop import NewEntry, Row, ShopStore
from .understand import message as messages
from .understand import reading, rules, settle
from .understand.bill import BillKind, to_draft
from .understand.correction import Correction, is_remove, read_correction
from .understand.first_names import read_names
from .understand.heard import Heard, HeardQuestion, Intent, QuestionKind
from .understand.lines import BoughtItem, CountLine, Draft, DueLine, EntryLine, Line, PartyRef, StockLine, to_drafts
from .understand.second_opinion import check_with_prism, check_with_rules, doubt_when_money_moved, settle_type, wants_opinion
from .understand.settle import Facts, Person, Question
from .understand.statement import to_papers

E = EntryType
SAME_ENTRY_WINDOW = timedelta(minutes=10)
BIG, BIG_TIMES = 10_000_00, 5  # an amount this large, and this many times the usual one, is said again
MAX_DAY_LINES = 30
FIX_WINDOW = timedelta(days=7)
MOST_FIXES = 3
SAME_BILL_WINDOW = timedelta(days=45)
CREDIT_WITH_DATE = {E.CREDIT_SALE: False, E.CASH_LENT: False, E.PURCHASE_CREDIT: True, E.LOAN_TAKEN: True}


class DeskError(Exception):
    """Something the shopkeeper's screen should handle. `code` is stable; it is not shown."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class LineView:
    line: Line
    title: Phrase
    amount: int | None
    notes: tuple[Phrase, ...]
    after: Phrase | None


@dataclass(frozen=True)
class Card:
    id: UUID
    version: int
    status: str
    words: str
    lines: tuple[LineView, ...]
    question: Question | None
    warnings: tuple[Phrase, ...]
    read_aloud: tuple[Phrase, ...]
    goods: tuple[str, ...] = ()  # what a bill says came in
    removes: bool = False  # a yes takes entries out and writes nothing new


@dataclass(frozen=True)
class Reaction:
    """What happened after the shopkeeper said something."""

    words: str
    intent: Intent
    cards: tuple[Card, ...] = ()
    reply: tuple[Phrase, ...] = ()


@dataclass(frozen=True)
class Reacted:
    """After a reply to a card: the changed card, or what was said when it closed."""

    card: Card | None
    understood: bool
    done: tuple[Phrase, ...] = ()


# --- facts ----------------------------------------------------------------------------------


def _facts(store: ShopStore, spoken_at: datetime) -> Facts:
    people = [
        Person(p["id"], p["name"], p["detail"], int(p["balance"]), frozenset(p["roles"])) for p in store.people()
    ]
    last = store.last_count()
    return Facts(
        today=shop_day(spoken_at),
        spoken_at=spoken_at,
        people=people,
        counted_at=last[0].at if last else None,
        counted_day=last[1] if last else None,
        counted_cash=last[0].cash if last else 0,
    )


def expected_cash(store: ShopStore) -> int | None:
    last = store.last_count()
    return last[0].cash + store.moved_since(last[0].at)[0] if last else None


def _dues_left(store: ShopStore, balances: dict[UUID, int]) -> dict[UUID, list[Due]]:
    by_person: dict[UUID, list[Due]] = {}
    for due in store.open_dues():
        by_person.setdefault(due.party_id, []).append(due)
    return {party: still_open(dues, balances.get(party, 0)) for party, dues in by_person.items()}


def quiet(person: Row, today: date) -> bool:
    """ "Mat yaad dilao", until its last day when it has one."""
    until = person["dont_remind_until"]
    return bool(person["dont_remind"] and (until is None or until >= today))


def debtors(store: ShopStore, dues: dict[UUID, list[Due]], people: list[Row], today: date) -> list[Debtor]:
    paid, asked, broken = store.payment_facts(), store.last_asked(), store.broken_promises()
    return [
        Debtor(
            party_id=p["id"],
            name=p["name"],
            balance=int(p["balance"]),
            dues=tuple(d for d in dues.get(p["id"], []) if not d.to_pay),
            owed_since=paid.get(p["id"], {}).get("owed_since"),
            broken_promises=broken.get(p["id"], 0),
            last_paid=paid.get(p["id"], {}).get("last_paid"),
            last_asked=asked.get(p["id"]),
            dont_remind=quiet(p, today),
        )
        for p in people
        if p["balance"] > 0
    ]


def plan(store: ShopStore, now: datetime) -> Plan:
    people = store.people()
    dues = _dues_left(store, {p["id"]: int(p["balance"]) for p in people})
    last = store.last_count()
    cash_since, bank_since = store.moved_since(last[0].at) if last else (0, 0)
    return make_plan(
        now=now,
        today=shop_day(now),
        count=last[0] if last else None,
        cash_since=cash_since,
        bank_since=bank_since,
        keep_aside=store.settings()["keep_aside_paise"],
        people=debtors(store, dues, people, shop_day(now)),
        names={p["id"]: p["name"] for p in people},
        dues=[d for left in dues.values() for d in left],
        orders=[Order(o["item_id"], o["name"], o["quantity"]) for o in store.open_orders()],
    )


def usual_day(store: ShopStore, now: datetime) -> int | None:
    today = shop_day(now)
    return usual_takings(store.takings(today - timedelta(days=30), today))


def money_week(store: ShopStore, now: datetime) -> Week | None:
    today = shop_day(now)
    since = first_day(today)
    moved = [Moved(E(r["type"]), r["money"], r["amount"]) for r in store.moved_by_type(since)]
    return week(moved, today, store.began(), store.sales_days(since))


def tip_today(store: ShopStore, now: datetime) -> Tip | None:
    today = shop_day(now)
    people = {p["id"]: p for p in store.people()}
    dues = _dues_left(store, {pid: int(p["balance"]) for pid, p in people.items()})
    came_in = [e for e in store.stock_events() if e["type"] == "arrived"]
    facts = TipFacts(
        bought=[(e["name"], shop_day(e["happened_at"])) for e in came_in],
        prices=[
            Price(e["name"], shop_day(e["happened_at"]), e["price_paise"], e["price_unit"]) for e in came_in if e["price_paise"]
        ],
        owed={p["name"]: int(p["balance"]) for p in people.values()},
        dues=[d for left in dues.values() for d in left],
        udhaar=store.udhaar_by_day(today - timedelta(days=13)),
    )
    return tip(facts, today, store.tips_put_away())


# --- what to say ----------------------------------------------------------------------------


def next_call(store: ShopStore, now: datetime) -> datetime | None:
    row = store.daily_call()
    if row["call_mode"] != "on":
        return None
    schedule = Schedule(row["call_time"], frozenset(row["call_days"]), row["call_set_at"])
    return next_ring(schedule, store.calls_since(now - timedelta(days=2)), now)


def balance_phrase(name: str, balance: int, *, now: bool = True) -> Phrase:
    if balance == 0:
        return phrase("level" if now else "ans_level", name=name)
    base = "owes" if balance > 0 else "owed"
    return phrase(base if now else f"ans_{base}", name=name, amount=Rupees(abs(balance)))


def why(ask: Ask) -> Phrase:
    if ask.day is None or ask.reason is Reason.BIGGEST:
        return phrase("why_biggest")
    return phrase(f"why_{ask.reason.value}", day=ask.day)


def todo_phrases(p: Plan) -> tuple[Phrase, ...]:
    """What to do about it, for a screen that already shows the gap in large figures."""
    return tuple(s for s in plan_phrases(p) if s.key != "plan_short") if p.gap else ()


def plan_phrases(p: Plan) -> tuple[Phrase, ...]:
    need = p.to_pay + p.keep_aside
    if p.gap is None:
        return (phrase("plan_unknown", need=Rupees(need)) if need else phrase("plan_count_first"),)
    said = [phrase("plan_old_count")] if p.count_is_old else []
    if p.gap == 0:
        said.append(phrase("plan_enough"))
        return tuple(said)
    said.append(phrase("plan_short", need=Rupees(need), gap=Rupees(p.gap)))
    said += [phrase("plan_ask", name=a.name, amount=Rupees(a.amount)) for a in p.asks]
    said.append(phrase("plan_covers" if p.covered else "plan_not_covered"))
    if not p.bank_known:
        said.append(phrase("plan_no_bank"))
    return tuple(said)


def week_phrases(w: Week | None) -> tuple[Phrase, ...]:
    if w is None:
        return (phrase("week_unknown"),)
    said = [phrase("week_total", came=Rupees(w.came), went=Rupees(w.went))]
    out = [(part, -paise) for part, paise in w.parts if paise < 0]
    said += [phrase("week_part", what=phrase(f"week_{part.value}"), amount=Rupees(paise)) for part, paise in out]
    if w.left:
        said.append(phrase("week_more" if w.left > 0 else "week_less", amount=Rupees(abs(w.left))))
    if w.new_udhaar > 0:
        said.append(phrase("week_udhaar", amount=Rupees(w.new_udhaar)))
    if w.missing_days:
        said.append(phrase("week_missing", count=w.missing_days))
    return tuple(said)


def _name(ref: PartyRef | None, facts: Facts) -> str:
    person = facts.person(ref.id) if ref else None
    return person.name if person else ref.text if ref else "?"


def entry_effect(line: EntryLine) -> Effect:
    assert line.type and line.amount_paise
    return effect(line.type, line.amount_paise, line.pot, refunded=line.refunded, positive=line.positive is not False)


def parts(line: EntryLine | DueLine, facts: Facts) -> list[tuple[date, int]]:
    """The days and amounts of a debt paid in parts."""
    assert line.repeat and line.due_day and line.amount_paise
    person = facts.person(line.party.id) if line.party else None
    owed = max(0, (-1 if isinstance(line, DueLine) and line.to_pay else 1) * person.balance) if person else 0
    each = line.repeat.each_paise or line.amount_paise
    return schedule(line.due_day, line.repeat.every, line.repeat.times or 1, each, settle.parts_total(line, owed))


def _view(line: Line, facts: Facts, balances: dict[str, int], ready: bool) -> LineView:
    notes: list[Phrase] = []
    if isinstance(line, StockLine):
        if line.quantity:
            notes.append(phrase("card_quantity", quantity=line.quantity))
        if line.price_paise and line.price_unit:
            notes.append(phrase("card_price", amount=Rupees(line.price_paise), unit=line.price_unit))
        if line.order:
            notes.append(phrase("card_to_order"))
        return LineView(line, phrase(f"did_{line.type.value}", item=line.item), None, tuple(notes), None)
    if isinstance(line, CountLine):
        return LineView(line, phrase("did_count"), line.amount_paise, (), None)

    name = _name(line.party, facts)
    has_khata = isinstance(line, DueLine) or line.type in NEEDS_PARTY
    if has_khata and line.party and line.party.printed and line.party.is_new:
        notes.append(phrase("card_new_name"))
    if line.repeat and line.repeat.times and line.due_day:
        plan_ = parts(line, facts)
        notes.append(phrase(f"card_parts_{line.repeat.every.value}", amount=Rupees(plan_[0][1]), count=len(plan_),
                            day=plan_[0][0], last=plan_[-1][0]))
    elif line.due_day:
        paying = line.to_pay if isinstance(line, DueLine) else CREDIT_WITH_DATE.get(line.type or E.EXPENSE, False)
        notes.append(phrase("card_pay_on" if paying else "card_due", day=line.due_day))
    elif line.due_text:
        notes.append(phrase("card_due_words", words=line.due_text))
    if isinstance(line, DueLine):
        title = phrase("did_due_pay" if line.to_pay else "did_due_receive", name=name)
        return LineView(line, title, line.amount_paise, tuple(notes), None)

    if line.day and line.day != facts.today:
        notes.append(phrase("card_on_day", day=line.day))
    title = phrase(f"did_{line.type.value}", name=name) if line.type else phrase("did_unknown")
    if line.type is E.COUNT_ADJUSTMENT:
        title = phrase("did_count_more" if line.positive else "did_count_less")
    after = None
    if ready and line.party and line.amount_paise:
        person = facts.person(line.party.id)
        who = normal(name)
        balances[who] = balances.get(who, person.balance if person else 0) + entry_effect(line).balance
        after = balance_phrase(name, balances[who])
    return LineView(line, title, line.amount_paise, tuple(notes), after)


def _fix_line(old: Row, due: Row | None) -> EntryLine:
    """A saved entry as a draft line again, with nothing left to ask."""
    kind = E(old["type"])
    return EntryLine(
        type=kind, type_checked=True, amount_paise=old["amount"],
        party=PartyRef(text=old["name"], id=old["party_id"]) if old["party_id"] else None,
        pot=Pot.BANK if old["bank"] and kind is not E.TRANSFER else Pot.CASH, pot_said=True,
        refunded=kind in (E.CUSTOMER_RETURN, E.SUPPLIER_RETURN) and not old["balance"],
        positive=(old["balance"] or old["bank"] or old["cash"]) > 0,
        day=old["shop_day"], at=old["happened_at"], in_last_count=False,
        due_day=due["due_day"] if due else None, due_text=due["spoken_date"] if due else None, due_checked=True,
    )


def _apply(line: EntryLine, wanted: Correction) -> bool:
    """False when this entry can't be fixed that way, or already says so."""
    if line.type in (E.WRITE_OFF, E.COUNT_ADJUSTMENT):
        return False
    before = line.model_copy(deep=True)
    if wanted.flip:
        settle.fix(line, "ulta")
    if wanted.new_amount:
        line.amount_paise = wanted.new_amount * 100
    if wanted.new_name and line.party and normal(line.party.text) != normal(wanted.new_name):
        line.party = PartyRef(text=wanted.new_name)
    return line != before


def changed(line: EntryLine, was: Row) -> bool:
    same_person = line.party is None or line.party.id == was["party_id"]
    return (line.type, line.amount_paise) != (was["type"], was["amount"]) or not same_person


def was_phrase(kind: str, name: str | None, amount: int) -> Phrase:
    return phrase("card_was", what=phrase(f"did_{kind}", name=name or ""), amount=Rupees(amount))


def _without(facts: Facts, old: list[Row]) -> Facts:
    """The balances as they would stand if these entries had never been written."""
    undone: dict[UUID, int] = {}
    for row in old:
        if row["party_id"] and not row["reversed_by"]:
            undone[row["party_id"]] = undone.get(row["party_id"], 0) + row["balance"]
    return replace(facts, people=[replace(p, balance=p.balance - undone.get(p.id, 0)) for p in facts.people])


def _read_aloud(views: list[LineView], question: Question | None, removes: bool = False) -> tuple[Phrase, ...]:
    if question:
        return (question.ask,)
    if removes:
        return tuple(phrase("read_remove", what=v.title, amount=Rupees(v.amount or 0)) for v in views)
    said: list[Phrase] = []
    for view in views:
        if isinstance(view.line, StockLine):
            said.append(phrase("read_order" if view.line.order else "read_stock", what=view.title))
        elif isinstance(view.line, CountLine):
            said.append(phrase("read_count", amount=Rupees(view.amount or 0)))
        elif view.line.repeat and view.line.repeat.times:
            if view.line.repeat.each_paise:
                said.append(phrase("read_how", how=view.notes[-1]))
                said.append(phrase("read_entry", what=view.title, amount=Rupees(view.amount or 0)))
            else:
                said.append(phrase("read_part", what=view.title, how=view.notes[-1]))
        elif isinstance(view.line, DueLine) and view.line.due_day and view.line.add_to_khata is False:
            said.append(phrase("read_due", what=view.title, amount=Rupees(view.amount or 0), day=view.line.due_day))
        elif view.line.due_day:
            said.append(phrase("read_dated", what=view.title, amount=Rupees(view.amount or 0), day=view.line.due_day))
        else:
            said.append(phrase("read_entry", what=view.title, amount=Rupees(view.amount or 0)))
    return tuple(said)


# --- the desk -------------------------------------------------------------------------------


def _only_said(line: str, transcript: str) -> str:
    """Dictate tidies what it heard. A number that is not in the transcript is dropped, so the card asks for it."""
    said = set(re.findall(r"\d+", re.sub(r"(?<=\d),(?=\d)", "", transcript)))
    numbers = re.findall(r"\d+", re.sub(r"(?<=\d),(?=\d)", "", line))
    return line if set(numbers) <= said else re.sub(r"₹?\s*\d[\d,.]*", "", line)


def _goods(item: BoughtItem) -> str:
    price = f"₹{in_digits(item.price_paise).lstrip('₹')}/{item.price_unit}" if item.price_paise else None
    return ", ".join(part for part in (item.name, item.quantity, price) if part)


def _is_talk(draft: Draft) -> bool:
    """ "Now for today's accounts" is not an entry: no amount, and nobody named."""
    return all(isinstance(x, EntryLine | DueLine) and not x.amount_text and not x.party for x in draft.lines)


class Desk:
    def __init__(
        self,
        open_shop: Callable[[], AbstractContextManager[ShopStore]],
        provider: Provider,
        user_id: UUID,
        now: Callable[[], datetime],
    ) -> None:
        self._open = open_shop
        self._provider = provider
        self._user = user_id
        self._now = now

    # propose

    def names(self) -> list[str]:
        """The shop's own names and items, to help speech recognition."""
        with self._open() as store:
            return store.recent_names()

    def already_heard(self, client_id: str) -> Reaction | None:
        with self._open() as store:
            row = store.utterance(client_id)
            return self._repeat(store, row) if row else None

    def _repeat(self, store: ShopStore, row: Row) -> Reaction:
        cards = tuple(self._card(store, d) for d in store.drafts_of(row["id"]))
        return Reaction(row["words"], Intent.RECORD if cards else Intent.UNCLEAR, cards)

    def hear(self, words: str, *, client_id: str, channel: str, spoken_at: datetime) -> Reaction:
        """Words in, cards or an answer out. Sending the same client_id again changes nothing."""
        if repeat := self.already_heard(client_id):
            return repeat
        words = words.strip()
        if not words:
            return Reaction("", Intent.UNCLEAR, reply=(phrase("not_heard"),))
        with self._open() as store:
            known = [Known(p["id"], p["name"]) for p in store.people()]
        if fix := read_correction(words, known):
            return self._offer_fixes(words, fix, client_id=client_id, channel=channel, spoken_at=spoken_at)
        heard, drafts = self._understand(words, spoken_at)
        if heard.intent is Intent.CORRECTION and not drafts and not heard.question:
            fix = read_correction(words, known, told=True) or Correction()
            return self._offer_fixes(words, fix, client_id=client_id, channel=channel, spoken_at=spoken_at)
        return self._write_down(words, heard, drafts, client_id=client_id, channel=channel, spoken_at=spoken_at)

    def _offer_fixes(self, words: str, fix: Correction, *, client_id: str, channel: str, spoken_at: datetime) -> Reaction:
        """Cards that would put a saved entry right, newest first. A no to one moves on to the next."""
        if fix == Correction():
            return Reaction(words, Intent.CORRECTION, reply=(phrase("fix_how"),))
        with self._open() as store:
            drafts = self._fixes(store, fix, spoken_at)
            if not drafts:
                return Reaction(words, Intent.CORRECTION, reply=(phrase("fix_none"),))
            return self._show_fixes(store, words, drafts, client_id=client_id, channel=channel, spoken_at=spoken_at)

    def _show_fixes(
        self, store: ShopStore, words: str, drafts: list[Draft], *, client_id: str, channel: str, spoken_at: datetime
    ) -> Reaction:
        utterance = store.add_utterance(client_id, channel, spoken_at, words, "{}")
        if utterance is None:
            row = store.utterance(client_id)
            assert row
            return self._repeat(store, row)
        for position, draft in enumerate(drafts):
            store.add_draft(utterance, position, draft.model_dump_json())
        return Reaction(words, Intent.CORRECTION, tuple(self._card(store, row) for row in store.drafts_of(utterance)))

    def _fixes(self, store: ShopStore, fix: Correction, now: datetime) -> list[Draft]:
        since = self._now() - FIX_WINDOW
        rows = [r for r in store.entries() if not r["reverses"] and not r["reversed_by"] and r["happened_at"] > since]
        rows.sort(key=lambda r: (r["created_at"], r["happened_at"]), reverse=True)
        found: list[Draft] = []
        seen: set[UUID] = set()
        for row in rows:
            if row["id"] in seen:
                continue
            group = self._saved_with(store, row)
            seen |= {r["id"] for r in group}
            hits = [r for r in group if (fix.amount is None or r["amount"] == fix.amount * 100)
                    and (fix.party is None or r["party_id"] == fix.party.id)]
            if hits and (draft := self._fix_draft(store, group, fix, now, hits)):
                found.append(draft)
            if len(found) == MOST_FIXES or (rows and fix.amount is None and fix.party is None):
                break  # nothing said which one, so it is the last one or none
        return found

    @staticmethod
    def _saved_with(store: ShopStore, entry: Row) -> list[Row]:
        """Lines saved by one yes are fixed and undone together."""
        together = store.entries_of_draft(entry["draft_id"]) if entry["draft_id"] else [entry]
        return [e for e in together if not e["reversed_by"]]

    @staticmethod
    def _fix_draft(store: ShopStore, group: list[Row], fix: Correction, now: datetime, hits: list[Row]) -> Draft | None:
        dues = {old["id"]: store.due_of(old["id"]) for old in group}
        lines = [_fix_line(old, dues[old["id"]]) for old in group]
        if not fix.remove:
            if any(due and due["amount"] != old["amount"] for old in group if (due := dues[old["id"]])):
                return None  # the promise was for more than this entry, so the new figure is not ours to work out
            if len(hits) > 1 and (fix.new_amount or fix.flip):
                return None  # a part-paid sale: which of its two amounts?
            # A wrong name is wrong on every line of one sale.
            wrong = {old["id"] for old in (group if fix.new_name else hits)}
            changed = [_apply(line, fix) for old, line in zip(group, lines, strict=True) if old["id"] in wrong]
            if not any(changed):
                return None
        source = store.draft(group[0]["draft_id"]) if group[0]["draft_id"] else None
        bill = Draft.model_validate(source["payload"]).bill if source else None
        return Draft(
            lines=list(lines), spoken_at=now, replaces=[old["id"] for old in group], removes=fix.remove,
            bill=bill.model_copy(update={"items": [], "linked": False}) if bill else None,  # its goods came in already
        )

    def fix_entry(self, entry_id: UUID, *, client_id: str, amount: int, name: str | None) -> Card:
        """The entry's own form on the person's page: the right amount in paise, and the right name."""
        with self._open() as store:
            if row := store.utterance(client_id):
                return self._repeat(store, row).cards[0]
            entry = store.entry(entry_id)
            if entry is None:
                raise DeskError("not_found")
            if entry["reverses"] or entry["reversed_by"]:
                raise DeskError("already_closed")
            draft = self._fix_draft(store, self._saved_with(store, entry), Correction(remove=True), self._now(), [entry])
            assert draft
            draft.removes = False
            before = draft.model_copy(deep=True)
            line = draft.lines[draft.replaces.index(entry_id)]
            assert isinstance(line, EntryLine)
            due = store.due_of(entry_id)
            if line.type in (E.WRITE_OFF, E.COUNT_ADJUSTMENT) or (due and due["amount"] != entry["amount"]):
                raise DeskError("only_undo")
            line.amount_paise = amount
            if name and line.party and normal(name) != normal(line.party.text):
                line.party = PartyRef(text=name)
                self._same_person(draft, line)
            if draft == before:
                raise DeskError("nothing_changed")
            words = f"{name or ''} {amount // 100}".strip()
            return self._show_fixes(
                store, words, [draft], client_id=client_id, channel="app_text", spoken_at=self._now()).cards[0]

    def _write_down(
        self, words: str, heard: Heard, drafts: list[Draft], *, client_id: str, channel: str, spoken_at: datetime,
    ) -> Reaction:
        with self._open() as store:
            utterance = store.add_utterance(client_id, channel, spoken_at, words, heard.model_dump_json())
            if utterance is None:
                row = store.utterance(client_id)
                assert row
                return self._repeat(store, row)
            facts = _facts(store, spoken_at)
            cards = []
            for position, draft in enumerate(drafts):
                for line in draft.lines:
                    settle.settle(line, facts)
                draft_id = store.add_draft(utterance, position, draft.model_dump_json())
                row = store.draft(draft_id)
                assert row
                cards.append(self._card(store, row, facts))
            reply = self._answer(store, heard.question, words, facts) if heard.question else ()
        if not cards and not reply and heard.intent not in (Intent.CONFIRM, Intent.REJECT, Intent.CORRECTION):
            reply = (phrase("not_understood"),)
        return Reaction(words, heard.intent, tuple(cards), reply)

    def hear_day(self, audio: bytes, mime: str, language: str | None, *, client_id: str, spoken_at: datetime) -> Reaction:
        """A whole day in one recording. Each thing becomes its own card, and each card needs its own yes."""
        if earlier := self.already_heard(f"{client_id}-0"):
            rest = (self.already_heard(f"{client_id}-{n}") for n in range(1, MAX_DAY_LINES))
            return self._whole_day([earlier, *(r for r in rest if r)], [])
        lines, raw = self._provider.split_day(audio, mime, self.names(), language)
        heard = [_only_said(line, raw) for line in lines[:MAX_DAY_LINES]]
        with ThreadPoolExecutor(3) as pool:
            understood = list(pool.map(lambda line: self._understand(line, spoken_at), heard))
        reactions = [
            self._write_down(
                line, meaning, [d for d in drafts if not _is_talk(d)],
                client_id=f"{client_id}-{n}", channel="app_voice", spoken_at=spoken_at,
            )
            for n, (line, (meaning, drafts)) in enumerate(zip(heard, understood, strict=True))
        ]
        return self._whole_day(reactions, lines[MAX_DAY_LINES:])

    @staticmethod
    def _whole_day(reactions: list[Reaction], too_many: list[str]) -> Reaction:
        cards = tuple(card for r in reactions for card in r.cards)
        # A greeting that made no card is fine. A line with money in it must not go missing quietly.
        missed = [r.words for r in reactions if not r.cards and re.search(r"\d", r.words)] + too_many
        reply = [phrase("day_cards", count=len(cards))] if cards else []
        reply += [phrase("day_missed", words=" ".join(missed))] if missed else []
        words = " ".join(r.words for r in reactions)
        return Reaction(words, Intent.RECORD, cards, tuple(reply) or (phrase("not_understood"),))

    def first_names(self, words: str, *, client_id: str) -> Reaction:
        """Who already owes the shop, said in one go when the khata is new. One card for each person."""
        if repeat := self.already_heard(client_id):
            return repeat
        now = self._now()
        drafts = [Draft(lines=[line], spoken_at=now) for line in read_names(words)]
        if not drafts:
            return Reaction(words, Intent.UNCLEAR, reply=(phrase("names_how"),))
        heard = Heard(intent=Intent.RECORD)
        return self._write_down(words, heard, drafts, client_id=client_id, channel="app_text", spoken_at=now)

    def read_bill(self, file: bytes, mime: str, pages: int, *, client_id: str, shop: str, owner: str) -> Reaction:
        """A photo or PDF in, one card out. The file itself is not kept."""
        if repeat := self.already_heard(client_id):
            return repeat
        bill = self._provider.read_bill(file, mime, pages, client_id)
        now = self._now()
        draft = to_draft(bill, shop=shop, owner=owner, today=shop_day(now), read_at=now)
        words = bill.words or "?"
        with self._open() as store:
            kept = "{}" if bill.kind is BillKind.STATEMENT else bill.model_dump_json()  # the other rows are nobody's business
            utterance = store.add_utterance(client_id, "bill", now, words, kept)
            if utterance is None:
                row = store.utterance(client_id)
                assert row
                return self._repeat(store, row)
            if bill.kind is BillKind.STATEMENT:
                papers = [
                    (paper, d) for paper, sure in to_papers(bill.statement or [])
                    if (d := messages.to_card(
                        paper, f"{paper.name} {paper.amount_text} {paper.date_text}", shop=shop, owner=owner,
                        today=shop_day(now), read_at=now, linked=False, sure=sure))
                ]
                shown, others = self._from_papers(store, utterance, papers, _facts(store, now))
                reply = tuple(others) if len(others) <= 3 else (phrase("stmt_others", count=len(others)),)
                return Reaction(words, Intent.RECORD, shown, reply or (() if shown else (phrase("msg_nothing"),)))
            if draft is None:
                paid = bill.payment == "paid" and bill.kind not in (None, "not_a_bill")
                return Reaction(words, Intent.UNCLEAR, reply=(phrase("bill_already_paid" if paid else "bill_not_read"),))
            facts = _facts(store, now)
            for line in draft.lines:
                settle.settle(line, facts)
            row = store.draft(store.add_draft(utterance, 0, draft.model_dump_json()))
            assert row
            return Reaction(words, Intent.RECORD, (self._card(store, row, facts),))

    def read_message(self, text: str, *, client_id: str, shop: str, owner: str) -> Reaction:
        """A pasted message. The message itself is not kept, only the cards made from it."""
        if repeat := self.already_heard(client_id):
            return repeat
        if messages.is_secret(text):
            return Reaction("", Intent.UNCLEAR, (), (phrase("msg_otp"),))
        safe, linked = messages.clean(text)
        found = self._provider.read_message(safe).papers[:messages.MOST]
        now = self._now()
        drafts = [
            (p, d) for p in found
            if (d := messages.to_card(p, safe, shop=shop, owner=owner, today=shop_day(now), read_at=now, linked=linked))
        ]
        summary = [f"{paper.name} {paper.amount_text}" for paper, _ in drafts]
        words = ", ".join(summary)[:200] or "?"
        with self._open() as store:
            utterance = store.add_utterance(client_id, "message", now, words, "{}")
            if utterance is None:
                row = store.utterance(client_id)
                assert row
                return self._repeat(store, row)
            shown, strangers = self._from_papers(store, utterance, drafts, _facts(store, now))
        reply = tuple(strangers) or (() if shown else (phrase("msg_nothing"),))
        return Reaction(words, Intent.RECORD, shown, reply)

    def in_my_language(self, text: str, lang: str) -> str | None:
        """The message in the shop's language, only to be read. None: it could not be shown safely."""
        safe, _ = messages.clean(text)
        source, mine = reading.language_of(safe), lang.partition("-")[0]
        if messages.is_secret(text) or source == mine or len(text) > reading.LONGEST:
            return None
        translated = self._provider.translate(
            safe, f"{source}-IN", f"{mine}-IN", roman=lang.endswith("Latn") and source == "en"
        ).strip()
        return translated if translated and reading.same_facts(safe, translated, mine) else None

    def _from_papers(
        self, store: ShopStore, utterance: UUID, papers: list[tuple[messages.Paper, Draft]], facts: Facts
    ) -> tuple[tuple[Card, ...], list[Phrase]]:
        """Cards for what the khata knows, and a sentence for each name it doesn't."""
        known = [Known(p.id, p.name) for p in facts.people]
        shown: list[Card] = []
        strangers: list[Phrase] = []
        for paper, draft in papers:
            line = draft.lines[0]
            assert isinstance(line, EntryLine | DueLine) and line.party
            if paper.kind in (messages.PaperKind.RECEIVED, messages.PaperKind.PAID) and not find(line.party.text, known).same:
                # A name the khata doesn't have is most likely a sale or an expense, so nothing is guessed.
                amount = line.amount_paise or line.amount_choices[0]
                strangers.append(phrase("msg_not_in_khata", name=line.party.text, amount=Rupees(amount)))
                continue
            settle.settle(line, facts)
            row = store.draft(store.add_draft(utterance, len(shown), draft.model_dump_json()))
            assert row
            shown.append(self._card(store, row, facts))
        return tuple(shown), strangers

    def _understand(self, words: str, spoken_at: datetime) -> tuple[Heard, list[Draft]]:
        words = rules.without_slip(words)
        try:
            heard = self._provider.understand(words)
        except ProviderDown:
            heard = rules.understand(words)
        drafts = to_drafts(heard, words, spoken_at)
        lines = [line for d in drafts for line in d.lines if isinstance(line, EntryLine)]
        for line in lines:
            doubt_when_money_moved(line)
        entries = [line for line in lines if wants_opinion(line)]
        agreed = [check_with_rules(line) for line in entries]
        unsure = [(line, same) for line, same in zip(entries, agreed, strict=True) if line.type]
        try:
            opinions = self._provider.movements([line.source_words or words for line, _ in unsure])
        except ProviderDown:
            opinions = []  # two signals already agree; the third is a bonus
        for (line, same), opinion in zip(unsure, opinions, strict=False):
            if opinion:
                check_with_prism(line, *opinion, agreed=same)
        no_type = [line for line in lines if line.type is None and not line.could_be]
        try:
            choices = self._provider.entry_types([line.source_words or words for line in no_type])
        except ProviderDown:
            choices = []  # the shopkeeper is asked, as before
        for line, choice in zip(no_type, choices, strict=False):
            if choice:
                settle_type(line, *choice)
        return heard, drafts

    # cards

    def _card(self, store: ShopStore, row: Row, facts: Facts | None = None) -> Card:
        draft = Draft.model_validate(row["payload"])
        return self._show_card(store, row, draft, facts or _facts(store, draft.spoken_at))

    def _show_card(self, store: ShopStore, row: Row, draft: Draft, facts: Facts) -> Card:
        old = [e for i in draft.replaces if (e := store.entry(i))]
        if row["status"] == "open":
            facts = _without(facts, old)
        question = self._first_question(draft, facts) if row["status"] == "open" else None
        balances: dict[str, int] = {}
        views = [_view(line, facts, balances, question is None and not draft.removes) for line in draft.lines]
        if draft.removes:
            views = [replace(v, notes=(phrase("card_remove"),)) for v in views]
        for i, was in enumerate(old if not draft.removes else []):
            line, note = draft.lines[i], was_phrase(was["type"], was["name"], was["amount"])
            if isinstance(line, EntryLine) and changed(line, was):
                views[i] = replace(views[i], notes=(note, *views[i].notes))
        warnings: tuple[Phrase, ...] = ()
        if row["status"] == "open":
            fake = (phrase("warn_link"),) if draft.bill and draft.bill.linked else ()  # said before any question
            warnings = (*fake, *(self._warnings(store, draft) if question is None else ()))
        return Card(
            id=row["id"], version=row["version"], status=row["status"], words=row["words"], lines=tuple(views),
            question=question, warnings=warnings, read_aloud=(*warnings, *_read_aloud(views, question, draft.removes)),
            goods=tuple(_goods(i) for i in draft.bill.items) if draft.bill else (),
            removes=draft.removes,
        )

    @staticmethod
    def _first_question(draft: Draft, facts: Facts) -> Question | None:
        if draft.removes:
            return None
        return next((q for line in draft.lines if (q := settle.settle(line, facts))), None)

    def _warnings(self, store: ShopStore, draft: Draft) -> tuple[Phrase, ...]:
        amounts = [x.amount_paise for x in draft.lines if isinstance(x, EntryLine) and x.amount_paise]
        most = max(amounts, default=0)
        found: list[Phrase] = []
        if not draft.removes and most >= BIG and most >= BIG_TIMES * store.usual_amount():
            found.append(phrase("warn_big", amount=Rupees(most)))
        if draft.replaces:
            return tuple(found)  # it is written already, and that is the point
        window = SAME_BILL_WINDOW if draft.bill else SAME_ENTRY_WINDOW
        if draft.bill and draft.bill.number and store.bill_saved(draft.bill.issuer, draft.bill.number):
            return (phrase("warn_same_bill"),)
        amount = draft.lines[0].amount_paise if isinstance(draft.lines[0], EntryLine | DueLine) else None
        if draft.bill and amount and (last := store.last_bill(draft.bill.issuer)) and abs(amount - last) * 2 > last:
            found.append(phrase("warn_bill_differs", amount=Rupees(last)))
        for line in draft.lines:
            if draft.bill and isinstance(line, EntryLine | DueLine) and line.due_day and line.due_day < shop_day(self._now()):
                found.append(phrase("warn_old_due"))
            if isinstance(line, EntryLine) and line.type and line.amount_paise:
                party = line.party.id if line.party else None
                new = line.party is not None and party is None
                if not new and store.written_since(line.type, party, line.amount_paise, self._now() - window):
                    person = store.person(party) if party else None
                    same = phrase("warn_twice")
                    if draft.bill and person:
                        money = moves_money(line.type)
                        same = phrase("warn_money_said" if money else "warn_bill_said", name=person["name"],
                                      amount=Rupees(line.amount_paise))
                    found.append(same)
                if line.cheque:
                    found.append(phrase("warn_cheque"))
                if line.type is E.DAILY_SALES:
                    found.append(phrase("warn_sales"))
        return tuple(found)

    def open_cards(self) -> list[Card]:
        with self._open() as store:
            cards = []
            facts = None
            for row in store.open_drafts():
                draft = Draft.model_validate(row["payload"])
                # Balances and the last count are shared, but "kal" belongs to the day of each recording.
                if facts is None:
                    facts = _facts(store, draft.spoken_at)
                else:
                    facts = replace(facts, today=shop_day(draft.spoken_at), spoken_at=draft.spoken_at)
                cards.append(self._show_card(store, row, draft, facts))
            return cards

    def cards(self, draft_ids: list[UUID]) -> dict[UUID, Card]:
        """Cards as they were written, for looking back at a call."""
        with self._open() as store:
            facts = _facts(store, self._now()) if draft_ids else None
            rows = [row for draft_id in draft_ids if (row := store.draft(draft_id))]
            return {row["id"]: self._card(store, row, facts) for row in rows}

    def _open_draft(self, store: ShopStore, draft_id: UUID, version: int) -> Row:
        row = store.draft(draft_id, lock=True)
        if row is None:
            raise DeskError("not_found")
        if row["status"] != "open":
            raise DeskError("already_closed")
        if row["version"] != version:
            raise DeskError("changed_elsewhere")
        return row

    def answer(self, draft_id: UUID, version: int, words: str) -> tuple[Card, bool]:
        """Answer the card's question, or fix the card when it has none. False: not understood."""
        with self._open() as store:
            row = self._open_draft(store, draft_id, version)
            draft = Draft.model_validate(row["payload"])
            facts = _facts(store, draft.spoken_at)
            understood = False
            for line in draft.lines if not draft.removes else ():
                if question := settle.settle(line, facts):
                    understood = settle.answer(line, question, words, facts) or settle.fix(line, words)
                    self._same_person(draft, line)
                    break
            else:
                if len(draft.lines) == 1 and not draft.removes:
                    understood = settle.fix(draft.lines[0], words)
            if understood:
                for line in draft.lines:
                    settle.settle(line, facts)
                store.save_draft(draft_id, draft.model_dump_json())
            return self._reload(store, draft_id), understood

    def reply(self, draft_id: UUID, version: int, words: str) -> Reacted:
        """A spoken reply to a card. A clear yes or no closes it, but only when nothing is left to ask."""
        said = read_reply(words)
        with self._open() as store:
            card = self._card(store, self._open_draft(store, draft_id, version))
        if card.removes and is_remove(words):  # "Hata doon?" "Hata do."
            said = Reply.YES
        if said is not Reply.UNCLEAR and card.question is None:
            done = self.confirm(draft_id, version, "app_voice") if said is Reply.YES else self.reject(draft_id)
            return Reacted(None, True, done)
        after, understood = self.answer(draft_id, version, words)
        return Reacted(after, understood)

    @staticmethod
    def _same_person(draft: Draft, changed: Line) -> None:
        """A part-paid sale is about one person, so ask who it is only once."""
        if isinstance(changed, EntryLine) and changed.party:
            for line in draft.lines:
                if isinstance(line, EntryLine) and line.party:
                    line.party = changed.party.model_copy()

    def set_pot(self, draft_id: UUID, version: int, bank: bool) -> Card:
        with self._open() as store:
            row = self._open_draft(store, draft_id, version)
            draft = Draft.model_validate(row["payload"])
            for line in draft.lines:
                if isinstance(line, EntryLine):
                    line.pot, line.pot_said = (Pot.BANK if bank else Pot.CASH), True
            store.save_draft(draft_id, draft.model_dump_json())
            return self._reload(store, draft_id)

    def _reload(self, store: ShopStore, draft_id: UUID) -> Card:
        row = store.draft(draft_id)
        assert row
        return self._card(store, row)

    def cash_difference(self) -> Card | None:
        """At day close, when the box and the khata differ: a card to write the difference. None: nothing to say.

        Without today's sales the difference means nothing, so nothing is offered."""
        with self._open() as store:
            counts = store.last_counts()
            now = self._now()
            today = shop_day(now)
            if len(counts) < 2 or counts[0].day != today or today not in store.sales_days(today):
                return None
            last, before = counts
            moved = store.moved_since(before.at)[0] - store.moved_since(last.at)[0]
            off = last.cash - before.cash - moved
            if not off:
                return None
            line = EntryLine(
                type=E.COUNT_ADJUSTMENT, type_checked=True, amount_paise=abs(off), positive=off > 0, pot_said=True,
                at=last.at, in_last_count=True,  # the count already has it
            )
            draft = Draft(lines=[line], spoken_at=now)
            words = f"₹{abs(off) // 100}"
            utterance = store.add_utterance(f"difference-{last.id}", "browser_call", now, words, "{}")
            if utterance is None:
                return None  # offered once for this count, and that is enough
            row = store.draft(store.add_draft(utterance, 0, draft.model_dump_json()))
            assert row
            return self._card(store, row)

    # save

    def confirm(self, draft_id: UUID, version: int, via: str) -> tuple[Phrase, ...]:
        """Save every line or none. Sending it twice saves once."""
        with self._open() as store:
            store.lock()
            row = store.draft(draft_id, lock=True)
            if row is None:
                raise DeskError("not_found")
            if row["status"] == "confirmed":
                return (phrase("saved"),)
            row = self._open_draft(store, draft_id, version)
            draft = Draft.model_validate(row["payload"])
            facts = _facts(store, draft.spoken_at)
            if self._first_question(draft, facts):
                raise DeskError("not_clear_yet")
            if draft.replaces:
                old = [e for i in draft.replaces if (e := store.entry(i))]
                if len(old) != len(draft.replaces) or any(e["reversed_by"] for e in old):
                    raise DeskError("already_closed")
                store.close_draft(draft_id, "confirmed")  # first, so that only its sisters are put away below
                self._undo(store, old, via)
                for sister in store.drafts_of(row["utterance_id"]):
                    if sister["status"] == "open":
                        store.close_draft(sister["id"], "rejected")
                if draft.removes:
                    return (phrase("undone"),)

            after: Phrase | None = None
            created: dict[str, UUID] = {}
            for number, line in enumerate(draft.lines, start=1):
                after = self._save_line(store, line, draft_id, number, facts, via, created) or after
            self._save_goods(store, draft, draft_id, facts)
            store.close_draft(draft_id, "confirmed")
            return (phrase("saved_with", then=after),) if after else (phrase("saved"),)

    @staticmethod
    def _save_goods(store: ShopStore, draft: Draft, draft_id: UUID, facts: Facts) -> None:
        """Goods on a bill came in, which is what shows later whether they sell fast."""
        for bought in draft.bill.items if draft.bill else []:
            item = store.item(bought.name, " ".join(key(w) for w in bought.name.split()))
            store.add_stock_event(
                item, "arrived", bought.quantity, facts.spoken_at, draft_id, _price(bought.price_paise, bought.price_unit))

    def _party_id(self, store: ShopStore, ref: PartyRef | None, created: dict[str, UUID]) -> UUID | None:
        if ref is None:
            return None
        if ref.id:
            return ref.id
        name = normal(ref.text)
        if name not in created:
            created[name] = store.add_person(ref.text)
        return created[name]

    def _save_line(
        self, store: ShopStore, line: Line, draft_id: UUID, number: int, facts: Facts, via: str, created: dict[str, UUID]
    ) -> Phrase | None:
        if isinstance(line, StockLine):
            item = store.item(line.item, " ".join(key(w) for w in line.item.split()))
            store.add_stock_event(
                item, line.type.value, line.quantity, facts.spoken_at, draft_id, _price(line.price_paise, line.price_unit))
            if line.order:
                store.add_order(item, line.quantity)
            return None
        assert line.amount_paise is not None
        if isinstance(line, CountLine):
            return self._save_count(store, line.amount_paise, draft_id, facts)

        party = self._party_id(store, line.party, created)
        if isinstance(line, DueLine):
            assert party
            self._save_due(store, line, party, draft_id, number, facts, via)
            return None

        assert line.type
        at = settle.happened_at(line, facts)
        entry = NewEntry(line.type, line.amount_paise, entry_effect(line), party, at, line.day or facts.today)
        entry_id = store.add_entry(entry, user_id=self._user, via=via, draft_id=draft_id, line_no=number)
        if party is None:
            return None
        if role := ROLE_FOR.get(line.type):
            store.add_role(party, role)
        paying = line.positive is False if line.type is E.OPENING_BALANCE else CREDIT_WITH_DATE.get(line.type)
        if paying is not None and line.repeat and line.repeat.times:
            for day, amount in parts(line, facts):
                store.add_due(party_id=party, to_pay=paying, amount=amount, day=day, words=None, entry_id=entry_id)
        elif paying is not None and (line.due_day or line.due_text):
            store.add_due(
                party_id=party, to_pay=paying, amount=line.amount_paise, day=line.due_day,
                words=line.due_text, entry_id=entry_id,
            )
        person = store.person(party)
        assert person
        return balance_phrase(person["name"], int(person["balance"]))

    def _save_count(self, store: ShopStore, cash: int, draft_id: UUID, facts: Facts) -> Phrase | None:
        expected = expected_cash(store)
        store.add_count(cash=cash, bank=None, expected=expected, at=facts.spoken_at, day=facts.today, draft_id=draft_id)
        if expected is None:
            return None
        # The difference is shown, never explained away and never blamed on anyone.
        return phrase("count_matches") if expected == cash else phrase("count_off", amount=Rupees(abs(expected - cash)))

    def _save_due(
        self, store: ShopStore, line: DueLine, party: UUID, draft_id: UUID, number: int, facts: Facts, via: str
    ) -> None:
        assert line.amount_paise is not None
        person = facts.person(party)
        balance = person.balance if person else 0
        known = max(0, -balance if line.to_pay else balance)
        entry_id = None
        total = settle.parts_total(line, known)
        if line.add_to_khata and known < total:
            missing = total - known
            opening = NewEntry(
                E.OPENING_BALANCE, missing, effect(E.OPENING_BALANCE, missing, positive=not line.to_pay), party,
                facts.spoken_at, facts.today,
            )
            entry_id = store.add_entry(opening, user_id=self._user, via=via, draft_id=draft_id, line_no=number)
        moved_from = None
        if not line.to_pay:
            # A new promise replaces the old one. If the old day had passed, that promise was broken.
            old = [d for d in still_open(store.open_dues(party), balance) if not d.to_pay and d.day]
            late = [d.id for d in old if d.day and d.day < facts.today]
            store.close_dues(late, "broken")
            store.close_dues([d.id for d in old if d.id not in late], "moved")
            moved_from = old[-1].id if old else None
        days = parts(line, facts) if line.repeat and line.repeat.times else [(line.due_day, line.amount_paise)]
        for day, amount in days:
            store.add_due(
                party_id=party, to_pay=line.to_pay, amount=amount, day=day, words=line.due_text,
                in_khata=line.add_to_khata is not False, entry_id=entry_id, moved_from=moved_from,
            )

    def reject(self, draft_id: UUID) -> tuple[Phrase, ...]:
        with self._open() as store:
            row = store.draft(draft_id, lock=True)
            if row is None:
                raise DeskError("not_found")
            if row["status"] == "confirmed":
                raise DeskError("already_closed")
            store.close_draft(draft_id, "rejected")
            store.delete_voice_of_rejected(draft_id)
        return (phrase("rejected"),)

    def reverse(self, entry_id: UUID, via: str) -> tuple[Phrase, ...]:
        """Undo by writing the opposite. Lines saved together are undone together."""
        with self._open() as store:
            store.lock()
            entry = store.entry(entry_id)
            if entry is None:
                raise DeskError("not_found")
            if entry["reverses"]:
                raise DeskError("already_an_undo")
            self._undo(store, self._saved_with(store, entry), via)
        return (phrase("undone"),)

    def _undo(self, store: ShopStore, entries: list[Row], via: str) -> None:
        for old in entries:
            # The same moment as the original, so a cash count in between is right either way.
            opposite = NewEntry(
                E(old["type"]), old["amount"], Effect(old["cash"], old["bank"], old["balance"]).reversed(),
                old["party_id"], old["happened_at"], old["shop_day"],
            )
            store.add_entry(opposite, user_id=self._user, via=via, reverses=old["id"])
            store.cancel_dues_of(old["id"])
        store.close_fixes_of([old["id"] for old in entries])

    # ask

    def _answer(self, store: ShopStore, question: HeardQuestion, words: str, facts: Facts) -> tuple[Phrase, ...]:
        kind = question.kind
        if question.party_text and kind in (QuestionKind.WHO_TO_PAY, QuestionKind.WHO_TO_ASK, QuestionKind.TOP_DEBTOR):
            kind = QuestionKind.BALANCE  # a question with a name in it is about that person
        known = [Known(p.id, p.name) for p in facts.people]
        if kind is QuestionKind.TOTAL_UDHAAR:  # "Imran par kul kitna bakaya hai?" is about Imran
            named = question.party_text or next((w for w in tokens(words) if find(w, known).same), None)
            if named and find(named, known).same:
                kind, question.party_text = QuestionKind.BALANCE, named
        if kind is QuestionKind.BALANCE and question.party_text:
            match = find(question.party_text, known)
            found = [p for pid in match.same if (p := facts.person(pid))]
            if not found:
                return (phrase("ans_unknown_person", name=question.party_text),)
            return tuple(balance_phrase(p.name, p.balance, now=False) for p in found)
        if kind is QuestionKind.TOTAL_UDHAAR:
            return (phrase("ans_total", amount=Rupees(sum(max(0, p.balance) for p in facts.people))),)
        if kind is QuestionKind.TOP_DEBTOR:
            top = max(facts.people, key=lambda p: p.balance, default=None)
            if top is None or top.balance <= 0:
                return (phrase("ans_total", amount=Rupees(0)),)
            return (phrase("ans_top", name=top.name, amount=Rupees(top.balance)),)
        if kind is QuestionKind.WHO_TO_PAY:
            pays = plan(store, facts.spoken_at).pays
            said = tuple(phrase("ans_pay", name=p.name, amount=Rupees(p.amount), day=p.day) for p in pays)
            return said or (phrase("ans_pay_none"),)
        if kind is QuestionKind.WHO_TO_ASK:
            people = store.people()
            dues = _dues_left(store, {p["id"]: int(p["balance"]) for p in people})
            first = rank(debtors(store, dues, people, facts.today), facts.today, plan(store, facts.spoken_at).gap or 0)[:1]
            return tuple(phrase("ans_ask", name=a.name, amount=Rupees(a.amount), why=why(a)) for a in first) or (
                phrase("ans_ask_none"),
            )
        if kind is QuestionKind.SPENT:
            since = _span_start(question.when_text, facts.today)
            return (phrase("ans_spent", day=since, amount=Rupees(store.spent_since(since))),)
        if kind is QuestionKind.MONEY_WENT:
            return week_phrases(money_week(store, facts.spoken_at))
        if kind is QuestionKind.CASH:
            cash = expected_cash(store)
            return (phrase("ans_cash_unknown") if cash is None else phrase("ans_cash", amount=Rupees(cash)),)
        if kind is QuestionKind.UNSUPPORTED and rules.asks_price(words):
            asked = set(keys(words))
            items = [e["name"] for e in store.stock_events() if set(e["match_key"].split()) <= asked]
            if items:
                kind, question.item_text = QuestionKind.LAST_ARRIVAL, max(items, key=len)
        if kind is QuestionKind.LAST_ARRIVAL and question.item_text:
            wanted = " ".join(key(w) for w in question.item_text.split())
            came = [e for e in store.stock_events() if e["type"] == "arrived" and e["match_key"] == wanted]
            if came:
                last = phrase("ans_arrival", item=question.item_text, day=shop_day(came[-1]["happened_at"]))
                priced = next((e for e in reversed(came) if e["price_paise"]), None)
                if priced is None:
                    return (last, phrase("ans_price_none")) if rules.asks_price(words) else (last,)
                rate = phrase("ans_price", day=shop_day(priced["happened_at"]), amount=Rupees(priced["price_paise"]),
                              unit=priced["price_unit"])
                return (rate,) if priced is came[-1] else (last, rate)
            return (phrase("ans_arrival_none", item=question.item_text),)
        store.add_unanswered(words)
        return (phrase("ans_unsupported"),)


def _price(paise: int | None, unit: str | None) -> tuple[int, str] | None:
    return (paise, unit) if paise and unit else None


def _span_start(words: str | None, today: date) -> date:
    said = {key(w) for w in (words or "").split()}
    if said & {"mahine", "mahina", "month"}:
        return today.replace(day=1)
    if said & {"hafte", "hafta", "vek", "week"} or not said:
        return today - timedelta(days=today.weekday())
    return parse_date(words or "", today, When.PAST).day or today
