"""Rows of a bank statement, as the document reader saw them, turned into papers like those of a pasted message.

A row's amount is trusted when the printed balance moved by exactly that much. Otherwise the shopkeeper is asked.
"""
from itertools import pairwise

from ..core.amounts import parse_printed_amount
from .bill import Row
from .message import Paper, PaperKind

MOST_ROWS = 100


def _moved(row: Row) -> int | None:
    """In paise, + in and - out. None when it is not clear which."""
    came, went = parse_printed_amount(row.paid_in or ""), parse_printed_amount(row.paid_out or "")
    if bool(came) == bool(went):
        return None
    return came or -(went or 0)


def _checked(rows: list[Row]) -> set[int]:
    """The rows whose balance fits the row before. Some banks print the newest row first."""
    seen = [(_moved(r), parse_printed_amount(r.balance or "")) for r in rows]

    def fits(newest_first: bool) -> set[int]:
        found = set()
        for i, ((moved, balance), (next_moved, next_balance)) in enumerate(pairwise(seen)):
            change = moved if newest_first else next_moved
            if balance is None or next_balance is None or change is None:
                continue
            if (balance - next_balance if newest_first else next_balance - balance) == change:
                found.add(i if newest_first else i + 1)
        return found
    return max(fits(False), fits(True), key=len)


def to_papers(rows: list[Row]) -> list[tuple[Paper, bool]]:
    """What came in and went out, with whether the amount was checked against the balance."""
    rows = rows[:MOST_ROWS]
    sure = _checked(rows)
    papers = []
    for i, row in enumerate(rows):
        moved = _moved(row)
        if moved is None or not (name := (row.name or "").strip()):
            continue
        kind = PaperKind.RECEIVED if moved > 0 else PaperKind.PAID
        amount = row.paid_in if moved > 0 else row.paid_out
        papers.append((Paper(kind=kind, name=name, amount_text=amount, date_text=row.date), i in sure))
    return papers
