"""Read spoken dates. The shop's day ends at 3 AM, so a 12:30 AM entry belongs to the day before."""
import calendar
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from .amounts import ONES
from .script import key, keys

INDIA = ZoneInfo("Asia/Kolkata")
DAY_ENDS_AT = time(3, 0)


def shop_day(moment: datetime, ends_at: time = DAY_ENDS_AT) -> date:
    local = moment.astimezone(INDIA)
    return local.date() - timedelta(days=1) if local.time() < ends_at else local.date()


def midday(day: date) -> datetime:
    """The stand-in time for something that happened on an earlier day."""
    return datetime.combine(day, time(12, 0), INDIA)


class When(StrEnum):
    PAST = "past"
    FUTURE = "future"


@dataclass(frozen=True)
class DateReading:
    """One day; or several to choose from; or neither, when the words name no day."""

    day: date | None = None
    choices: tuple[date, ...] = ()


def _words(text: str) -> set[str]:
    return {key(w) for w in text.split()}


_TODAY = _words("aaj today abhi")
_TOMORROW = _words("kal udya tomorrow")
_YESTERDAY = _words("kaal yesterday")
_TWO_DAYS = _words("parson parso parva")
_WEEKDAYS = [
    _words("somvar monday"), _words("mangalvar mangal tuesday"), _words("budhvar budh wednesday"),
    _words("guruvar brihaspativar veervar thursday"), _words("shukravar shukra jumma friday"),
    _words("shanivar shani saturday"), _words("ravivar itvar sunday"),
]
_MONTHS = [
    _words(names) for names in (
        "january jan", "february feb", "march", "april", "may", "june", "july", "august",
        "september", "october", "november", "december dec",
    )
]
_NEXT = _words("agle agla agli next pudhchya")
_LAST = _words("pichle pichhla pichhle last gaya")
_DAYS, _WEEK, _MONTH = _words("din days divas"), _words("hafte hafta week"), _words("mahine mahina month")
_DATE = _words("tareekh tarikh")
_FIRST = _words("pehli pahli")
_VAGUE = _words("diwali holi eid dussehra navratri pagaar salary shaadi")

ANY_DATE_WORD = set().union(
    _TODAY, _TOMORROW, _YESTERDAY, _TWO_DAYS, *_WEEKDAYS, _NEXT, _LAST, _DATE, _FIRST, _VAGUE, _MONTH, _WEEK,
)


def _in_month(year: int, month: int, day: int) -> date:
    year, month = year + (month - 1) // 12, (month - 1) % 12 + 1
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _count(word: str) -> int | None:
    return int(word) if word.isdigit() else ONES.get(word)


def parse_date(text: str, today: date, when: When) -> DateReading:
    words = keys(text)
    have = set(words)
    sign = 1 if when is When.FUTURE else -1
    if have & _VAGUE:
        return DateReading()
    try:
        return DateReading(date.fromisoformat(text.strip()))
    except ValueError:
        pass
    if have & _TODAY:
        return DateReading(today)
    if have & _YESTERDAY and when is When.PAST:
        return DateReading(today - timedelta(days=1))
    if have & (_TOMORROW | _YESTERDAY):
        return DateReading(today + timedelta(days=sign))
    if have & _TWO_DAYS:
        return DateReading(today + timedelta(days=2 * sign))

    for index, names in enumerate(_WEEKDAYS):
        if not have & names:
            continue
        ahead = (index - today.weekday()) % 7
        if when is When.PAST:
            return DateReading(today - timedelta(days=(today.weekday() - index) % 7 or 7))
        if have & _NEXT:
            # "Agle Friday" said on a Tuesday can mean this week's or the one after.
            if ahead == 0:
                return DateReading(today + timedelta(days=7))
            return DateReading(choices=(today + timedelta(days=ahead), today + timedelta(days=ahead + 7)))
        if ahead == 0:
            return DateReading(choices=(today, today + timedelta(days=7)))
        return DateReading(today + timedelta(days=ahead))

    if have & _MONTH and have & _FIRST:
        first = _in_month(today.year, today.month + 1, 1)
        return DateReading(choices=(today, first)) if today.day == 1 else DateReading(first)

    for i, word in enumerate(words):
        number = _count(word)
        if number is None:
            continue
        following = words[i + 1] if i + 1 < len(words) else ""
        if following in _DAYS:
            return DateReading(today + timedelta(days=number * sign))
        if following in _WEEK:
            return DateReading(today + timedelta(days=7 * number * sign))
        for index, names in enumerate(_MONTHS, start=1):
            if following in names and 1 <= number <= 31:
                year = today.year
                if when is When.FUTURE and (index, number) < (today.month, today.day):
                    year += 1
                if when is When.PAST and (index, number) > (today.month, today.day):
                    year -= 1
                return DateReading(_in_month(year, index, number))
        if (following in _DATE or len(words) == 1) and 1 <= number <= 31:
            passed = number <= today.day if when is When.FUTURE else number > today.day
            step = sign if passed else 0
            return DateReading(_in_month(today.year, today.month + step, number))
    return DateReading()
