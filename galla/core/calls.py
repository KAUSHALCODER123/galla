"""When Galla rings next. No answer: once more after 20 minutes, then nothing until the next day."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from .dates import INDIA

RING_AGAIN_AFTER = timedelta(minutes=20)
RINGS = 2
STILL_WORTH_RINGING = timedelta(minutes=60)  # the app may be opened a little after the time
DONE_EARLY = timedelta(hours=3)  # the shopkeeper called Galla themselves this evening


@dataclass(frozen=True)
class PastCall:
    at: datetime
    answered: bool
    talked: bool  # the shopkeeper said something


@dataclass(frozen=True)
class Schedule:
    at: time
    days: frozenset[int]  # Monday is 0
    since: datetime  # a time that had already gone by when this was set does not ring


def next_ring(schedule: Schedule | None, past: Iterable[PastCall], now: datetime) -> datetime | None:
    """May be a little in the past, which means: ring now."""
    if schedule is None:
        return None
    calls, today = list(past), now.astimezone(INDIA).date()
    for ahead in range(-1, 9):
        day = today + timedelta(days=ahead)
        slot = datetime.combine(day, schedule.at, INDIA)
        if day.weekday() not in schedule.days or slot < schedule.since:
            continue
        over = slot + RINGS * STILL_WORTH_RINGING
        if any(c.answered and ((slot <= c.at < over) or (c.talked and slot - DONE_EARLY <= c.at < slot)) for c in calls):
            continue
        missed = [c.at for c in calls if not c.answered and slot <= c.at < over]
        if len(missed) >= RINGS:
            continue
        due = max(missed) + RING_AGAIN_AFTER if missed else slot
        if now <= due + STILL_WORTH_RINGING:
            return due
    return None
