"""A debt paid in equal parts, every week or every month."""
from datetime import date, timedelta
from enum import StrEnum

from .dates import in_month

MOST = 60  # five years of months


class Every(StrEnum):
    WEEK = "week"
    MONTH = "month"


def pay_day(first: date, every: Every, number: int) -> date:
    """The day of a part, counting from 0. The 31st becomes the last day of a shorter month."""
    if every is Every.WEEK:
        return first + timedelta(days=7 * number)
    return in_month(first.year, first.month + number, first.day)


def how_many(first: date, every: Every, last: date) -> int:
    """Parts that fall on or before the last day."""
    return next((n for n in range(MOST + 1) if pay_day(first, every, n) > last), MOST)


def schedule(first: date, every: Every, times: int, each: int, total: int) -> list[tuple[date, int]]:
    """Days and amounts. They add up to the total, so the last part can be smaller."""
    return [(pay_day(first, every, n), min(each, total - n * each)) for n in range(times) if total > n * each]
