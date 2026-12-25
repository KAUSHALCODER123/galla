"""The desk every channel goes through: propose, answer, confirm, reject, reverse, ask.

Slow provider calls happen before a database transaction opens, never inside one.
"""
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from .core.calls import Schedule, next_ring
from .core.dates import When, parse_date, shop_day
from .core.entries import NEEDS_PARTY, ROLE_FOR, Effect, EntryType, Pot, effect, moves_money
from .core.names import Known, find, normal
from .core.phrase import Phrase, Rupees, phrase
from .core.plan import Ask, Debtor, Due, Order, Plan, Reason, make_plan, rank, still_open
from .core.reply import Reply, read_reply
from .core.script import key
from .core.tips import Shop as TipFacts
from .core.tips import Tip, tip
from .core.week import Moved, Week, first_day, week
from .providers.base import Provider, ProviderDown
from .store.shop import NewEntry, Row, ShopStore
from .understand import message as messages
from .understand import rules, settle
from .understand.bill import to_draft
from .understand.heard import Heard, HeardQuestion, Intent, QuestionKind
from .understand.lines import CountLine, Draft, DueLine, EntryLine, Line, PartyRef, StockLine, to_drafts
from .understand.second_opinion import check_with_prism, check_with_rules, wants_opinion
from .understand.settle import Facts, Person, Question

E = EntryType
SAME_ENTRY_WINDOW = timedelta(minutes=10)
MAX_DAY_LINES = 30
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


def debtors(store: ShopStore, dues: dict[UUID, list[Due]], people: list[Row]) -> list[Debtor]:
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
            dont_remind=p["dont_remind"],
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
        people=debtors(store, dues, people),
        names={p["id"]: p["name"] for p in people},
        dues=[d for left in dues.values() for d in left],
        orders=[Order(o["item_id"], o["name"], o["quantity"]) for o in store.open_orders()],
    )


def money_week(store: ShopStore, now: datetime) -> Week | None:
    today = shop_day(now)
    since = first_day(today)
    moved = [Moved(E(r["type"]), r["money"], r["amount"]) for r in store.moved_by_type(since)]
    return week(moved, today, store.began(), store.sales_days(since))


def tip_today(store: ShopStore, now: datetime) -> Tip | None:
    today = shop_day(now)
    people = {p["id"]: p for p in store.people()}
    dues = _dues_left(store, {pid: int(p["balance"]) for pid, p in people.items()})
    facts = TipFacts(
        bought=[(e["name"], shop_day(e["happened_at"])) for e in store.stock_events() if e["type"] == "arrived"],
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


def _view(line: Line, facts: Facts, balances: dict[str, int], ready: bool) -> LineView:
    notes: list[Phrase] = []
    if isinstance(line, StockLine):
        if line.quantity:
            notes.append(phrase("card_quantity", quantity=line.quantity))
        if line.order:
            notes.append(phrase("card_to_order"))
        return LineView(line, phrase(f"did_{line.type.value}", item=line.item), None, tuple(notes), None)
    if isinstance(line, CountLine):
        return LineView(line, phrase("did_count"), line.amount_paise, (), None)

    name = _name(line.party, facts)
    has_khata = isinstance(line, DueLine) or line.type in NEEDS_PARTY
    if has_khata and line.party and line.party.printed and line.party.is_new:
        notes.append(phrase("card_new_name"))
    if line.due_day:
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
    after = None
    if ready and line.party and line.amount_paise:
        person = facts.person(line.party.id)
        who = normal(name)
        balances[who] = balances.get(who, person.balance if person else 0) + entry_effect(line).balance
        after = balance_phrase(name, balances[who])
    return LineView(line, title, line.amount_paise, tuple(notes), after)


def _read_aloud(views: list[LineView], question: Question | None) -> tuple[Phrase, ...]:
    if question:
        return (question.ask,)
    said: list[Phrase] = []
    for view in views:
        if isinstance(view.line, StockLine):
            said.append(phrase("read_order" if view.line.order else "read_stock", what=view.title))
        elif isinstance(view.line, CountLine):
            said.append(phrase("read_count", amount=Rupees(view.amount or 0)))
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
        heard, drafts = self._understand(words, spoken_at)
        return self._write_down(words, heard, drafts, client_id=client_id, channel=channel, spoken_at=spoken_at)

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

    def read_bill(self, file: bytes, mime: str, pages: int, *, client_id: str, shop: str, owner: str) -> Reaction:
        """A photo or PDF in, one card out. The file itself is not kept."""
        if repeat := self.already_heard(client_id):
            return repeat
        bill = self._provider.read_bill(file, mime, pages, client_id)
        now = self._now()
        draft = to_draft(bill, shop=shop, owner=owner, today=shop_day(now), read_at=now)
        words = bill.words or "?"
        with self._open() as store:
            utterance = store.add_utterance(client_id, "bill", now, words, bill.model_dump_json())
            if utterance is None:
                row = store.utterance(client_id)
                assert row
                return self._repeat(store, row)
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
        with self._open() as store:
            facts = _facts(store, now)
            known = [Known(p.id, p.name) for p in facts.people]
            cards, strangers, summary = [], [], []
            for paper, draft in drafts:
                line = draft.lines[0]
                assert isinstance(line, EntryLine | DueLine) and line.party
                summary.append(f"{line.party.text} {paper.amount_text}")
                if paper.kind in (messages.PaperKind.RECEIVED, messages.PaperKind.PAID) and not find(line.party.text, known).same:
                    # A name the khata doesn't have is most likely a sale or an expense, so nothing is guessed.
                    strangers.append(phrase("msg_not_in_khata", name=line.party.text, amount=Rupees(line.amount_paise or 0)))
                else:
                    cards.append(draft)
            words = ", ".join(summary)[:200] or "?"
            utterance = store.add_utterance(client_id, "message", now, words, "{}")
            if utterance is None:
                row = store.utterance(client_id)
                assert row
                return self._repeat(store, row)
            shown = []
            for position, draft in enumerate(cards):
                for line in draft.lines:
                    settle.settle(line, facts)
                row = store.draft(store.add_draft(utterance, position, draft.model_dump_json()))
                assert row
                shown.append(self._card(store, row, facts))
        reply = tuple(strangers) or (() if shown else (phrase("msg_nothing"),))
        return Reaction(words, Intent.RECORD, tuple(shown), reply)

    def _understand(self, words: str, spoken_at: datetime) -> tuple[Heard, list[Draft]]:
        try:
            heard = self._provider.understand(words)
        except ProviderDown:
            heard = rules.understand(words)
        drafts = to_drafts(heard, words, spoken_at)
        entries = [line for d in drafts for line in d.lines if isinstance(line, EntryLine) and wants_opinion(line)]
        agreed = [check_with_rules(line) for line in entries]
        unsure = [(line, same) for line, same in zip(entries, agreed, strict=True) if line.type]
        try:
            opinions = self._provider.movements([line.source_words or words for line, _ in unsure])
        except ProviderDown:
            opinions = []  # two signals already agree; the third is a bonus
        for (line, same), opinion in zip(unsure, opinions, strict=False):
            if opinion:
                check_with_prism(line, *opinion, agreed=same)
        return heard, drafts

    # cards

    def _card(self, store: ShopStore, row: Row, facts: Facts | None = None) -> Card:
        draft = Draft.model_validate(row["payload"])
        facts = facts or _facts(store, draft.spoken_at)
        question = self._first_question(draft, facts) if row["status"] == "open" else None
        balances: dict[str, int] = {}
        views = [_view(line, facts, balances, question is None) for line in draft.lines]
        warnings: tuple[Phrase, ...] = ()
        if row["status"] == "open":
            fake = (phrase("warn_link"),) if draft.bill and draft.bill.linked else ()  # said before any question
            warnings = (*fake, *(self._warnings(store, draft) if question is None else ()))
        return Card(
            id=row["id"], version=row["version"], status=row["status"], words=row["words"], lines=tuple(views),
            question=question, warnings=warnings, read_aloud=(*warnings, *_read_aloud(views, question)),
            goods=tuple(f"{i.name}, {i.quantity}" if i.quantity else i.name for i in draft.bill.items) if draft.bill else (),
        )

    @staticmethod
    def _first_question(draft: Draft, facts: Facts) -> Question | None:
        return next((q for line in draft.lines if (q := settle.settle(line, facts))), None)

    def _warnings(self, store: ShopStore, draft: Draft) -> tuple[Phrase, ...]:
        found: list[Phrase] = []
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
                if line.type is E.DAILY_SALES:
                    found.append(phrase("warn_sales"))
        return tuple(found)

    def open_cards(self) -> list[Card]:
        with self._open() as store:
            return [self._card(store, row) for row in store.open_drafts()]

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
            for line in draft.lines:
                if question := settle.settle(line, facts):
                    understood = settle.answer(line, question, words, facts) or settle.fix(line, words)
                    self._same_person(draft, line)
                    break
            else:
                if len(draft.lines) == 1:
                    understood = settle.fix(draft.lines[0], words)
            if understood:
                for line in draft.lines:
                    settle.settle(line, facts)
                store.save_draft(draft_id, draft.model_dump_json())
            return self._reload(store, draft_id), understood

    def reply(self, draft_id: UUID, version: int, words: str) -> Reacted:
        """A spoken reply to a card. A clear yes or no closes it, but only when nothing is left to ask."""
        said = read_reply(words)
        if said is not Reply.UNCLEAR:
            with self._open() as store:
                ready = self._card(store, self._open_draft(store, draft_id, version)).question is None
            if ready:
                done = self.confirm(draft_id, version, "app_voice") if said is Reply.YES else self.reject(draft_id)
                return Reacted(None, True, done)
        card, understood = self.answer(draft_id, version, words)
        return Reacted(card, understood)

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
            store.add_stock_event(item, "arrived", bought.quantity, facts.spoken_at, draft_id)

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
            store.add_stock_event(item, line.type.value, line.quantity, facts.spoken_at, draft_id)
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
        if line.type in CREDIT_WITH_DATE and (line.due_day or line.due_text):
            store.add_due(
                party_id=party, to_pay=CREDIT_WITH_DATE[line.type], amount=line.amount_paise, day=line.due_day,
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
        if line.add_to_khata and known < line.amount_paise:
            missing = line.amount_paise - known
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
        store.add_due(
            party_id=party, to_pay=line.to_pay, amount=line.amount_paise, day=line.due_day, words=line.due_text,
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
            for old in store.entries_of_draft(entry["draft_id"]) if entry["draft_id"] else [entry]:
                if old["reversed_by"]:
                    continue
                # The same moment as the original, so a cash count in between is right either way.
                opposite = NewEntry(
                    E(old["type"]), old["amount"], Effect(old["cash"], old["bank"], old["balance"]).reversed(),
                    old["party_id"], old["happened_at"], old["shop_day"],
                )
                store.add_entry(opposite, user_id=self._user, via=via, reverses=old["id"])
                store.cancel_dues_of(old["id"])
        return (phrase("undone"),)

    # ask

    def _answer(self, store: ShopStore, question: HeardQuestion, words: str, facts: Facts) -> tuple[Phrase, ...]:
        kind = question.kind
        if question.party_text and kind in (QuestionKind.WHO_TO_PAY, QuestionKind.WHO_TO_ASK, QuestionKind.TOP_DEBTOR):
            kind = QuestionKind.BALANCE  # a question with a name in it is about that person
        if kind is QuestionKind.BALANCE and question.party_text:
            match = find(question.party_text, [Known(p.id, p.name) for p in facts.people])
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
            first = rank(debtors(store, dues, people), facts.today, plan(store, facts.spoken_at).gap or 0)[:1]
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
        if kind is QuestionKind.LAST_ARRIVAL and question.item_text:
            wanted = " ".join(key(w) for w in question.item_text.split())
            days = [e["happened_at"] for e in store.stock_events() if e["type"] == "arrived" and e["match_key"] == wanted]
            if days:
                return (phrase("ans_arrival", item=question.item_text, day=shop_day(days[-1])),)
            return (phrase("ans_arrival_none", item=question.item_text),)
        store.add_unanswered(words)
        return (phrase("ans_unsupported"),)


def _span_start(words: str | None, today: date) -> date:
    said = {key(w) for w in (words or "").split()}
    if said & {"mahine", "mahina", "month"}:
        return today.replace(day=1)
    if said & {"hafte", "hafta", "vek", "week"} or not said:
        return today - timedelta(days=today.weekday())
    return parse_date(words or "", today, When.PAST).day or today
