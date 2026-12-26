"""Mistakes the voice test of 26 December 2026 published at /report. Each one is a row here."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from galla.core.dates import When, parse_date
from galla.core.entries import EntryType, Pot
from galla.core.script import keys
from galla.evening import nothing_more
from galla.understand.heard import Heard, HeardEntry, HeardQuestion, HeardStock, Intent, QuestionKind, StockType
from galla.understand.lines import DueLine, EntryLine, Line, StockLine, to_drafts
from galla.understand.rules import understand, without_slip
from galla.understand.second_opinion import check_with_prism, check_with_rules, wants_opinion
from galla.understand.settle import Question, settle

from .helpers import confirm, only_card
from .test_sentences import NOW, facts, hear

E = EntryType
TODAY = date(2026, 12, 23)


@pytest.mark.parametrize("words, kind, rupees, name", [
    ("Sunita Madam 1500 का check दे गईं", E.PAYMENT_RECEIVED, 1500, "Sunita"),
    ("कविता को 1 dozen अंडे दिए, ₹84 बाकी", E.CREDIT_SALE, 84, "Kavita"),
    ("गुप्ता जी को पुराने bill के 3200 थमा दिए", E.SUPPLIER_PAID, 3200, "Gupta Traders"),
    ("Gupta ji ke haath mein 900 thama diye", E.SUPPLIER_PAID, 900, "Gupta Traders"),
    ("गुप्ता जी के यहां से 7000 का माल उतरा, हिसाब बाद में होगा", E.PURCHASE_CREDIT, 7000, "Gupta Traders"),
    ("Gupta-चे ₹4000 देऊन टाकले", E.SUPPLIER_PAID, 4000, "Gupta Traders"),
    ("कविता जी के नाम पर 310 लिख लूँ?", E.CREDIT_SALE, 310, "Kavita"),
])
def test_our_own_rules_read_it(words: str, kind: EntryType, rupees: int, name: str) -> None:
    [(line, question)] = hear(words)
    assert isinstance(line, EntryLine) and question is None, question
    assert (line.type, line.amount_paise) == (kind, rupees * 100)
    person = facts().person(line.party.id if line.party else None)
    assert person and person.name == name


@pytest.mark.parametrize("day, wanted", [
    ("बुधवार", None), ("शुक्रवार तक", date(2026, 12, 25)), ("बृहस्पतिवार", date(2026, 12, 24)), ("शुक्र को", date(2026, 12, 25)),
])
def test_every_weekday_is_known_in_hindi_script(day: str, wanted: date | None) -> None:
    reading = parse_date(day, TODAY, When.FUTURE)
    assert reading.day == wanted and (wanted or reading.choices), "said on a Wednesday, 'Wednesday' can be two days"


def test_money_to_deliver_by_friday_asks_nothing() -> None:
    [(line, question)] = hear("गुप्ता जी को शुक्रवार तक 4000 पहुँचाने हैं")
    assert isinstance(line, DueLine) and line.to_pay and line.due_day == date(2026, 12, 25)
    assert question is None or question.id == "add_to_khata"


@pytest.mark.parametrize("words, item, kind", [
    ("साबुन की आखरी पेटी खुल गई", "साबुन", StockType.RUNNING_LOW),
    ("Chai patti ka last packet khol diya", "chai patti", StockType.RUNNING_LOW),
    ("2 ग्राहक पूछ रहे थे कि Diaper रखते हो क्या?", "Diaper", StockType.ASKED_FOR),
    ("Surf Excel का packet 2 लोग पूछ कर गए", "Surf Excel", StockType.ASKED_FOR),
])
def test_what_is_said_about_stock(words: str, item: str, kind: StockType) -> None:
    [(line, _)] = hear(words)
    assert isinstance(line, StockLine) and line.type is kind and keys(line.item) == keys(item)


def test_an_opened_last_box_is_not_finished_even_when_the_model_says_so() -> None:
    heard = Heard(intent=Intent.RECORD, stock=[HeardStock(type=StockType.RAN_OUT, item_text="साबुन")])
    [draft] = to_drafts(heard, "साबुन की आखरी पेटी खुल गई", NOW)
    [line] = draft.lines
    assert isinstance(line, StockLine) and line.type is StockType.RUNNING_LOW and line.order


def test_the_pack_is_not_part_of_the_item() -> None:
    heard = Heard(intent=Intent.RECORD, stock=[HeardStock(type=StockType.ASKED_FOR, item_text="Surf Excel का packet")])
    [draft] = to_drafts(heard, "Surf Excel का packet 2 लोग पूछ कर गए", NOW)
    assert isinstance(draft.lines[0], StockLine) and draft.lines[0].item == "Surf Excel"


@pytest.mark.parametrize("words, model, kind", [
    ("गुप्ता जी से 2000 का माल लिया, पैसे दे दिए", [(E.PURCHASE_CREDIT, "2000"), (E.SUPPLIER_PAID, "2000")], E.PURCHASE_CASH),
    ("कविता को 1 dozen अंडे दिए, ₹84 बाकी", [(E.CREDIT_SALE, None), (E.PAYMENT_RECEIVED, "₹84")], E.CREDIT_SALE),
])
def test_one_amount_said_once_is_one_entry(words: str, model: list[tuple[EntryType, str | None]], kind: EntryType) -> None:
    entries = [HeardEntry(type=k, party_text=words.split()[0], amount_text=a, amount_rupees=int(a.strip("₹")) if a else None,
                          source_words=words) for k, a in model]
    drafts = to_drafts(Heard(intent=Intent.RECORD, entries=entries), words, NOW)
    [line] = [x for d in drafts for x in d.lines]
    assert isinstance(line, EntryLine) and line.type is kind and settle(line, facts()) is None


def test_two_amounts_stay_two_entries() -> None:
    words = "Ramesh ko 500 ka saman diya, 200 diya"
    drafts = to_drafts(understand(words), words, NOW)
    assert len([x for d in drafts for x in d.lines]) == 2


def test_an_amount_to_write_is_not_answered_as_a_question() -> None:
    words = "कविता जी के नाम पर 310 लिख लूँ?"
    heard = Heard(intent=Intent.QUESTION, question=HeardQuestion(kind=QuestionKind.BALANCE, party_text="कविता जी"))
    [draft] = to_drafts(heard, words, NOW)
    assert isinstance(draft.lines[0], EntryLine) and draft.lines[0].type is E.CREDIT_SALE


def test_a_cheque_goes_to_the_bank_and_never_into_the_cash_box() -> None:
    words = "Sunita Madam 1500 का check दे गईं"
    entry = HeardEntry(type=E.PAYMENT_RECEIVED, party_text="Sunita Madam", amount_text="1500", amount_rupees=1500,
                       source_words=words)
    [draft] = to_drafts(Heard(intent=Intent.RECORD, entries=[entry]), words, NOW)
    assert isinstance(draft.lines[0], EntryLine) and draft.lines[0].pot is Pot.BANK and draft.lines[0].cheque


def test_a_monthly_amount_to_the_milkman_is_an_expense() -> None:
    words = "दूध वाले को ₹600 दिए महीने के"
    entry = HeardEntry(type=E.SUPPLIER_PAID, party_text="दूध वाले", amount_text="₹600", amount_rupees=600, source_words=words)
    [draft] = to_drafts(Heard(intent=Intent.RECORD, entries=[entry]), words, NOW)
    [line] = draft.lines
    assert settle(line, facts()) is None and isinstance(line, EntryLine) and line.type is E.EXPENSE and line.party is None


@pytest.mark.parametrize("words, model, kind, rupees", [
    ("Ramesh के ₹100 छोड़ दिए", E.WRITE_OFF, E.DISCOUNT_GIVEN, 100),
    ("गुप्ता जी से 2000 का माल लिया, पैसे दे दिए", E.PURCHASE_CREDIT, E.PURCHASE_CASH, 2000),
])
def test_words_that_leave_no_doubt_win_over_the_model(words: str, model: EntryType, kind: EntryType, rupees: int) -> None:
    entry = HeardEntry(type=model, party_text=words.split()[0], amount_text=str(rupees), amount_rupees=rupees, source_words=words)
    [draft] = to_drafts(Heard(intent=Intent.RECORD, entries=[entry]), words, NOW)
    assert isinstance(draft.lines[0], EntryLine) and draft.lines[0].type is kind


def test_paying_later_is_still_udhaar() -> None:
    words = "Gupta ji se 2000 ka maal liya, paise kal de dunga"
    entry = HeardEntry(type=E.PURCHASE_CREDIT, party_text="Gupta ji", amount_text="2000", amount_rupees=2000, source_words=words)
    [draft] = to_drafts(Heard(intent=Intent.RECORD, entries=[entry]), words, NOW)
    assert isinstance(draft.lines[0], EntryLine) and draft.lines[0].type is E.PURCHASE_CREDIT


@pytest.mark.parametrize("words, kept", [
    ("कविता को 400 का sorry 300 का सामान उधार दिया", "कविता को 300 का सामान उधार दिया"),
    ("कविता को 400 का, सॉरी, 300 का सामान उधार दिया", "कविता को 300 का सामान उधार दिया"),
    ("Kavita ko ₹400 sorry ₹300 diye", "Kavita ko ₹300 diye"),
    ("Kavita ko 400 diye, sorry bhai", "Kavita ko 400 diye, sorry bhai"),
])
def test_a_slip_said_sorry_for_is_dropped(words: str, kept: str) -> None:
    assert without_slip(words) == kept


def test_a_cheque_card_says_the_money_is_not_there_yet(demo: TestClient) -> None:
    before = demo.get("/api/home").json()["plan"]
    card = only_card(demo, "Sunita ne 1500 ka cheque diya")
    assert any("Cheque" in w for w in card["warnings"])
    assert confirm(demo, card).status_code == 200
    assert demo.get("/api/home").json()["plan"]["in_hand"] == before["in_hand"], "a cheque is not cash in the galla"


def test_prism_is_not_asked_about_goods_left_at_the_shop() -> None:
    words = "गुप्ता जी के यहां से 7000 का माल उतरा, हिसाब बाद में होगा"
    line = EntryLine(type=E.PURCHASE_CREDIT, amount_text="7000", model_rupees=7000, source_words=words)
    check_with_prism(line, "goods_went_out", 0.9, agreed=True)
    assert line.type is E.PURCHASE_CREDIT
    check_with_prism(line, "goods_went_out", 0.9, agreed=False)
    assert line.type is None, "with no second reading to lean on, ask"


# --- what the fourth set of new sentences got wrong ------------------------------------------------

def _model(words: str, kind: EntryType, party: str | None, rupees: int | None, **more: object) -> tuple[Line, Question | None]:
    entry = HeardEntry(type=kind, party_text=party, amount_text=str(rupees) if rupees else None, amount_rupees=rupees,
                       source_words=words, **more)  # type: ignore[arg-type]
    [draft] = to_drafts(Heard(intent=Intent.RECORD, entries=[entry]), words, NOW)
    [line] = draft.lines
    if isinstance(line, EntryLine) and wants_opinion(line):
        check_with_rules(line)
    return line, settle(line, facts())


@pytest.mark.parametrize("words, model, party, rupees, kind, name", [
    ("Gupta जी के खाते में 2000 online डाल दिए", E.OWNER_ADDED, None, 2000, E.SUPPLIER_PAID, "Gupta Traders"),
    ("Gupta जी के खाते में 2000 online डाल दिए", E.TRANSFER, "Gupta जी", 2000, E.SUPPLIER_PAID, "Gupta Traders"),
    ("सुनीता ने 300 का आटा वापस कर दिया। उसके हिसाब से काट दो।", E.SUPPLIER_RETURN, "सुनीता", 300, E.CUSTOMER_RETURN, "Sunita"),
    ("सुनीता ने 300 का आटा वापस कर दिया। उसके हिसाब से काट दो।", E.CUSTOMER_RETURN, "सुनीता", 300, E.CUSTOMER_RETURN, "Sunita"),
    ("Ramesh के ₹100 छोड़ दिए", E.CREDIT_SALE, "Ramesh", 100, E.DISCOUNT_GIVEN, "Ramesh"),
    ("मजदूर को 250 दिए सामान उतारने के", E.PURCHASE_CREDIT, "मजदूर", 250, E.EXPENSE, None),
    ("Imran को 200 का recharge कर दिया, उधार में", E.CASH_LENT, "Imran", 200, E.CREDIT_SALE, "Imran"),
    ("PhonePe पर सुनीता के 250 आए", E.PAYMENT_RECEIVED, "सुनीता", 250, E.PAYMENT_RECEIVED, "Sunita"),
    ("Paid Gupta Ji,1000 BY UPI", E.SUPPLIER_PAID, "Gupta Ji", 1000, E.SUPPLIER_PAID, "Gupta Traders"),
    ("Sunita के घर 420 का राशन पहुँचा दिया, पैसे बाद में देगी", E.CREDIT_SALE, "Sunita", 420, E.CREDIT_SALE, "Sunita"),
    ("Sunita के घर 420 का राशन पहुँचा दिया", E.CREDIT_SALE, "Sunita के घर", 420, E.CREDIT_SALE, "Sunita"),
    ("गुप्तांचे 4000 देऊन टाकले", E.SUPPLIER_PAID, "गुप्तांचे", 4000, E.SUPPLIER_PAID, "Gupta Traders"),
])
def test_the_fourth_set(words: str, model: EntryType, party: str | None, rupees: int, kind: EntryType, name: str | None) -> None:
    line, question = _model(words, model, party, rupees)
    assert question is None and isinstance(line, EntryLine) and line.type is kind
    person = facts().person(line.party.id if line.party else None)
    assert (person.name if person else None) == name


def test_goods_given_to_a_worker_are_not_their_wages() -> None:
    line, _ = _model("Mazdoor ko 250 ka saman diya", E.CREDIT_SALE, "Mazdoor", 250)
    assert isinstance(line, EntryLine) and line.type is E.CREDIT_SALE


@pytest.mark.parametrize("intent", [Intent.QUESTION, Intent.UNCLEAR, Intent.CONFIRM])
def test_an_amount_for_a_khata_is_written_whatever_the_model_calls_it(intent: Intent) -> None:
    [draft] = to_drafts(Heard(intent=intent), "कविता जी के नाम पर 310 लिख लूँ?", NOW)
    assert isinstance(draft.lines[0], EntryLine) and draft.lines[0].amount_text


def test_spoiled_goods_are_not_a_return() -> None:
    words = "दही खट्टा हो गया, फेंकना पड़ा"
    [draft] = to_drafts(Heard(intent=Intent.RECORD, entries=[HeardEntry(type=E.SUPPLIER_RETURN, source_words=words)]), words, NOW)
    [line] = draft.lines
    assert isinstance(line, StockLine) and line.type is StockType.EXPIRED and line.item == "दही"


def test_no_payment_is_not_a_promise() -> None:
    words = "Ramesh ने पैसा नहीं दिया"
    entry = HeardEntry(type="due_to_pay", party_text="Ramesh", source_words=words)
    assert to_drafts(Heard(intent=Intent.RECORD, entries=[entry]), words, NOW) == []


@pytest.mark.parametrize("words, asks", [
    ("Ramesh-ला ₹400-चा माल उधार दिला", False), ("Ramesh-ला ₹400-चा माल, ₹50 उधार दिला", True),
    ("Ramesh को 1 dozen अंडे दिए, ₹84 बाकी", False),
])
def test_the_only_amount_in_the_sentence_is_used_when_the_model_left_it_out(words: str, asks: bool) -> None:
    _, question = _model(words, E.CREDIT_SALE, "Ramesh", None)
    assert bool(question and question.id == "amount") is asks


@pytest.mark.parametrize("words, over", [
    ("नहीं, सब ठीक है", True), ("Nahi, sab theek hai", True), ("bas, itna hi", True),
    ("Maggi khatam ho gayi", False), ("sab theek hai", False),
])
def test_all_is_well_means_nothing_more(words: str, over: bool) -> None:
    assert nothing_more(words) is over
