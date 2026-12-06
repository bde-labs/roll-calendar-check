import csv
import datetime
import decimal
import io
import json
from typing import Any, Dict, List, Tuple

from . import rules
from .bdays import Holidays
from .model import InputError, show

Rows = List[Tuple[int, Dict[str, str]]]


def parse_date(text: str, name: str, where: str) -> datetime.date:
    try:
        if len(text) != 10 or text[4] != "-" or text[7] != "-":
            raise ValueError(text)
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise InputError("%s: %s: not a date written YYYY-MM-DD" % (name, where))


def parse_month(text: str, name: str, where: str) -> Tuple[int, int]:
    try:
        if len(text) != 7 or text[4] != "-":
            raise ValueError(text)
        year, month = int(text[:4]), int(text[5:])
        datetime.date(year, month, 1)
        return year, month
    except ValueError:
        raise InputError("%s: %s: not a month written YYYY-MM" % (name, where))


def parse_price(text: str, name: str, where: str) -> decimal.Decimal:
    try:
        value = decimal.Decimal(text)
    except decimal.InvalidOperation:
        raise InputError("%s: %s: not a number" % (name, where))
    if not value.is_finite() or value < 0 or len(text) > 20:
        raise InputError("%s: %s: not a usable price" % (name, where))
    return value


def read_csv(text: str, name: str, columns: tuple) -> Rows:
    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader, None)
        if header is None or tuple(header) != columns:
            raise InputError("%s: the header must be %s" % (name, ",".join(columns)))
        rows: Rows = []
        for fields in reader:
            if len(fields) != len(columns):
                raise InputError("%s:%d: expected %d fields, found %d" % (name, reader.line_num, len(columns), len(fields)))
            rows.append((reader.line_num, dict(zip(columns, fields))))
    except csv.Error:
        raise InputError("%s: not readable as CSV" % name)
    if not rows:
        raise InputError("%s: no data rows" % name)
    return rows


def load_holidays(text: str, name: str) -> Holidays:
    out: Holidays = {c: set() for c in rules.CALENDARS}
    for line, row in read_csv(text, name, rules.HOLIDAY_COLUMNS):
        if row["calendar"] not in rules.CALENDARS:
            raise InputError("%s:%d: calendar must be index or energy" % (name, line))
        out[row["calendar"]].add(parse_date(row["date"], name, "line %d" % line))
    return out


def load_contracts(text: str, name: str) -> Rows:
    rows = read_csv(text, name, rules.CONTRACT_COLUMNS)
    seen = set()
    for line, row in rows:
        if row["rule"] not in rules.RULES:
            raise InputError("%s:%d: rule must be third-friday-index or second-month-last-bday" % (name, line))
        if row["root"] == "" or row["instrument_id"] == "" or row["instrument_id"] in seen:
            raise InputError("%s:%d: root and a unique instrument_id are required" % (name, line))
        seen.add(row["instrument_id"])
        parse_month(row["contract_month"], name, "line %d" % line)
        parse_date(row["expiry_date"], name, "line %d" % line)
    return rows


def load_bars(text: str, name: str) -> Rows:
    rows = read_csv(text, name, rules.BAR_COLUMNS)
    seen = set()
    for line, row in rows:
        parse_date(row["date"], name, "line %d" % line)
        for col in ("open", "high", "low", "close"):
            parse_price(row[col], name, "line %d" % line)
        if row["symbol"] == "" or row["instrument_id"] == "" or (row["symbol"], row["date"]) in seen:
            raise InputError("%s:%d: a symbol, an instrument_id and one bar per symbol and date are required" % (name, line))
        seen.add((row["symbol"], row["date"]))
    return rows


def load_mapping(text: str, name: str) -> Dict[str, Any]:
    try:
        doc = json.loads(text)
    except (ValueError, RecursionError):
        raise InputError("%s: not valid JSON" % name)
    result = doc.get("result") if isinstance(doc, dict) else None
    if not isinstance(result, dict):
        raise InputError("%s: expected an object with a result object" % name)
    for symbol, entries in result.items():
        ok = isinstance(entries, list) and all(isinstance(e, dict) and all(isinstance(e.get(k), str) for k in ("d0", "d1", "s")) for e in entries)
        if not ok:
            raise InputError("%s: %s: expected a list of entries with d0, d1 and s text" % (name, show(symbol)))
        for e in entries:
            parse_date(e["d0"], name, show(symbol) + " d0")
            parse_date(e["d1"], name, show(symbol) + " d1")
    if not isinstance(doc.get("status", 0), int) or isinstance(doc.get("status", 0), bool):
        raise InputError("%s: status must be a whole number" % name)
    return doc
