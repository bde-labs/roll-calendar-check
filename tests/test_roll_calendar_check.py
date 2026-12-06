import contextlib
import datetime
import decimal
import io
import json
import os
import sys
from typing import Any, Dict, List, Optional
import unittest

from roll_calendar_check import rules
from roll_calendar_check.bdays import is_bday, next_bday, prev_bday, third_friday
from roll_calendar_check.cli import check_texts, main
from roll_calendar_check.expiry import energy_expiry, index_expiry
from roll_calendar_check.mapping import gap_text
from roll_calendar_check.model import InputError, render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLEAN = [0, "findings: 0 errors, 0 warnings, 0 notes" + chr(10), ""]
NAMES = {"--contracts": "c.csv", "--holidays": "h.csv", "--mapping": "m.json", "--bars": "b.csv"}
HOLIDAYS = "calendar,date" + chr(10) + "index,2026-12-25" + chr(10) + "index,2027-01-01" + chr(10) + "energy,2026-12-25" + chr(10) + "energy,2027-01-01" + chr(10)
HEADER = "root,rule,contract_month,expiry_date,instrument_id" + chr(10)
BAR_HEADER = "date,symbol,instrument_id,open,high,low,close" + chr(10)


def sample(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


def run(argv: List[str]) -> List[Any]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return [code, out.getvalue(), err.getvalue()]


def contract(rule: str, month: str, expiry: str, ident: str) -> str:
    return "X,%s,%s,%s,%s" % (rule, month, expiry, ident) + chr(10)


def bar(date: str, ident: str, open_: str = "100", close: str = "100", symbol: str = "X.c.0") -> str:
    return "%s,%s,%s,%s,%s,%s,%s" % (date, symbol, ident, open_, open_, close, close) + chr(10)


def mapping(entries: List[Any], **extra: Any) -> str:
    doc: Dict[str, Any] = {"result": {"X.c.0": [{"d0": a, "d1": b, "s": s} for a, b, s in entries]}}
    doc.update(extra)
    return json.dumps(doc)


def lines(contracts: str, holidays: str = HOLIDAYS, maps: Optional[str] = None, bars: Optional[str] = None) -> List[str]:
    texts = {"--contracts": HEADER + contracts, "--holidays": holidays}
    if maps is not None:
        texts["--mapping"] = maps
    if bars is not None:
        texts["--bars"] = BAR_HEADER + bars
    return render(check_texts(texts, NAMES), rules.ID_ORDER).splitlines()


def hits(got: List[str]) -> List[str]:
    return [ln.split(": ")[0] + " " + ln.split(": ")[1] for ln in got if not ln.startswith("findings:")]


TWO = contract("third-friday-index", "2023-03", "2023-03-17", "1") + contract("third-friday-index", "2023-06", "2023-06-16", "2")
ENTRIES = [("2023-01-01", "2023-03-19", "1"), ("2023-03-19", "2023-06-18", "2")]


class RollTests(unittest.TestCase):
    def test_clean_contract_list_exits_0(self) -> None:
        self.assertEqual(run(["--contracts", sample("contracts.csv"), "--holidays", sample("holidays.csv")]), CLEAN)
        self.assertEqual(lines(TWO), ["findings: 0 errors, 0 warnings, 0 notes"])

    def test_required_index_vectors(self) -> None:
        got = [index_expiry(y, m, {"index": set(), "energy": set()}).isoformat() for y, m in ((2026, 12), (2027, 3), (2027, 6), (2027, 9))]
        self.assertEqual(got, ["2026-12-18", "2027-03-19", "2027-06-18", "2027-09-17"])
        self.assertEqual(third_friday(2023, 3), datetime.date(2023, 3, 17))

    def test_wrong_index_expiry_fails(self) -> None:
        got = lines(contract("third-friday-index", "2023-03", "2023-03-16", "1"))
        self.assertEqual(hits(got), ["expiry-index c.csv:2 error"])
        self.assertIn("X 2023-03 expiry_date is 2023-03-16 but the written rule gives 2023-03-17", got[0])

    def test_holiday_on_the_third_friday_moves_the_expected_date(self) -> None:
        holidays = HOLIDAYS + "index,2023-03-17" + chr(10)
        self.assertEqual(lines(contract("third-friday-index", "2023-03", "2023-03-16", "1"), holidays), ["findings: 0 errors, 0 warnings, 0 notes"])
        self.assertEqual(hits(lines(contract("third-friday-index", "2023-03", "2023-03-17", "1"), holidays)), ["expiry-index c.csv:2 error"])
        shifted = HOLIDAYS + "index,2023-03-17" + chr(10) + "index,2023-03-16" + chr(10)
        self.assertEqual(lines(contract("third-friday-index", "2023-03", "2023-03-15", "1"), shifted), ["findings: 0 errors, 0 warnings, 0 notes"])

    def test_brent_february_vector_passes_and_dec_31_fails(self) -> None:
        self.assertEqual(lines(contract("second-month-last-bday", "2027-02", "2026-12-30", "1")), ["findings: 0 errors, 0 warnings, 0 notes"])
        got = lines(contract("second-month-last-bday", "2027-02", "2026-12-31", "1"))
        self.assertEqual(hits(got), ["expiry-energy c.csv:2 error"])
        self.assertIn("the written rule gives 2026-12-30", got[0])

    def test_energy_rule_other_months_and_the_christmas_eve_case(self) -> None:
        none = {"index": set(), "energy": set()}
        self.assertEqual(energy_expiry(2027, 3, none).isoformat(), "2027-01-29")
        self.assertEqual(energy_expiry(2027, 1, none).isoformat(), "2026-11-30")
        self.assertEqual(energy_expiry(2027, 2, none).isoformat(), "2026-12-30")
        xmas = {"index": set(), "energy": {datetime.date(2023, 12, 25), datetime.date(2024, 1, 1)}}
        self.assertEqual(energy_expiry(2024, 2, xmas).isoformat(), "2023-12-28")
        self.assertEqual(energy_expiry(2024, 3, xmas).isoformat(), "2024-01-31")
        eve = {"index": set(), "energy": {datetime.date(2026, 12, 31), datetime.date(2027, 1, 1)}}
        self.assertEqual(energy_expiry(2027, 2, eve).isoformat(), "2026-12-29")

    def test_business_day_helpers(self) -> None:
        hol = {"index": {datetime.date(2026, 12, 25)}, "energy": set()}
        self.assertFalse(is_bday(datetime.date(2026, 12, 25), hol, "index"))
        self.assertTrue(is_bday(datetime.date(2026, 12, 25), hol, "energy"))
        self.assertEqual(prev_bday(datetime.date(2026, 12, 28), hol, "index"), datetime.date(2026, 12, 24))
        self.assertEqual(next_bday(datetime.date(2023, 3, 17), hol, "index"), datetime.date(2023, 3, 20))

    def test_mapping_gap_fails(self) -> None:
        got = lines(TWO, maps=mapping([("2023-01-01", "2023-03-19", "1"), ("2023-03-20", "2023-06-18", "2")]))
        self.assertEqual(hits(got), ["mapping-intervals m.json:X.c.0[1] error"])
        self.assertIn("gap: d0 2023-03-20 does not equal the previous d1 2023-03-19", got[0])

    def test_mapping_overlap_fails(self) -> None:
        got = lines(TWO, maps=mapping([("2023-01-01", "2023-03-19", "1"), ("2023-03-18", "2023-06-18", "2")]))
        self.assertEqual(hits(got), ["mapping-intervals m.json:X.c.0[1] error"])
        self.assertIn("overlap", got[0])

    def test_d0_must_be_before_d1(self) -> None:
        got = lines(TWO, maps=mapping([("2023-03-19", "2023-03-19", "1")]))
        self.assertEqual(hits(got), ["mapping-intervals m.json:X.c.0[0] error"])

    def test_not_found_partial_and_status_warn(self) -> None:
        got = lines(TWO, maps=mapping(ENTRIES, not_found=["Y.c.0"]))
        self.assertEqual(hits(got), ["mapping-intervals m.json:not_found warning"])
        both = lines(TWO, maps=mapping(ENTRIES, partial=["Y.c.1"], not_found=[], status=2))
        self.assertEqual(hits(both), ["mapping-intervals m.json:partial warning", "mapping-intervals m.json:status warning"])
        self.assertEqual(lines(TWO, maps=mapping(ENTRIES, partial=[], not_found=[], status=0))[-1], "findings: 0 errors, 0 warnings, 0 notes")

    def test_boundary_before_expiry_fails(self) -> None:
        early = [("2023-01-01", "2023-03-17", "1"), ("2023-03-17", "2023-06-18", "2")]
        bars = bar("2023-03-16", "1") + bar("2023-03-17", "2")
        got = lines(TWO, maps=mapping(early), bars=bars)
        self.assertEqual(hits(got), ["roll-boundary m.json:X.c.0[1] error"])
        self.assertIn("must be after the expiry 2023-03-17", got[0])

    def test_boundary_after_the_next_business_day_fails(self) -> None:
        late = [("2023-01-01", "2023-03-21", "1"), ("2023-03-21", "2023-06-18", "2")]
        got = lines(TWO, maps=mapping(late), bars=bar("2023-03-17", "1") + bar("2023-03-22", "2"))
        self.assertEqual(hits(got)[0], "roll-boundary m.json:X.c.0[1] error")
        self.assertIn("no later than the next business day 2023-03-20", got[0])

    def test_boundary_on_sunday_after_a_friday_expiry_passes(self) -> None:
        got = lines(TWO, maps=mapping(ENTRIES), bars=bar("2023-03-17", "1", close="100") + bar("2023-03-20", "2", open_="101"))
        self.assertEqual(hits(got), ["roll-boundary b.csv:3 note"])
        self.assertEqual(got[-1], "findings: 0 errors, 0 warnings, 1 notes (roll-boundary 1)")

    def test_unmapped_instrument_change_fails(self) -> None:
        bars = bar("2023-03-17", "1") + bar("2023-03-20", "2") + bar("2023-04-03", "3")
        got = lines(TWO, maps=mapping(ENTRIES), bars=bars)
        self.assertEqual(hits(got), ["roll-boundary b.csv:3 note", "roll-boundary b.csv:4 error"])
        self.assertIn("changes from 2 to 3 on 2023-04-03 with no mapping d0", got[1])

    def test_d0_without_an_instrument_change_fails(self) -> None:
        got = lines(TWO, maps=mapping(ENTRIES), bars=bar("2023-03-17", "1") + bar("2023-03-20", "1"))
        self.assertEqual(hits(got), ["roll-boundary b.csv:3 error"])
        self.assertIn("mapping d0 2023-03-19 has no instrument_id change", got[0])

    def test_roll_gap_note_is_printed(self) -> None:
        got = lines(TWO, maps=mapping(ENTRIES), bars=bar("2023-03-17", "1", close="4000.00") + bar("2023-03-20", "2", open_="4010.25"))
        self.assertEqual(got[0], "roll-boundary b.csv:3: note: unadjusted-roll-gap: X.c.0 2023-03-19 prior close 4000.00 to new open 4010.25 is +10.25 points (+0.26%); no price is adjusted")
        self.assertEqual(gap_text(decimal.Decimal("200"), decimal.Decimal("190")), "-10 points (-5.00%)")
        self.assertEqual(gap_text(decimal.Decimal("0"), decimal.Decimal("5")), "+5 points (n/a)")

    def test_unknown_instrument_and_other_symbols_are_handled(self) -> None:
        got = lines(TWO, maps=mapping([("2023-01-01", "2023-03-19", "9"), ("2023-03-19", "2023-06-18", "2")]), bars=bar("2023-03-17", "9") + bar("2023-03-20", "2"))
        self.assertEqual(hits(got), ["roll-boundary m.json:X.c.0[1] warning"])
        other = json.dumps({"result": {"X.v.0": [{"d0": "2023-01-01", "d1": "2023-03-19", "s": "1"}, {"d0": "2023-03-19", "d1": "2023-06-18", "s": "2"}]}})
        self.assertEqual(lines(TWO, maps=other, bars=bar("2023-03-17", "1", symbol="X.v.0")), ["findings: 0 errors, 0 warnings, 0 notes"])

    def test_committed_samples(self) -> None:
        good = run(["--contracts", sample("contracts.csv"), "--holidays", sample("holidays.csv"), "--mapping", sample("mapping.json"), "--bars", sample("bars.csv")])
        self.assertEqual((good[0], good[1].count("unadjusted-roll-gap"), good[2]), (0, 2, ""))
        bad = run(["--contracts", sample("contracts-bad.csv"), "--holidays", sample("holidays.csv")])
        self.assertEqual((bad[0], bad[1].splitlines()[-1]), (1, "findings: 2 errors, 0 warnings, 0 notes (expiry-index 1, expiry-energy 1)"))
        worse = run(["--contracts", sample("contracts.csv"), "--holidays", sample("holidays.csv"), "--mapping", sample("mapping-bad.json"), "--bars", sample("bars-bad.csv")])
        self.assertEqual((worse[0], worse[1].splitlines()[-1]), (1, "findings: 4 errors, 3 warnings, 1 notes (mapping-intervals 5, roll-boundary 3)"))
        names = sorted(os.listdir(os.path.join(ROOT, "samples")))
        self.assertEqual(names, ["bars-bad.csv", "bars.csv", "contracts-bad.csv", "contracts-malformed.csv", "contracts.csv", "holidays.csv", "mapping-bad.json", "mapping.json"])

    def test_malformed_csv_exits_2(self) -> None:
        got = run(["--contracts", sample("contracts-malformed.csv"), "--holidays", sample("holidays.csv")])
        self.assertEqual(got, [2, "", "error: contracts-malformed.csv:2: expected 5 fields, found 3" + chr(10)])

    def test_bad_values_exit_2(self) -> None:
        cases = [
            ({"--contracts": "root,rule" + chr(10) + "a,b" + chr(10)}, "the header must be"),
            ({"--contracts": HEADER}, "no data rows"),
            ({"--contracts": HEADER + contract("weekly", "2023-03", "2023-03-17", "1")}, "rule must be"),
            ({"--contracts": HEADER + contract("third-friday-index", "2023-3", "2023-03-17", "1")}, "not a month"),
            ({"--contracts": HEADER + contract("third-friday-index", "2023-03", "2023-02-30", "1")}, "not a date"),
            ({"--contracts": HEADER + TWO + contract("third-friday-index", "2023-09", "2023-09-15", "2")}, "unique instrument_id"),
            ({"--holidays": "calendar,date" + chr(10) + "bond,2026-12-25" + chr(10)}, "calendar must be"),
            ({"--mapping": "[1]"}, "expected an object with a result object"),
            ({"--mapping": "{"}, "not valid JSON"),
            ({"--mapping": json.dumps({"result": {"X.c.0": [{"d0": "2023-01-01"}]}})}, "list of entries"),
            ({"--mapping": json.dumps({"result": {}, "status": "x"})}, "status must be a whole number"),
            ({"--mapping": mapping(ENTRIES), "--bars": BAR_HEADER + bar("2023-03-17", "1", open_="x")}, "not a number"),
            ({"--mapping": mapping(ENTRIES), "--bars": BAR_HEADER + bar("2023-03-17", "1") + bar("2023-03-17", "2")}, "one bar per symbol and date"),
            ({"--mapping": mapping(ENTRIES), "--bars": BAR_HEADER + bar("2023-03-17", "1", open_="-1")}, "not a usable price"),
        ]
        for change, reason in cases:
            texts = {"--contracts": HEADER + TWO, "--holidays": HOLIDAYS}
            texts.update(change)
            with self.assertRaises(InputError, msg=reason) as ctx:
                check_texts(texts, NAMES)
            self.assertIn(reason, str(ctx.exception))

    def test_unreadable_and_wrong_files_exit_2(self) -> None:
        got = run(["--contracts", "no" + chr(233) + "/missing.csv", "--holidays", sample("holidays.csv")])
        self.assertEqual(got, [2, "", "error: no?/missing.csv: cannot read the file" + chr(10)])
        script = run(["--contracts", os.path.join(ROOT, "check"), "--holidays", sample("holidays.csv")])
        self.assertEqual(script, [2, "", "error: check: the header must be root,rule,contract_month,expiry_date,instrument_id" + chr(10)])

    def test_usage_exits_2(self) -> None:
        h, c = sample("holidays.csv"), sample("contracts.csv")
        for argv in ([], ["--bogus"], ["--contracts", c], ["--holidays", h], ["--contracts", c, "--holidays", h, "--bars", sample("bars.csv")], ["--contracts", c, "--contracts", c, "--holidays", h], ["--contracts", c, "--holidays"], ["--contracts", "", "--holidays", h], [c, h]):
            self.assertEqual(run(argv), [2, "", rules.USAGE + chr(10)], str(argv))


if __name__ == "__main__":
    unittest.main()
