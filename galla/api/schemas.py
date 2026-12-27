"""What the web app sends and receives. web/src/api-types.ts is generated from these."""
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..say import Lang, Spoken

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Pin = Annotated[str, StringConstraints(pattern=r"^\d{4,6}$")]
Phone = Annotated[str, StringConstraints(pattern=r"^[6-9]\d{9}$")]
Words = Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)]
ClientId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{8,64}$")]
# How long ago it was said. An age survives a phone with the wrong clock; a time would not.
Age = Annotated[int, Field(ge=0, le=14 * 24 * 3600)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewShop(_In):
    shop: Name
    owner: Name
    phone: Phone
    pin: Pin
    language: Lang
    voice_ok: bool
    data_ok: Literal[True]


class Login(_In):
    phone: Phone
    pin: Pin


class DemoStart(_In):
    language: Lang
    empty: bool = False


class TrialStart(_In):
    consent: Annotated[bool, Field(strict=True)]
    test: bool


class TrialSession(BaseModel):
    token: str
    test: bool


class TrialAction(_In):
    task: Literal[1, 2, 3]
    action: Literal["check", "stuck", "skip"]
    screen: Literal["home", "plan", "card", "question", "khata", "person", "money", "stock", "call", "day", "bill", "daily"]
    rupees: Annotated[int, Field(strict=True, ge=0, le=99999999)] | None = None


class TrialStatus(BaseModel):
    done: bool | None


class TrialFeedback(_In):
    role: Literal["dukaandaar", "dost", "ghar se"] | None
    feedback: Words | None
    daily: Literal["haan", "nahi", "pata nahi"] | None


class Say(_In):
    words: Words
    client_id: ClientId
    age_seconds: Age = 0


class MessageIn(_In):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]
    client_id: ClientId


class ToRead(_In):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]


class EntryFix(_In):
    client_id: ClientId
    amount: Annotated[int, Field(gt=0, le=1_000_000_00)]  # paise
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)] | None = None


class Answer(_In):
    version: int
    words: Words


class Version(_In):
    version: int


class PotChoice(_In):
    version: int
    bank: bool


class Settings(_In):
    language: Lang
    keep_aside_rupees: Annotated[int, Field(ge=0, le=1_000_000)]


class KeepVoice(_In):
    keep: bool


CallMode = Literal["off", "on", "paused"]


class DailyCallChange(_In):
    mode: CallMode
    time: Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
    days: Annotated[list[Annotated[int, Field(ge=0, le=6)]], Field(min_length=1, max_length=7)]


class PersonChange(_In):
    detail: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
    dont_remind: bool
    dont_remind_until: date | None = None  # its last day; empty means until they say so


class OrderChange(_In):
    status: Literal["ordered", "removed"]


class OrderQuantity(_In):
    quantity: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class Erase(_In):
    pin: Pin | None = None


class SpeechIn(_In):
    speech: Annotated[str, StringConstraints(min_length=1, max_length=900)]


class CallWords(_In):
    words: Words


class AgentTurn(_In):
    call_pass: Annotated[str, StringConstraints(min_length=20, max_length=100)]


class AgentSays(BaseModel):
    say: str
    ended: bool


class LiveCall(BaseModel):
    """Everything the phone needs to open the call with Sarvam's voice agent. There is no key in it."""

    url: str
    call_pass: str
    language: str
    greeting: str


class Me(BaseModel):
    shop: str
    owner: str
    language: Lang
    is_demo: bool
    voice_ok: bool
    helper_on: bool  # an outside helper has a key to this shop
    keep_voice: bool
    mock: bool
    live_calls: bool
    month_page: bool  # Galla can ask Sarvam for the one-page monthly summary
    rings_in: int | None  # seconds until Galla calls, so a wrong clock on the phone does not matter
    keep_aside_rupees: int


class OptionOut(BaseModel):
    value: str
    label: str


class QuestionOut(BaseModel):
    id: str
    text: str
    options: list[OptionOut]


class LineOut(BaseModel):
    kind: Literal["entry", "due", "count", "stock"]
    title: str
    amount: int | None
    pot: Literal["cash", "bank"] | None
    notes: list[str]
    after: str | None


class CardOut(BaseModel):
    id: UUID
    version: int
    words: str
    lines: list[LineOut]
    question: QuestionOut | None
    warnings: list[str]
    goods: list[str]
    removes: bool  # a yes takes the entry out
    say: Spoken


class Heard(BaseModel):
    words: str
    cards: list[CardOut]
    reply: Spoken | None
    other_language: bool = False  # a pasted message the shopkeeper may want to read in their own language


class HelperChange(_In):
    on: bool


class HelperKey(BaseModel):
    """`key` is shown once and can't be read again. None: the helper is off."""

    key: str | None


class MonthOut(BaseModel):
    """The numbers are always Galla's own, in paise. There is a PDF only when `state` is done."""

    state: Literal["working", "done", "wrong", "down"]
    month: str  # 2026-12
    money_in: int
    money_out: int
    left: int
    udhaar_given: int
    owed_to_shop: int
    shop_owes: int


class MyLanguage(BaseModel):
    """`text` is None when a number or date changed in it, so it is better not shown."""

    text: str | None


class Answered(BaseModel):
    """`card` is None once the reply closed it; `done` then says what happened."""

    card: CardOut | None
    understood: bool
    done: Spoken | None
    person: UUID | None = None


class Done(BaseModel):
    say: Spoken
    person: UUID | None = None  # whose khata changed, for a parchi


class TaskOut(BaseModel):
    kind: Literal["ask", "pay", "order"]
    id: UUID
    name: str
    amount: int | None
    quantity: str | None
    why: str


class DayMoney(BaseModel):
    id: UUID
    name: str
    amount: int
    day: date
    day_text: str


class Share(BaseModel):
    id: UUID
    name: str
    amount: int


class PlanOut(BaseModel):
    for_day: str
    gets: list[Share]  # who will_get comes from
    pays: list[Share]
    usual: int | None  # an ordinary day's sales. For information, never part of the plan
    will_get: int
    to_pay: int
    keep_aside: int
    in_hand: int | None
    gap: int | None
    covered: bool
    bank_known: bool
    say: Spoken
    todo: str
    tasks: list[TaskOut]


class Home(BaseModel):
    plan: PlanOut
    open_cards: list[CardOut]


class PersonOut(BaseModel):
    id: UUID
    name: str
    detail: str | None
    balance: int
    dont_remind: bool
    dont_remind_until: date | None


class EntryOut(BaseModel):
    id: UUID
    title: str
    amount: int
    balance_change: int
    day: str
    is_undo: bool
    undone: bool
    was: str | None  # what it said before it was put right
    voice: bool  # the shopkeeper's recording of it can be played


class DueOut(BaseModel):
    id: UUID
    to_pay: bool
    amount: int
    day: str | None


class PersonPage(BaseModel):
    person: PersonOut
    dues: list[DueOut]
    entries: list[EntryOut]


class Suggested(BaseModel):
    quantity: str
    say: str


class OrderOut(BaseModel):
    id: UUID
    name: str
    quantity: str | None
    suggest: Suggested | None  # only while no quantity is written


class Original(BaseModel):
    """A bill's photo or PDF the shopkeeper asked to keep."""

    id: UUID
    words: str
    day: str


class ItemInsight(BaseModel):
    name: str
    say: str


class StockPage(BaseModel):
    orders: list[OrderOut]
    fast: list[ItemInsight]
    stuck: list[ItemInsight]
    wanted: list[ItemInsight]


class WeekRow(BaseModel):
    title: str
    amount: int


class WeekPage(BaseModel):
    rows: list[WeekRow]  # + came in, - went out; they add up to `left`
    left: int | None
    new_udhaar: int
    missing: str | None
    say: Spoken
    tip: Spoken | None


class CallTurn(BaseModel):
    id: UUID
    say: Spoken
    ended: bool


class ChangeOut(BaseModel):
    title: str
    amount: int | None


class CallOut(BaseModel):
    id: UUID
    at: datetime
    day: str
    answered: bool
    changes: list[ChangeOut]


class RingOut(BaseModel):
    at: datetime
    day: str


class DayOut(BaseModel):
    number: int
    name: str
    on: bool


class DailyCall(BaseModel):
    mode: CallMode
    time: str
    days: list[DayOut]
    next: RingOut | None
    past: list[CallOut]


class Problem(BaseModel):
    code: str
