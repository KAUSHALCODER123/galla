"""The evening call. A script in code: hello, unfinished cards, cash, tomorrow's money, stock, goodbye.

It says no name or amount before the shopkeeper agrees to talk, and it writes only through the desk.
"""
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel

from .core.amounts import parse_amount
from .core.phrase import Phrase, phrase
from .core.plan import Plan
from .core.reply import Reply, read_reply
from .core.script import key, keys
from .desk import Card, Desk, plan_phrases
from .understand.heard import Intent

MAX_OLD_CARDS = 2
MAX_UNCLEAR = 2


class Step(StrEnum):
    HELLO = "hello"
    OLD_CARDS = "old_cards"
    CASH = "cash"
    MORE = "more"
    STOCK = "stock"
    ENDED = "ended"


class CallState(BaseModel):
    step: Step = Step.HELLO
    card: UUID | None = None  # the card being talked about right now
    waiting: list[UUID] = []
    unclear: int = 0
    closing: bool = False  # the card is the cash difference, the last thing before stock
    written: list[UUID] = []  # cards that got a yes in this call


_BUSY = {key(w) for w in "baad customer grahak busy ruko later".split()}
_DONT_KNOW = {key(w) for w in "pata nahi gina baad".split()}
# "Nahi, bas", "bas itna hi", "aur kuch nahi": nothing more to write.
_ENOUGH = {key(w) for w in "bas nahi nahin na nai nothing".split()}
_WITH_ENOUGH = _ENOUGH | {
    key(w) for w in "sab theek sahi aur kuch itna itni hi abhi aaj ke liye ji bhai ho gaya hai else . , !".split()
}
_DISTRESS_WORDS = {key(w) for w in "suicide khudkushi aatmahatya".split()}
_DISTRESS_PHRASES = ("mar jaunga", "mar jaungi", "marna chahta", "marna chahti", "jina nahi",
                     "khatam kar lunga", "khatam kar lungi")


def in_distress(words: str) -> bool:
    said = " ".join(keys(words))
    if any(" ".join(key(w) for w in p.split()) in said for p in _DISTRESS_PHRASES):
        return True
    return bool(_DISTRESS_WORDS & set(said.split()))


def nothing_more(words: str) -> bool:
    said = set(keys(words))
    return not said or read_reply(words) is Reply.NO or (bool(said & _ENOUGH) and said <= _WITH_ENOUGH)


class EveningCall:
    def __init__(self, desk: Desk, current_plan: Callable[[], Plan], now: Callable[[], datetime], owner: str,
                 tip: Callable[[], Phrase | None]) -> None:
        self._desk = desk
        self._plan = current_plan
        self._now = now
        self._owner = owner
        self._tip = tip

    def hello(self) -> tuple[CallState, tuple[Phrase, ...]]:
        return CallState(), (phrase("call_hello", name=self._owner),)

    def turn(self, state: CallState, words: str) -> tuple[Phrase, ...]:
        """Takes what the shopkeeper said, moves the call on, and returns what to say next."""
        if in_distress(words):
            state.step, state.card = Step.ENDED, None
            return (phrase("call_distress"),)
        if state.step is Step.HELLO:
            return self._hello(state, words)
        if state.card:
            return self._about_card(state, words)
        if state.step is Step.CASH:
            return self._cash(state, words)
        if nothing_more(words):
            return self._next(state)
        return self._listen(state, words)

    def _hello(self, state: CallState, words: str) -> tuple[Phrase, ...]:
        said = set(keys(words))
        reply = read_reply(words)
        agreed = reply is Reply.YES or bool(said & {"bolo", "boliye", "bol"})
        if reply is Reply.NO or said & _BUSY:
            state.step = Step.ENDED
            return (phrase("call_later"),)
        if not agreed:
            return self._unclear(state, phrase("call_repeat_hello"), phrase("call_later"))
        state.unclear = 0
        state.step = Step.OLD_CARDS
        state.waiting = [c.id for c in self._desk.open_cards()[:MAX_OLD_CARDS]]
        return self._next_old_card(state)

    def _unclear(self, state: CallState, again: Phrase, give_up: Phrase) -> tuple[Phrase, ...]:
        state.unclear += 1
        if state.unclear > MAX_UNCLEAR:
            state.step = Step.ENDED
            return (give_up,)
        return (again,)

    def _next_old_card(self, state: CallState) -> tuple[Phrase, ...]:
        while state.waiting:
            wanted = state.waiting.pop(0)
            card = next((c for c in self._desk.open_cards() if c.id == wanted), None)
            if card:
                state.card = card.id
                first, *rest = card.read_aloud
                return (phrase("call_draft", then=first), *rest)
        state.step = Step.CASH
        return (phrase("call_cash"),)

    def _cash(self, state: CallState, words: str) -> tuple[Phrase, ...]:
        if parse_amount(words) is None:
            reaction = self._hear(words)
            if reaction:
                state.card = reaction[0].id
                return reaction[0].read_aloud
            if set(keys(words)) & _DONT_KNOW or state.unclear >= MAX_UNCLEAR:
                state.unclear, state.step = 0, Step.MORE
                return (*plan_phrases(self._plan()), phrase("call_more"))
            state.unclear += 1
            return (phrase("call_cash_again"),)
        cards = self._hear(f"galle mein {words}")
        state.card = cards[0].id
        return cards[0].read_aloud

    def _hear(self, words: str) -> tuple[Card, ...]:
        return self._desk.hear(words, client_id=f"call-{uuid4()}", channel="browser_call", spoken_at=self._now()).cards

    def _listen(self, state: CallState, words: str) -> tuple[Phrase, ...]:
        reaction = self._desk.hear(words, client_id=f"call-{uuid4()}", channel="browser_call", spoken_at=self._now())
        if reaction.cards:
            state.unclear = 0
            state.card = reaction.cards[0].id
            state.waiting = [c.id for c in reaction.cards[1:]]
            return (*reaction.reply, *reaction.cards[0].read_aloud)
        if reaction.intent is Intent.CONFIRM:
            return (phrase("call_more"),)
        if reaction.intent in (Intent.UNCLEAR, Intent.REJECT):
            state.unclear += 1
            if state.unclear > MAX_UNCLEAR:
                state.unclear = 0
                return self._next(state)
        return (*reaction.reply, phrase("call_more"))

    def _about_card(self, state: CallState, words: str) -> tuple[Phrase, ...]:
        card = next((c for c in self._desk.open_cards() if c.id == state.card), None)
        if card is None:
            state.card = None
            return self._after_card(state)
        reply = read_reply(words)
        if card.question is None and reply is Reply.YES:
            said = self._desk.confirm(card.id, card.version, "browser_call")
            state.written.append(card.id)
            state.card, state.unclear = None, 0
            return (*said, *self._after_card(state))
        if card.question is None and reply is Reply.NO:
            said = self._desk.reject(card.id)
            state.card, state.unclear = None, 0
            return (*said, *self._after_card(state))
        changed, understood = self._desk.answer(card.id, card.version, words)
        if understood:
            state.unclear = 0
            return changed.read_aloud
        state.unclear += 1
        if state.unclear > MAX_UNCLEAR:
            state.card, state.unclear = None, 0
            return (phrase("call_left_draft"), *self._after_card(state))
        return card.read_aloud if card.question else (phrase("say_yes_or_no"),)

    def _after_card(self, state: CallState) -> tuple[Phrase, ...]:
        """Something may have been written, so work tomorrow out again before saying it."""
        if state.step is Step.OLD_CARDS:
            return self._next_old_card(state)
        if state.waiting:
            wanted = state.waiting.pop(0)
            card = next((c for c in self._desk.open_cards() if c.id == wanted), None)
            if card:
                state.card = card.id
                return card.read_aloud
        if state.closing:
            state.closing = False
            return self._next(state)
        if state.step is Step.CASH:
            state.step = Step.MORE
        if state.step is Step.STOCK:
            return self._next(state)
        return (*plan_phrases(self._plan()), phrase("call_more"))

    def _next(self, state: CallState) -> tuple[Phrase, ...]:
        if state.step is Step.MORE:
            if card := self._desk.cash_difference():
                state.card, state.closing = card.id, True
                return card.read_aloud
            state.step = Step.STOCK
            return (phrase("call_stock"),)
        state.step = Step.ENDED
        tip = self._tip()
        return (tip, phrase("call_bye")) if tip else (phrase("call_bye"),)
