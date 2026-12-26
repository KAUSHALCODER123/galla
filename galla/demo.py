"""The demo shop. Made-up people, set up so that tomorrow is ₹4,000 short the moment it opens."""
from datetime import datetime, timedelta
from uuid import UUID

from .core.dates import midday, shop_day
from .core.entries import ROLE_FOR, EntryType, effect
from .core.script import keys
from .store.shop import NewEntry, ShopStore

E = EntryType


def fill(store: ShopStore, user_id: UUID, now: datetime) -> None:
    today = shop_day(now)

    def write(kind: EntryType, name: UUID | None, rupees: int, days_ago: int) -> None:
        day = today - timedelta(days=days_ago)
        entry = NewEntry(kind, rupees * 100, effect(kind, rupees * 100), name, midday(day), day)
        store.add_entry(entry, user_id=user_id, via="demo")
        if name and (role := ROLE_FOR.get(kind)):
            store.add_role(name, role)

    ramesh = store.add_person("Ramesh", "Gali 4")
    sunita = store.add_person("Sunita", "Mandir ke paas")
    imran = store.add_person("Imran", "Tailor")
    kavita = store.add_person("Kavita", "Gali 2")
    suresh = store.add_person("Suresh")
    gupta = store.add_person("Gupta Traders", "Aata, cheeni")

    write(E.CREDIT_SALE, ramesh, 1800, 24)
    write(E.PAYMENT_RECEIVED, ramesh, 800, 12)
    write(E.CREDIT_SALE, ramesh, 1500, 6)
    write(E.CREDIT_SALE, sunita, 2000, 48)
    write(E.CREDIT_SALE, imran, 640, 5)
    write(E.CREDIT_SALE, kavita, 900, 20)
    write(E.PAYMENT_RECEIVED, kavita, 900, 9)
    write(E.LOAN_TAKEN, suresh, 10000, 27)
    write(E.PURCHASE_CREDIT, gupta, 8000, 8)
    write(E.EXPENSE, None, 800, 3)
    write(E.EXPENSE, None, 250, 1)
    write(E.DAILY_SALES, None, 7400, 2)
    write(E.DAILY_SALES, None, 6900, 1)

    tomorrow = today + timedelta(days=1)
    store.add_due(party_id=ramesh, to_pay=False, amount=250000, day=tomorrow, words=None)
    store.add_due(party_id=suresh, to_pay=True, amount=1000000, day=tomorrow, words=None)
    store.add_due(party_id=gupta, to_pay=True, amount=800000, day=today + timedelta(days=6), words=None)

    # An hour ago, so that a sale said now is clearly not in it and Galla does not have to ask.
    store.add_count(cash=600000, bank=None, expected=None, at=now - timedelta(hours=1), day=today, draft_id=None)

    def stock(name: str, *signals: tuple[str, int, str | None]) -> UUID:
        item = store.item(name, " ".join(keys(name)))
        for kind, days_ago, quantity in signals:
            store.add_stock_event(item, kind, quantity, now - timedelta(days=days_ago), None)
        return item

    stock("Maggi", ("arrived", 15, "2 carton"), ("ran_out", 11, None), ("arrived", 9, "2 carton"), ("ran_out", 4, None))
    stock("Oats", ("asked_for", 9, None), ("asked_for", 5, None), ("asked_for", 2, None))
    stock("Tel", ("arrived", 5, "5 litre"), ("arrived", 3, "5 litre"), ("arrived", 1, "5 litre"))
    stock("Biscuit", ("arrived", 41, "3 carton"), ("still_there", 2, None))
