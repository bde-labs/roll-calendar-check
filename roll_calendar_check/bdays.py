import datetime
from typing import Dict, Set

Holidays = Dict[str, Set[datetime.date]]


def is_bday(day: datetime.date, holidays: Holidays, calendar: str) -> bool:
    return day.weekday() < 5 and day not in holidays.get(calendar, set())


def prev_bday(day: datetime.date, holidays: Holidays, calendar: str) -> datetime.date:
    """The last business day strictly before day."""
    day -= datetime.timedelta(days=1)
    while not is_bday(day, holidays, calendar):
        day -= datetime.timedelta(days=1)
    return day


def next_bday(day: datetime.date, holidays: Holidays, calendar: str) -> datetime.date:
    """The first business day strictly after day."""
    day += datetime.timedelta(days=1)
    while not is_bday(day, holidays, calendar):
        day += datetime.timedelta(days=1)
    return day


def third_friday(year: int, month: int) -> datetime.date:
    first = datetime.date(year, month, 1)
    return first + datetime.timedelta(days=(4 - first.weekday()) % 7 + 14)


def last_bday_of_month(year: int, month: int, holidays: Holidays, calendar: str) -> datetime.date:
    nxt = datetime.date(year + month // 12, month % 12 + 1, 1)
    return prev_bday(nxt, holidays, calendar)
