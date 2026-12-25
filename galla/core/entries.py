"""Every kind of money entry, and what each does to cash, bank and a person's balance.

A positive balance means they owe the shop. A negative one means the shop owes them.
"""
from dataclasses import dataclass
from enum import StrEnum


class EntryType(StrEnum):
    CREDIT_SALE = "credit_sale"
    CASH_LENT = "cash_lent"
    PAYMENT_RECEIVED = "payment_received"
    DAILY_SALES = "daily_sales"
    LOAN_TAKEN = "loan_taken"
    LOAN_REPAID = "loan_repaid"
    INTEREST_PAID = "interest_paid"
    PURCHASE_CREDIT = "purchase_credit"
    PURCHASE_CASH = "purchase_cash"
    SUPPLIER_PAID = "supplier_paid"
    EXPENSE = "expense"
    OWNER_TOOK = "owner_took"
    OWNER_ADDED = "owner_added"
    CUSTOMER_RETURN = "customer_return"
    SUPPLIER_RETURN = "supplier_return"
    DISCOUNT_GIVEN = "discount_given"
    DISCOUNT_RECEIVED = "discount_received"
    WRITE_OFF = "write_off"
    OPENING_BALANCE = "opening_balance"
    TRANSFER = "transfer"
    COUNT_ADJUSTMENT = "count_adjustment"


class Pot(StrEnum):
    CASH = "cash"
    BANK = "bank"


@dataclass(frozen=True)
class Effect:
    cash: int = 0
    bank: int = 0
    balance: int = 0

    def reversed(self) -> "Effect":
        return Effect(-self.cash, -self.bank, -self.balance)


@dataclass(frozen=True)
class Shape:
    """Direction of money (+1 in, -1 out) and of the person's balance."""

    money: int
    balance: int


E = EntryType
SHAPES: dict[EntryType, Shape] = {
    E.CREDIT_SALE: Shape(0, +1),
    E.CASH_LENT: Shape(-1, +1),
    E.PAYMENT_RECEIVED: Shape(+1, -1),
    E.DAILY_SALES: Shape(+1, 0),
    E.LOAN_TAKEN: Shape(+1, -1),
    E.LOAN_REPAID: Shape(-1, +1),
    E.INTEREST_PAID: Shape(-1, 0),
    E.PURCHASE_CREDIT: Shape(0, -1),
    E.PURCHASE_CASH: Shape(-1, 0),
    E.SUPPLIER_PAID: Shape(-1, +1),
    E.EXPENSE: Shape(-1, 0),
    E.OWNER_TOOK: Shape(-1, 0),
    E.OWNER_ADDED: Shape(+1, 0),
    E.CUSTOMER_RETURN: Shape(0, -1),
    E.SUPPLIER_RETURN: Shape(0, +1),
    E.DISCOUNT_GIVEN: Shape(0, -1),
    E.DISCOUNT_RECEIVED: Shape(0, +1),
    E.WRITE_OFF: Shape(0, -1),
}
# These depend on more than the type: see effect().
SPECIAL = {E.OPENING_BALANCE, E.TRANSFER, E.COUNT_ADJUSTMENT}
_REFUNDS = {E.CUSTOMER_RETURN: -1, E.SUPPLIER_RETURN: +1}

NEEDS_PARTY = {kind for kind, shape in SHAPES.items() if shape.balance} | {E.OPENING_BALANCE}

ROLE_FOR: dict[EntryType, str] = {
    E.CREDIT_SALE: "customer", E.CASH_LENT: "customer", E.CUSTOMER_RETURN: "customer",
    E.LOAN_TAKEN: "lender", E.LOAN_REPAID: "lender",
    E.PURCHASE_CREDIT: "supplier", E.SUPPLIER_PAID: "supplier", E.SUPPLIER_RETURN: "supplier",
}


def moves_money(kind: EntryType, refunded: bool = False) -> bool:
    if kind in SPECIAL:
        return kind is not E.OPENING_BALANCE
    return bool(SHAPES[kind].money) or (refunded and kind in _REFUNDS)


def effect(
    kind: EntryType,
    amount: int,
    pot: Pot = Pot.CASH,
    *,
    refunded: bool = False,
    positive: bool = True,
) -> Effect:
    """`positive`: they owe the shop (opening balance), money goes to the bank (transfer),
    or more cash than expected (count adjustment)."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    signed = amount if positive else -amount
    if kind is E.OPENING_BALANCE:
        return Effect(balance=signed)
    if kind is E.TRANSFER:
        return Effect(cash=-signed, bank=signed)
    if kind is E.COUNT_ADJUSTMENT:
        return Effect(cash=signed)
    shape = SHAPES[kind]
    money, balance = shape.money * amount, shape.balance * amount
    if refunded and kind in _REFUNDS:
        money, balance = _REFUNDS[kind] * amount, 0
    return Effect(
        cash=money if pot is Pot.CASH else 0,
        bank=money if pot is Pot.BANK else 0,
        balance=balance,
    )
