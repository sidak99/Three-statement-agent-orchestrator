"""audit_fiscal_calendar.py — forecast date-axis fiscal-week sanity (2026-06-15).

Catches the UTZ-class defect: a 53-week fiscal year (whose Q4 spans 14 weeks) modeled with a
uniform 13-week (91-day) quarter cadence, so the period-end dates drift a week and the 53rd-week
revenue bump has no matching date-axis week.

Checks (FORECAST quarters only — hist dates come from Canalyst actuals and legitimately vary):
  - A fiscal year DECLARED 53-week (config.time_axis.fiscal_53week_years) must have its Q4 span
    ~98 days (14 weeks); FAIL otherwise.
  - A NON-declared forecast quarter spanning ~98 days (an undeclared 53rd week) is a FAIL — either
    the year is 53-week (declare it) or the date is wrong.
  - Normal forecast quarters should be ~91 days (13 weeks); a wildly off delta WARNs.

N/A for non-quarterly reporters. Usage: python audit_fiscal_calendar.py <TICKER>
Prints `FISCAL CALENDAR: N FAIL(s)`; exits 1 when N>0.
"""
from __future__ import annotations
import sys
import importlib
from pathlib import Path
import openpyxl
from openpyxl.utils import get_column_letter


def audit(ticker: str) -> int:
    ticker = ticker.upper()
    print(f"\n{'='*88}\nFISCAL-CALENDAR (forecast date axis) -- {ticker}\n{'='*88}")
    sys.path.insert(0, str(Path(__file__).parent / 'config_examples'))
    sys.path.insert(0, str(Path(__file__).parent))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    ta = cfg.time_axis
    freq = getattr(cfg.identity, 'reporting_frequency', None) or getattr(ta, 'reporting_frequency', 'quarterly')
    if str(freq) != 'quarterly':
        print(f"  [N/A] reporting_frequency={freq!r} (53-week check applies to quarterly only).")
        print("\nFISCAL CALENDAR: 0 FAIL(s)")
        return 0

    fy53 = set(getattr(ta, 'fiscal_53week_years', ()) or ())
    wb_path = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models\{ticker}_Model_May_26.xlsx')
    if not wb_path.exists():
        # fall back to any *_Model_*.xlsx
        cands = list(wb_path.parent.glob(f'{ticker}_Model_*.xlsx'))
        if not cands:
            print("  [N/A] workbook not found; build first.")
            print("\nFISCAL CALENDAR: 0 FAIL(s)")
            return 0
        wb_path = cands[0]
    ws = openpyxl.load_workbook(wb_path, data_only=True)['Model']

    # Collect (col, label, date) for active quarterly cols (11..54) that have a date + label.
    seq = []
    for c in range(11, 55):
        d = ws.cell(2, c).value; lab = ws.cell(3, c).value
        if d is not None and lab:
            seq.append((c, str(lab), d))

    fails, warns = [], []
    # Walk consecutive pairs; only judge a quarter whose END is a FORECAST quarter (label has 'E').
    for i in range(1, len(seq)):
        (_, _, d0) = seq[i - 1]
        (c, lab, d1) = seq[i]
        if 'E' not in lab:
            continue  # hist quarter end — actual dates vary, skip
        try:
            delta = (d1 - d0).days
        except Exception:
            continue
        # fiscal year from label like 'Q4-2026E'
        import re as _re
        m = _re.search(r'Q(\d)\D+(\d{4})', lab)
        q = int(m.group(1)) if m else None
        fy = int(m.group(2)) if m else None
        is_q4_53 = (fy in fy53 and q == 4)
        if is_q4_53:
            if not (95 <= delta <= 101):
                fails.append(f"{lab}: Q4 of DECLARED 53-week FY{fy} spans {delta}d (expect ~98 / 14 weeks).")
            else:
                print(f"  ok   {lab}: 53-week-year Q4 = {delta}d (14 weeks) OK")
        else:
            if 95 <= delta <= 101:
                fails.append(f"{lab}: spans {delta}d (~14 weeks) but FY{fy} is NOT declared 53-week "
                             f"-- declare it in TimeAxis.fiscal_53week_years or fix the date.")
            elif not (87 <= delta <= 94):
                warns.append(f"{lab}: spans {delta}d (expected ~91 / 13 weeks) -- verify.")

    for w in warns:
        print(f"  WARN {w}")
    for f in fails:
        print(f"  FAIL {f}")
    if not fails and not warns:
        print(f"  ok   all forecast quarters ~13 weeks; declared 53-week years {sorted(fy53) or '(none)'} consistent.")
    print(f"\nFISCAL CALENDAR: {len(fails)} FAIL(s)")
    return 1 if fails else 0


if __name__ == '__main__':
    t = sys.argv[1] if len(sys.argv) > 1 else 'UTZ'
    sys.exit(audit(t))
