import datetime
from typing import List

from . import rules
from .bdays import Holidays, last_bday_of_month, prev_bday, third_friday
from .model import Finding, show
from .readers import Rows, parse_date, parse_month


def index_expiry(year: int, month: int, holidays: Holidays) -> datetime.date:
    day = third_friday(year, month)
    while day in holidays["index"] or day.weekday() >= 5:
        day = prev_bday(day, holidays, "index")
    return day


def energy_expiry(year: int, month: int, holidays: Holidays) -> datetime.date:
    month -= 2
    if month < 1:
        year, month = year - 1, month + 12
    day = last_bday_of_month(year, month, holidays, "energy")
    if month == 12:
        before_xmas = prev_bday(datetime.date(year, 12, 25), holidays, "energy")
        before_new_year = prev_bday(datetime.date(year + 1, 1, 1), holidays, "energy")
        if day in (before_xmas, before_new_year):
            day = prev_bday(day, holidays, "energy")
    return day


def check_expiry(rows: Rows, holidays: Holidays, name: str) -> List[Finding]:
    found: List[Finding] = []
    for line, row in rows:
        year, month = parse_month(row["contract_month"], name, "line %d" % line)
        stated = parse_date(row["expiry_date"], name, "line %d" % line)
        if row["rule"] == "third-friday-index":
            check, want = "expiry-index", index_expiry(year, month, holidays)
        else:
            check, want = "expiry-energy", energy_expiry(year, month, holidays)
        if stated != want:
            found.append(Finding(check, "%s:%d" % (show(name), line), "error", "%s %s expiry_date is %s but the written rule gives %s" % (show(row["root"]), row["contract_month"], stated.isoformat(), want.isoformat())))
    return found
