"""What the model says it heard. Untrusted: settle.py checks every field before it is used."""
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..core.entries import EntryType


class Intent(StrEnum):
    RECORD = "record"
    QUESTION = "question"
    CORRECTION = "correction"
    CONFIRM = "confirm"
    REJECT = "reject"
    UNCLEAR = "unclear"


class StockType(StrEnum):
    ARRIVED = "arrived"
    RAN_OUT = "ran_out"
    RUNNING_LOW = "running_low"
    ASKED_FOR = "asked_for"
    EXPIRED = "expired"
    STILL_THERE = "still_there"


class QuestionKind(StrEnum):
    BALANCE = "balance"
    WHO_TO_PAY = "who_to_pay"
    WHO_TO_ASK = "who_to_ask"
    TOP_DEBTOR = "top_debtor"
    TOTAL_UDHAAR = "total_udhaar"
    SPENT = "spent"
    MONEY_WENT = "money_went"
    CASH = "cash"
    LAST_ARRIVAL = "last_arrival"
    UNSUPPORTED = "unsupported"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HeardEntry(_Strict):
    type: EntryType | Literal["due_to_pay", "due_to_receive", "cash_count", "unclear"]
    party_text: str | None = None
    item_text: str | None = None  # the goods. Not used yet, but both models like to add it
    amount_text: str | None = None
    amount_rupees: int | None = None
    money_pot: Literal["cash", "bank", "unknown"] = "unknown"
    refunded: bool = False
    # opening_balance: who owes whom. transfer: which way the money went.
    side: Literal["they_owe_shop", "shop_owes_them", "to_bank", "to_cash", "unknown"] = "unknown"
    due_text: str | None = None
    happened_text: str | None = None
    source_words: str = ""


class HeardStock(_Strict):
    type: StockType
    item_text: str
    quantity_text: str | None = None
    order: bool = False


class HeardQuestion(_Strict):
    kind: QuestionKind
    party_text: str | None = None
    item_text: str | None = None
    when_text: str | None = None


class Heard(_Strict):
    intent: Intent
    entries: list[HeardEntry] = []
    stock: list[HeardStock] = []
    question: HeardQuestion | None = None
