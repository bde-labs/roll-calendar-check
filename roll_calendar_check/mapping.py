import datetime
import decimal
from typing import Any, Dict, List, Tuple

from . import rules
from .bdays import Holidays, next_bday
from .model import Finding, show
from .readers import Rows, parse_date


def check_mapping(doc: Dict[str, Any], name: str) -> List[Finding]:
    found: List[Finding] = []
    shown = show(name)
    for symbol, entries in doc["result"].items():
        for i, e in enumerate(entries):
            where = "%s:%s[%d]" % (shown, show(symbol), i)
            d0, d1 = e["d0"], e["d1"]
            if d0 >= d1:
                found.append(Finding("mapping-intervals", where, "error", "d0 %s is not before d1 %s" % (d0, d1)))
            if i > 0 and entries[i - 1]["d1"] != d0:
                kind = "gap" if entries[i - 1]["d1"] < d0 else "overlap"
                found.append(Finding("mapping-intervals", where, "error", "%s: d0 %s does not equal the previous d1 %s" % (kind, d0, entries[i - 1]["d1"])))
    for key in ("partial", "not_found"):
        if doc.get(key):
            found.append(Finding("mapping-intervals", "%s:%s" % (shown, key), "warning", "%s is not empty: %s" % (key, show(str(doc[key]), 60))))
    if doc.get("status", 0) != 0:
        found.append(Finding("mapping-intervals", "%s:status" % shown, "warning", "status is %s, not 0 (OK)" % show(str(doc["status"]))))
    return found


def gap_text(prior: decimal.Decimal, new: decimal.Decimal) -> str:
    points = new - prior
    sign = "+" if points >= 0 else "-"
    pct = "n/a" if prior == 0 else "%s%s%%" % ("+" if points >= 0 else "-", abs(points / prior * 100).quantize(decimal.Decimal("0.01")))
    return "%s%s points (%s)" % (sign, abs(points), pct)


def check_boundaries(doc: Dict[str, Any], contracts: Rows, bars: Rows, holidays: Holidays, name: str, bars_name: str) -> List[Finding]:
    found: List[Finding] = []
    by_id = {row["instrument_id"]: row for _, row in contracts}
    for symbol, entries in doc["result"].items():
        if not symbol.endswith(".c.0"):
            continue
        series = sorted(((r["date"], line, r) for line, r in bars if r["symbol"] == symbol), key=lambda t: t[0])
        valid: List[str] = []
        for i in range(1, len(entries)):
            where = "%s:%s[%d]" % (show(name), show(symbol), i)
            prev, cur = by_id.get(entries[i - 1]["s"]), entries[i]
            if prev is None:
                found.append(Finding("roll-boundary", where, "warning", "instrument id %s is not in the contract list, so its expiry is unknown" % show(entries[i - 1]["s"])))
                continue
            expiry = parse_date(prev["expiry_date"], name, "contract")
            d0 = parse_date(cur["d0"], name, "d0")
            latest = next_bday(expiry, holidays, rules.CALENDAR_OF_RULE[prev["rule"]])
            if d0 <= expiry or d0 > latest:
                found.append(Finding("roll-boundary", where, "error", "d0 %s must be after the expiry %s and no later than the next business day %s" % (cur["d0"], expiry.isoformat(), latest.isoformat())))
            else:
                valid.append(cur["d0"])
        found.extend(check_bars(series, entries, valid, name, bars_name, symbol))
    return found


def check_bars(series: List[Tuple[str, int, Dict[str, str]]], entries: List[Dict[str, Any]], valid: List[str], name: str, bars_name: str, symbol: str) -> List[Finding]:
    found: List[Finding] = []
    bounds = [e["d0"] for e in entries[1:]]
    for (d_prev, _, prev), (d_cur, line, cur) in zip(series, series[1:]):
        where = "%s:%d" % (show(bars_name), line)
        inside = [b for b in bounds if d_prev < b <= d_cur]
        changed = prev["instrument_id"] != cur["instrument_id"]
        if changed and not inside:
            found.append(Finding("roll-boundary", where, "error", "%s instrument_id changes from %s to %s on %s with no mapping d0" % (show(symbol), show(prev["instrument_id"]), show(cur["instrument_id"]), d_cur)))
        elif inside and not changed:
            found.append(Finding("roll-boundary", where, "error", "mapping d0 %s has no instrument_id change in the bars of %s" % (inside[0], show(symbol))))
        elif inside and inside[0] in valid:
            found.append(Finding("roll-boundary", where, "note", "unadjusted-roll-gap: %s %s prior close %s to new open %s is %s; no price is adjusted" % (show(symbol), inside[0], prev["close"], cur["open"], gap_text(decimal.Decimal(prev["close"]), decimal.Decimal(cur["open"])))))
    return found
