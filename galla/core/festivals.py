"""Festival days, when shops sell more than usual. Checked on 26 Dec 2026 against drikpanchang.com and officeholidays.com.

After the last day here Galla says nothing about festivals. Add the next year before it starts."""
from datetime import date, timedelta

BEFORE, AFTER = timedelta(days=7), timedelta(days=1)
DAYS = (
    date(2026, 11, 8), date(2026, 12, 25),  # Diwali, Christmas
    date(2027, 1, 14), date(2027, 1, 15),  # Makar Sankranti, Pongal
    date(2027, 3, 10), date(2027, 3, 22), date(2027, 4, 7), date(2027, 4, 14),  # Eid, Holi, Ugadi and Gudi Padwa, Baisakhi
    date(2027, 5, 17), date(2027, 8, 17), date(2027, 9, 4), date(2027, 9, 12),  # Bakrid, Rakhi, Ganesh Chaturthi, Onam
    date(2027, 10, 9), date(2027, 10, 29), date(2027, 12, 25),  # Dussehra, Diwali, Christmas
)


def festival_time(day: date) -> bool:
    """In the week before a festival, on it, or the day after."""
    return any(festival - BEFORE <= day <= festival + AFTER for festival in DAYS)
