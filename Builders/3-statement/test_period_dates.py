"""test_period_dates.py — unit tests for the shared period-label parser.

This is the regression test for the 2026-06-02 pre-IPO date-parse bug: 'Q1-2026' MUST parse to 2026
(not 2020), so it is NOT classified pre-IPO for a 2021 IPO cutoff. Run: `python test_period_dates.py`
(exits non-zero on any failure). Wire into the pre-commit / validate flow so a future parser change
that re-breaks this is caught immediately.
"""
import datetime
import sys
from period_dates import parse_year, period_end_date, is_before

CUT = datetime.date(2021, 10, 14)   # GTLB IPO
_fails = []


def check(name, got, want):
    if got != want:
        _fails.append(f"{name}: got {got!r}, want {want!r}")


# --- parse_year: the exact bug class (4-digit year must win) ---
check("parse 'Q1-2026'", parse_year('Q1-2026'), 2026)        # the bug: used to return 2020
check("parse 'Q1-2027E'", parse_year('Q1-2027E'), 2027)
check("parse 'FY2024'", parse_year('FY2024'), 2024)          # the bug: used to return 2020
check("parse 'FY2032E'", parse_year('FY2032E'), 2032)
check("parse 'Q1 FY27'", parse_year('Q1 FY27'), 2027)
check("parse 'H2-2024'", parse_year('H2-2024'), 2024)
check("parse 'FY24' (2-digit)", parse_year('FY24'), 2024)    # fallback path
check("parse 'Q1-26' (2-digit)", parse_year('Q1-26'), 2026)  # fallback path

# --- is_before (pre-IPO classification) — the integrity-suppression decision ---
# Jan-FYE (GTLB). The bug auto-graded ALL of these as pre-IPO; correct answer is False for post-IPO.
check("Q1-2026 pre-2021-IPO?", is_before('Q1-2026', CUT, fye_month=1), False)
check("FY2024 pre-2021-IPO?", is_before('FY2024', CUT, fye_month=1), False)
check("FY2026 pre-2021-IPO?", is_before('FY2026', CUT, fye_month=1), False)
check("Q1-2021 pre-2021-IPO?", is_before('Q1-2021', CUT, fye_month=1), True)   # genuinely pre-IPO
check("FY2020 pre-2021-IPO?", is_before('FY2020', CUT, fye_month=1), True)     # genuinely pre-IPO

# --- period_end_date: Jan-FYE quarter ends (Q1 FY ends Apr) ---
check("Q1-2026 end (Jan-FYE)", period_end_date('Q1-2026', 1), datetime.date(2025, 4, 30))
check("FY2026 end (Jan-FYE)", period_end_date('FY2026', 1), datetime.date(2026, 1, 31))
# Dec-FYE (most tickers): Q1 ends Mar, FY ends Dec
check("Q1-2024 end (Dec-FYE)", period_end_date('Q1-2024', 12), datetime.date(2024, 3, 31))
check("FY2024 end (Dec-FYE)", period_end_date('FY2024', 12), datetime.date(2024, 12, 31))

if _fails:
    print("FAIL test_period_dates:")
    for f in _fails:
        print("  -", f)
    sys.exit(1)
print("PASS test_period_dates: all 19 cases (incl. the Q1-2026->2026 regression that broke the pre-IPO filter)")
