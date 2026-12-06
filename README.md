# roll-calendar-check

Catch wrong futures expiry dates and broken continuous-contract roll mappings before they leak into a backtest.

[![Checks](https://github.com/bde-labs/roll-calendar-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/roll-calendar-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/roll-calendar-check roll-calendar-check --contracts contracts.csv --holidays holidays.csv

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/roll-calendar-check
roll-calendar-check --contracts contracts.csv --holidays holidays.csv

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/roll-calendar-check.git && cd roll-calendar-check
python3 -B -m roll_calendar_check --contracts samples/contracts.csv --holidays samples/holidays.csv --mapping samples/mapping.json --bars samples/bars.csv
python3 -B -m roll_calendar_check --contracts samples/contracts-bad.csv --holidays samples/holidays.csv
bash check
```

Output of `python3 -B -m roll_calendar_check --contracts samples/contracts-bad.csv --holidays samples/holidays.csv` (exit code 1):

```text
expiry-index contracts-bad.csv:3: error: XES 2023-03 expiry_date is 2023-03-16 but the written rule gives 2023-03-17
expiry-energy contracts-bad.csv:10: error: XBR 2027-02 expiry_date is 2026-12-31 but the written rule gives 2026-12-30
findings: 2 errors, 0 warnings, 0 notes (expiry-index 1, expiry-energy 1)
```

A small offline checker for a made-up futures contract list and a made-up continuous-contract mapping. It recomputes the last trading date of two rule shapes (quarterly equity-index futures and a crude-oil style "second month before" contract), checks that a continuous-symbol mapping has no gaps or overlaps, and reports each roll date where a price jump would appear in an unadjusted series. It only reads the files you give it. It gives no trading advice and makes no price calls.

## What a clean result does not mean

- This checks written rules and file shape. It is not a source of real expiry dates, and the exchange's published calendar is the authority.
- `third-friday-index` follows the CME contract specification for E-mini S&P 500 futures (rulebook chapter 358, "Trading terminates at 9:30 a.m. ET on the 3rd Friday of the contract month"). Moving to the first preceding business day when that Friday is a listed holiday is this tool's assumption: it comes from a search excerpt of rules 35802.G and 35803.A that was not confirmed in the rulebook PDF.
- `second-month-last-bday` follows the ICE Brent Crude futures specification as read on Dec 1, 2026: trading ceases on the last Business Day of the second month before the contract month, and if that day is the Business Day before Christmas Day or before New Year's Day, on the next preceding Business Day. The February 2027 vector (2026-12-30, with a holiday list that has only Dec 25 and Jan 1) is derived from the written rule, not stated by ICE. ICE's definition of Business Day is not checked.
- Databento's symbology page says continuous symbols are unadjusted and map to a real contract on each date; `mapping.json` has the shape of its `symbology.resolve` output. Whether `d0` and `d1` are UTC dates was not checked.
- The holiday lists are inputs. The samples use a tiny hand-written list, not a real NYSE or ICE calendar.
- The tool does not adjust any price. A `roll-boundary` note labelled `unadjusted-roll-gap` only reports the points and percent gap from the prior close to the new open.
- All samples are invented: roots `XES` and `XBR`, instrument ids and prices. No exchange or vendor data was downloaded.

## Run

From this folder: `python3 -B -m roll_calendar_check --contracts FILE --holidays FILE [--mapping FILE] [--bars FILE]` (`--bars` needs `--mapping`). `bash check` runs the unit tests and the committed samples, offline.

## Input

- `contracts.csv`: header `root,rule,contract_month,expiry_date,instrument_id`; `rule` is `third-friday-index` or `second-month-last-bday`; `contract_month` is `YYYY-MM`; `expiry_date` is `YYYY-MM-DD`; `instrument_id` is unique.
- `holidays.csv`: header `calendar,date`; `calendar` is `index` or `energy`. A business day is a weekday not listed for that calendar.
- `mapping.json`: an object with `result` (symbol to a list of entries with text `d0`, `d1` and `s`, where `s` is an `instrument_id` from the contract list), and optional `partial`, `not_found` and `status`.
- `bars.csv`: header `date,symbol,instrument_id,open,high,low,close`, one bar per symbol and date.

## Output and exit codes

One line per finding, `CHECK-ID FILE:ROW: SEVERITY: message` (ROW is the CSV line, or `SYMBOL[INDEX]` for a mapping entry), then `findings: E errors, W warnings, N notes (CHECK-ID count, ...)`. Exit 1 if any finding is an error, 0 otherwise (warnings and notes do not fail). Exit 2, with one line on standard error and nothing on standard output, for an unreadable, too large (over 1,000,000 bytes) or malformed file and a bad command line.

## Checks

| Check id | Severity | Meaning |
|---|---|---|
| `expiry-index` | error | `expiry_date` of a `third-friday-index` contract differs from the third Friday of `contract_month` (the first preceding business day if that Friday is in the `index` holiday list). Vectors: Dec 2026 is 2026-12-18, Mar 2027 is 2027-03-19, Jun 2027 is 2027-06-18, Sep 2027 is 2027-09-17. |
| `expiry-energy` | error | `expiry_date` of a `second-month-last-bday` contract differs from the last business day (`energy` list) of the second month before `contract_month`, moved to the next preceding business day when it is the business day before Christmas Day or before New Year's Day. |
| `mapping-intervals` | error, warning | A symbol entry with `d0` not before `d1`, or an entry whose `d0` is not the previous entry's `d1` (a gap or an overlap) is an error; a non-empty `partial` or `not_found` and a `status` other than 0 are warnings. |
| `roll-boundary` | error, warning, note | For a symbol ending `.c.0`, with `--mapping` and `--bars`: each boundary `d0` must be after the previous contract's `expiry_date` and no later than the next business day after it (error); a previous instrument id that is not in the contract list is a warning; a change of `instrument_id` between consecutive bars with no `d0` between them, and a `d0` with no change, are errors; each valid boundary gets one note, `unadjusted-roll-gap`. |

## Contributing

Bug reports and rule corrections are welcome. Open an issue at https://github.com/bde-labs/roll-calendar-check/issues, or start a
thread at https://github.com/bde-labs/roll-calendar-check/discussions. Run `bash check` before you send a change; it must exit 0.
