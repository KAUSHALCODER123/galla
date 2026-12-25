import sqlite3

import pytest

from dukaan_buddy import ledger
from dukaan_buddy.amounts import parse_amount
from dukaan_buddy.check import questions


@pytest.mark.parametrize("words, rupees", [
    ("sava sau", 125), ("dedh sau", 150), ("paune do sau", 175), ("sava do sau", 225),
    ("dhai sau", 250), ("saadhe teen sau", 350), ("dedh hazaar", 1500),
    ("paune do hazaar", 1750), ("pandrah sau", 1500), ("dhai hazaar", 2500),
    ("saadhe teen hazaar", 3500), ("ek hazaar do sau pachaas", 1250),
    ("das hazaar", 10000), ("sava lakh", 125000), ("5k", 5000),
    ("₹1,25,000", 125000), ("2.5 hazaar", 2500), ("2 hazaar 300", 2300),
])
def test_amounts(words, rupees):
    assert parse_amount(words) == rupees


@pytest.mark.parametrize("words", ["", "do teen sau", "bahut saara", "0", "saadhe teen"])
def test_unsure_amounts_are_not_guessed(words):
    assert parse_amount(words) is None


def draft(**changes):
    base = dict(type="credit_sale", party_text="Ramesh", amount_text="dhai hazaar",
                amount_rupees=2500, due_text="Friday ko")
    return {**base, **changes}


def test_clear_draft_has_no_questions():
    assert questions(draft()) == []


def test_asks_when_model_and_code_disagree():
    assert questions(draft(amount_rupees=2050))


def test_asks_when_name_is_missing():
    assert questions(draft(party_text=None))


def test_saved_entries_cannot_be_changed():
    db = ledger.connect(":memory:")
    ledger.save(db, draft())
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("UPDATE entries SET amount_paise = 1")
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("DELETE FROM entries")
