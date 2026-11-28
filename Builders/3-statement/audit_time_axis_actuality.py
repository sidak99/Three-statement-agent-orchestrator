"""audit_time_axis_actuality.py — last_reported_period must be an ACTUALLY-reported quarter.

The defect (GTLB 2026-06-02): the config claimed last_reported='Q1 FY27' while GitLab prints
Q1-FY27 that night — an un-reported quarter treated as actual HISTORY, which injects estimate-
as-actual AND removes the upcoming quarter from the forecast surface (the quarter a pre-earnings
investor is actually betting on). A model is only fit-for-purpose if its latest actual quarter is
genuinely reported.

Check (generic, any ticker/fiscal calendar):
  - Compute the fiscal quarter-END of last_reported_period from identity.fiscal_year_end_month.
  - If TimeAxis.last_reported_print_date is set: FAIL if it is AFTER today (not yet reported).
  - If it is NOT set: FAIL if the quarter hasn't ended, or ended < REPORT_LAG_DAYS ago (may not
    have reported yet) — set an IR-verified last_reported_print_date <= today, or re-cut
    last_reported to the prior (reported) quarter.

Usage: python audit_time_axis_actuality.py <TICKER>
Prints `SUMMARY: N FAIL`; exits 1 if N>0.
"""
import sys
import re
import calendar
import datetime
import importlib
from pathlib import Path

REPORT_LAG_DAYS = 60   # beyond this a quarter is definitely reported; within it, verify.


def quarter_end_date(period: str, fy_end_month: int):
    """Fiscal quarter-end calendar date for 'Q<n> FY<yy>' given the FY-end month."""
    m = re.match(r'Q(\d)\s*FY(\d+)', str(period).strip())
    if not m:
        return None
    qn, yy = int(m.group(1)), int(m.group(2))
    fy_end_year = 2000 + yy
    qe_month = ((fy_end_month + 3 * qn - 1) % 12) + 1
    qe_year = fy_end_year if qe_month <= fy_end_month else fy_end_year - 1
    last_day = calendar.monthrange(qe_year, qe_month)[1]
    return datetime.date(qe_year, qe_month, last_day)


def audit(ticker: str) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    ta = cfg.time_axis
    lrp = ta.last_reported_period
    fy_end_month = getattr(cfg.identity, 'fiscal_year_end_month', 12)
    print_date = getattr(ta, 'last_reported_print_date', None)
    today = datetime.date.today()
    print(f"\n{'='*88}\nTIME-AXIS ACTUALITY -- {ticker}\n{'='*88}")
    print(f"  last_reported_period={lrp!r}  fy_end_month={fy_end_month}  print_date={print_date!r}  today={today}")

    fails = []
    if cfg.time_axis.reporting_frequency != 'quarterly':
        print("  [N/A] non-quarterly reporter — heuristic skipped (semi-annual handled by its own cadence).")
        print("\nSUMMARY: 0 FAIL")
        return 0

    qe = quarter_end_date(lrp, fy_end_month)
    if print_date:
        try:
            pd = datetime.date.fromisoformat(str(print_date))
        except Exception:
            fails.append(f"last_reported_print_date {print_date!r} is not an ISO date (YYYY-MM-DD).")
            pd = None
        if pd and pd > today:
            fails.append(f"last_reported_period {lrp!r} has print_date {pd} AFTER today {today} -> NOT yet reported. "
                         f"Treating it as hist injects estimate-as-actual + removes it from the forecast surface. "
                         f"Re-cut last_reported to the prior (reported) quarter; the upcoming quarter is a FORECAST.")
        elif pd:
            print(f"  OK: print_date {pd} <= today -> quarter genuinely reported.")
    else:
        if qe is None:
            fails.append(f"could not parse last_reported_period {lrp!r} to a quarter-end date.")
        elif qe > today:
            fails.append(f"last_reported_period {lrp!r} quarter-END {qe} is in the FUTURE -> the quarter has not ended; "
                         f"it cannot be 'reported history'. Re-cut to the prior quarter.")
        elif (today - qe).days < REPORT_LAG_DAYS:
            fails.append(f"last_reported_period {lrp!r} ended {qe} ({(today-qe).days}d ago, < {REPORT_LAG_DAYS}d) and there "
                         f"is NO verified TimeAxis.last_reported_print_date -> it may NOT have reported yet "
                         f"(estimate-as-actual risk). Set an IR-verified last_reported_print_date <= today, OR re-cut "
                         f"last_reported to the prior quarter (the upcoming quarter is then a FORECAST).")
        else:
            print(f"  OK: quarter ended {qe} ({(today-qe).days}d ago, >= {REPORT_LAG_DAYS}d) -> definitely reported.")

    # ---- BACKWARD check (2026-06-08, BIRK): is a quarterly ROLL OVERDUE? ----
    # The forward check above catches a NOT-yet-reported quarter treated as actual. This catches the
    # MIRROR error: a REPORTED quarter still treated as a FORECAST (last_reported lagging the latest
    # actual). BIRK had last_reported='Q1 FY26' while Q2 FY26 (ended Mar 2026) had reported May 2026 and
    # was modeled as the first forecast quarter. Generic + date-based: if the quarter AFTER last_reported
    # has ended well in the past, it has reported -> the roll is overdue.
    nm = re.match(r'Q(\d)\s*FY(\d+)', str(lrp).strip())
    if nm:
        qn, yy = int(nm.group(1)), int(nm.group(2))
        nq, nyy = (qn + 1, yy) if qn < 4 else (1, yy + 1)
        nxt = f"Q{nq} FY{nyy}"
        nqe = quarter_end_date(nxt, fy_end_month)
        if nqe is not None:
            age = (today - nqe).days
            if age >= REPORT_LAG_DAYS:
                fails.append(f"ROLL OVERDUE: the quarter AFTER last_reported ({nxt!r}) ended {nqe} ({age}d ago, "
                             f">= {REPORT_LAG_DAYS}d) -> it has reported, so last_reported {lrp!r} is STALE and that "
                             f"reported quarter is being modeled as a FORECAST. Slot in the actual + advance "
                             f"last_reported -> {nxt!r} (hist_periods_kept +1, forecast_periods -1).")
            elif age >= 0:
                print(f"  WARN: next quarter {nxt!r} ended {nqe} ({age}d ago, < {REPORT_LAG_DAYS}d) -> may have "
                      f"reported; verify a roll isn't due (slot the actual if it has printed).")
            else:
                print(f"  OK: next quarter {nxt!r} ends {nqe} (future) -> last_reported is the latest reportable quarter.")

    print(f"\nSUMMARY: {len(fails)} FAIL")
    for f in fails:
        print(f"  ** FAIL: {f}")
    return len(fails)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("usage: python audit_time_axis_actuality.py <TICKER>")
        sys.exit(2)
    sys.exit(1 if audit(sys.argv[1].upper()) > 0 else 0)
