from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st

from galla.core.amounts import in_digits, in_words, parse_amount
from galla.core.dates import DateReading, When, parse_date, shop_day
from galla.core.entries import SHAPES, SPECIAL, Effect, EntryType, Pot, effect
from galla.core.names import Known, find
from galla.core.plan import CashCount, Debtor, Due, make_plan, rank, still_open
from galla.core.reply import Reply, read_reply
from galla.core.script import key

E = EntryType


@pytest.mark.parametrize("words, rupees", [
    ("sava sau", 125), ("dedh sau", 150), ("paune do sau", 175), ("sava do sau", 225),
    ("dhai sau", 250), ("saadhe teen sau", 350), ("dedh hazaar", 1500), ("unnees sau", 1900),
    ("पौने 200", 175), ("सवा 200", 225), ("साढ़े 300", 350), ("पौने 2000", 1750),
    ("paune do hazaar", 1750), ("pandrah sau", 1500), ("dhai hazaar", 2500),
    ("saadhe teen hazaar", 3500), ("ek hazaar do sau pachaas", 1250), ("dhai lakh", 250000),
    ("das hazaar", 10000), ("sava lakh", 125000), ("5k", 5000), ("saath hazaar", 60000),
    ("₹1,25,000", 125000), ("2.5 hazaar", 2500), ("2 hazaar 300", 2300), ("1,25,000", 125000),
    ("ढाई हज़ार", 2500), ("डेढ़ सौ", 150), ("पौने दो सौ", 175), ("पचहत्तर", 75), ("१५०", 150),
    ("एक हजार दो सौ पचास", 1250), ("निन्यानवे", 99), ("पंद्रह सौ", 1500), ("सोलह सौ", 1600),
    ("अडीच हजार", 2500), ("दीड हजार", 1500), ("साडेतीन हजार", 3500), ("पावणेदोन हजार", 1750),
    ("सव्वा लाख", 125000), ("paanch-paanch sau ke do", 1000), ("five hundred rupees", 500),
    ("hazaar", 1000), ("sau", 100), ("do sau teen", 203), ("paanch sau rupaye", 500), ("pachpan", 55), ("pachhattar", 75),
])
def test_amounts(words: str, rupees: int) -> None:
    assert parse_amount(words) == rupees


@pytest.mark.parametrize("words", [
    "", "do teen sau", "do-teen sau", "bahut saara", "0", "saadhe teen", "saath sau",
    "gyarah lakh", "paanch-paanch sau", "sau hazaar do", "dhai",
])
def test_unsure_amounts_are_not_guessed(words: str) -> None:
    assert parse_amount(words) is None


@given(st.integers(1, 1_000_000))
def test_what_the_voice_says_reads_back_as_the_same_amount(rupees: int) -> None:
    assert parse_amount(in_words(rupees * 100)) == rupees
    assert parse_amount(in_digits(rupees * 100)) == rupees


def test_indian_digit_groups() -> None:
    assert [in_digits(p) for p in (0, 9900, 12500000, 1050, -250000)] == [
        "₹0", "₹99", "₹1,25,000", "₹10.50", "-₹2,500"]


@pytest.mark.parametrize("one, other", [
    ("हज़ार", "hazaar"), ("कितना", "kitna"), ("उधार", "udhaar"), ("रमेश", "Ramesh"), ("सामान", "saman"),
    ("नकद", "nakad"), ("चुकाया", "chukaya"), ("वापस", "wapas"), ("सुनीता", "Suneeta"),
])
def test_same_word_in_two_scripts(one: str, other: str) -> None:
    assert key(one) == key(other)


FRIDAY = date(2026, 12, 25)


@pytest.mark.parametrize("words, when, expected", [
    ("kal", When.FUTURE, date(2026, 12, 26)), ("kal", When.PAST, date(2026, 12, 24)),
    ("कल", When.FUTURE, date(2026, 12, 26)), ("parson", When.FUTURE, date(2026, 12, 27)),
    ("Monday ko", When.FUTURE, date(2026, 12, 28)), ("somvar ko", When.PAST, date(2026, 12, 21)),
    ("mahine ki pehli", When.FUTURE, date(2027, 1, 1)), ("das tareekh", When.FUTURE, date(2027, 1, 10)),
    ("28 tareekh", When.FUTURE, date(2026, 12, 28)), ("3 din baad", When.FUTURE, date(2026, 12, 28)),
    ("ek hafte mein", When.FUTURE, date(2027, 1, 1)), ("5 january", When.FUTURE, date(2027, 1, 5)),
    ("28 दिसंबर को", When.FUTURE, date(2026, 12, 28)),
    ("aaj", When.PAST, FRIDAY), ("2026-12-30", When.FUTURE, date(2026, 12, 30)),
    ("agle Friday", When.FUTURE, date(2027, 1, 1)),
])
def test_dates(words: str, when: When, expected: date) -> None:
    assert parse_date(words, FRIDAY, when) == DateReading(expected)


def test_friday_said_on_a_friday_is_a_question() -> None:
    assert parse_date("Friday ko", FRIDAY, When.FUTURE).choices == (FRIDAY, date(2027, 1, 1))


@pytest.mark.parametrize("words", ["Diwali ke baad", "pagaar aane par", "agle hafte", "jaldi"])
def test_vague_dates_are_never_invented(words: str) -> None:
    assert parse_date(words, FRIDAY, When.FUTURE) == DateReading()


def test_31_in_a_short_month_is_its_last_day() -> None:
    assert parse_date("31 tareekh", date(2027, 2, 3), When.FUTURE).day == date(2027, 2, 28)


def test_after_midnight_belongs_to_the_day_before() -> None:
    assert shop_day(datetime(2026, 12, 25, 19, 0, tzinfo=UTC)) == FRIDAY  # 12:30 AM on the 26th
    assert shop_day(datetime(2026, 12, 25, 22, 0, tzinfo=UTC)) == date(2026, 12, 26)  # 3:30 AM


@pytest.mark.parametrize("words, reply", [
    ("haan", Reply.YES), ("haan ji", Reply.YES), ("हाँ", Reply.YES), ("theek hai", Reply.YES), ("likh do", Reply.YES),
    ("nahi", Reply.NO), ("नहीं", Reply.NO), ("mat likho", Reply.NO),
    ("", Reply.UNCLEAR), ("hmm", Reply.UNCLEAR), ("ji", Reply.UNCLEAR), ("do", Reply.UNCLEAR),
    ("हं", Reply.UNCLEAR), ("હં", Reply.UNCLEAR), ("ಹೂಂ", Reply.UNCLEAR), ("ಹೌದು", Reply.YES), ("હા", Reply.YES),
    ("haan nahi", Reply.UNCLEAR), ("500 nahi 600", Reply.UNCLEAR),
    ("haan lekin do sau tha", Reply.UNCLEAR), ("nahi diya", Reply.UNCLEAR),
])
def test_only_a_clear_yes_is_a_yes(words: str, reply: Reply) -> None:
    assert read_reply(words) is reply


def test_names() -> None:
    ramesh, sunita, gupta = (Known(uuid4(), n) for n in ("Ramesh", "Sunita", "Gupta Traders"))
    people = [ramesh, sunita, gupta]
    assert find("रमेश भाई", people).same == (ramesh.id,)
    assert find("Suneeta ji", people).same == (sunita.id,)
    assert find("Gupta ji", people).same == (gupta.id,)
    rakesh = find("Rakesh", people)
    assert rakesh.same == () and rakesh.close == (ramesh.id,)
    assert len(find("Ramesh", [*people, Known(uuid4(), "Ramesh")]).same) == 2


@pytest.mark.parametrize("kind, cash, balance", [
    (E.CREDIT_SALE, 0, 500), (E.CASH_LENT, -500, 500), (E.PAYMENT_RECEIVED, 500, -500),
    (E.DAILY_SALES, 500, 0), (E.LOAN_TAKEN, 500, -500), (E.LOAN_REPAID, -500, 500),
    (E.INTEREST_PAID, -500, 0), (E.PURCHASE_CREDIT, 0, -500), (E.PURCHASE_CASH, -500, 0),
    (E.SUPPLIER_PAID, -500, 500), (E.EXPENSE, -500, 0), (E.OWNER_TOOK, -500, 0),
    (E.OWNER_ADDED, 500, 0), (E.CUSTOMER_RETURN, 0, -500), (E.SUPPLIER_RETURN, 0, 500),
    (E.DISCOUNT_GIVEN, 0, -500), (E.DISCOUNT_RECEIVED, 0, 500), (E.WRITE_OFF, 0, -500),
    (E.OPENING_BALANCE, 0, 500), (E.COUNT_ADJUSTMENT, 500, 0),
])
def test_what_each_entry_does(kind: EntryType, cash: int, balance: int) -> None:
    assert effect(kind, 500) == Effect(cash=cash, balance=balance)


def test_every_entry_type_has_an_effect() -> None:
    assert set(SHAPES) | SPECIAL == set(EntryType)


def test_entries_with_a_choice() -> None:
    assert effect(E.TRANSFER, 5000) == Effect(cash=-5000, bank=5000)
    assert effect(E.CUSTOMER_RETURN, 200, refunded=True) == Effect(cash=-200)
    assert effect(E.SUPPLIER_RETURN, 400, refunded=True) == Effect(cash=400)
    assert effect(E.OPENING_BALANCE, 1200, positive=False) == Effect(balance=-1200)
    assert effect(E.EXPENSE, 800, Pot.BANK) == Effect(bank=-800)


NOW = datetime(2026, 12, 25, 15, 30, tzinfo=UTC)


def rupees(n: int) -> int:
    return n * 100


def person(name: str, owes: int, due: date | None = None, **more: object) -> Debtor:
    pid = uuid4()
    dues = (Due(uuid4(), pid, False, rupees(owes), due),) if due else ()
    return Debtor(pid, name, rupees(owes), dues, **more)  # type: ignore[arg-type]


def plan_for(people: list[Debtor], pay: int, cash: int | None, since: int = 0, **more: object):  # type: ignore[no-untyped-def]
    suresh = uuid4()
    names: dict[UUID, str] = {suresh: "Suresh", **{p.party_id: p.name for p in people}}
    dues = [d for p in people for d in p.dues]
    if pay:
        dues.append(Due(uuid4(), suresh, True, rupees(pay), FRIDAY + timedelta(days=1)))
    facts = {
        "now": NOW, "today": FRIDAY, "cash_since": rupees(since), "bank_since": 0, "keep_aside": 0, "people": people,
        "names": names, "dues": dues, "orders": [], "count": None if cash is None else CashCount(NOW, rupees(cash)),
    }
    return make_plan(**{**facts, **more})  # type: ignore[arg-type]


def test_the_example_from_the_plan() -> None:
    tomorrow = FRIDAY + timedelta(days=1)
    people = [person("Ramesh", 2500, tomorrow), person("Sunita", 2000, owed_since=date(2026, 10, 1))]
    before = plan_for(people, pay=10000, cash=6000)
    assert before.gap == rupees(4000) and before.covered
    assert [a.name for a in before.asks] == ["Ramesh", "Sunita"]

    people[0] = person("Ramesh", 1500, tomorrow, last_paid=FRIDAY)
    after = plan_for(people, pay=10000, cash=6000, since=1000)
    assert (after.in_hand, after.gap) == (rupees(7000), rupees(3000))


def test_unknown_cash_is_not_zero() -> None:
    plan = plan_for([], pay=1000, cash=None)
    assert plan.in_hand is None and plan.gap is None


def test_says_so_when_nobody_can_cover_it() -> None:
    assert not plan_for([person("Ramesh", 100, FRIDAY)], pay=5000, cash=0).covered


def test_never_more_than_three_tasks() -> None:
    people = [person(f"P{i}", 100, FRIDAY) for i in range(6)]
    assert len(plan_for(people, pay=9000, cash=0).tasks) == 3


def test_who_is_left_alone() -> None:
    next_week = FRIDAY + timedelta(days=7)
    people = [person("Mourning", 9000, FRIDAY, dont_remind=True), person("Promised later", 9000, next_week)]
    assert rank(people, FRIDAY, 0) == []


def test_someone_asked_yesterday_goes_below() -> None:
    people = [person("Asked", 500, FRIDAY, last_asked=FRIDAY - timedelta(days=1)), person("Fresh", 500, FRIDAY)]
    assert [a.name for a in rank(people, FRIDAY, 0)] == ["Fresh", "Asked"]


def test_same_score_puts_the_bigger_amount_first() -> None:
    people = [person("Small", 5000, FRIDAY), person("Big", 9000, FRIDAY)]
    assert [a.name for a in rank(people, FRIDAY, rupees(1000))] == ["Big", "Small"]


def test_payments_settle_the_earliest_due_first() -> None:
    pid = uuid4()
    monday, friday = Due(uuid4(), pid, False, 1000, date(2026, 12, 21)), Due(uuid4(), pid, False, 2500, FRIDAY)
    assert still_open([friday, monday], 3500) == [monday, friday]
    assert still_open([friday, monday], 2500) == [friday]
    assert [d.amount for d in still_open([friday, monday], 1500)] == [1500]
    assert still_open([friday, monday], 0) == []
