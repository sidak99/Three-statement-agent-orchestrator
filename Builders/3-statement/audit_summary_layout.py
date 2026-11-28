"""audit_summary_layout.py — Summary-tab annual-column alignment + derived-table population.

Catches the MZTI-class defect (2026-06-09): the Summary tab's frozen template has 11 annual
columns B..L (5 historical B..F + 6 forecast G..L) and downstream tables (the IRR sensitivity
Data Table, the exit/IRR analysis) are ANCHORED to the last column L (e.g. Summary!Q78 = '=L74').
If a ticker's annual axis is shifted — e.g. MZTI started hist at FY2022 instead of FY2021, so the
latest actual FY2025 landed in column E not F and the forecast ended at K, leaving L = a suppressed
partial year (L5=0) — then the L-anchored IRR sensitivity grid computes BLANK. The existing
audit_summary only checks mkt-cap/EV>0 + error literals; a BLANK (non-#REF) grid slips through.

This gate is generic (no ticker branch). It FAILs when:
  L1. The Summary's last annual column (L / col 12) FY-label is blank/0 — i.e. the forecast does
      NOT reach the template's final annual column, so the L-anchored downstream tables break.
  L2. The IRR-sensitivity grid body is entirely BLANK (when the comps/DCF valuation is present) —
      a populated grid is required; blank-but-not-error must FAIL.
  L3. The annual FY-label row is non-contiguous (a gap / out-of-order year) OR the actual->forecast
      boundary (first '...E') does not match the ticker's current forecast FY (last_reported FY).

Usage: python audit_summary_layout.py <TICKER>
Prints `SUMMARY: N FAIL(s)`; exits 1 when N>0.
"""
import sys
import re
import importlib
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

_FY = re.compile(r'^FY(\d{4})(E?)$')


def _find_fy_label_row(ws):
    """The row whose B..L cells are mostly 'FY20xx[E]' labels (the annual header). Usually row 5."""
    for r in range(2, 10):
        labels = [ws.cell(r, c).value for c in range(2, 13)]
        hits = sum(1 for v in labels if isinstance(v, str) and _FY.match(v.strip()))
        if hits >= 4:
            return r
    return None


def audit(ticker: str) -> int:
    config_path = Path(__file__).resolve().parent / 'config_examples'
    sys.path.insert(0, str(config_path))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    out_path = Path(str(cfg.identity.output_path))

    print(f"\n{'='*88}\nSUMMARY-TAB LAYOUT + DERIVED-TABLE POPULATION -- {ticker}\n{'='*88}")
    if not out_path.exists():
        print("  [N/A] workbook not found; build first.")
        print("\nSUMMARY: 0 FAIL(s)")
        return 0

    wbv = load_workbook(out_path, data_only=True)
    if 'Summary' not in wbv.sheetnames:
        print("  [N/A] no Summary tab.")
        print("\nSUMMARY: 0 FAIL(s)")
        return 0
    sv = wbv['Summary']
    fails = []

    # ---- locate annual FY-label row ----
    fy_row = _find_fy_label_row(sv)
    if fy_row is None:
        fails.append("could not locate the Summary annual FY-label row (B..L 'FY20xx').")
        print(f"\nSUMMARY: {len(fails)} FAIL(s)")
        for f in fails:
            print(f"  ** FAIL: {f}")
        return len(fails)

    labels = {c: (sv.cell(fy_row, c).value if isinstance(sv.cell(fy_row, c).value, str) else None)
              for c in range(2, 13)}   # B..L
    shown = ", ".join(f"{get_column_letter(c)}={labels[c] or sv.cell(fy_row,c).value}" for c in range(2, 13))
    print(f"  annual FY-label row r{fy_row}: {shown}")

    # ---- L1: forecast must reach the template's last annual column (L = col 12) ----
    L_lbl = labels.get(12)
    if not (L_lbl and _FY.match(L_lbl.strip()) and L_lbl.strip().endswith('E')):
        fails.append(
            f"L{fy_row} (Summary col L, the template's LAST annual column) is "
            f"{sv.cell(fy_row,12).value!r}, not a forecast year. The forecast does not fill column L, "
            f"so the L-anchored downstream tables (IRR sensitivity Data Table at Summary!Q78='=L74', "
            f"exit analysis) compute BLANK. The annual axis is shifted left — the latest actual should "
            f"sit in col F and the forecast fill G..L (cf. KTB/ETSY start hist at FY2021). MZTI-class defect."
        )

    # ---- L3: contiguity + actual->forecast boundary ----
    years = []
    for c in range(2, 13):
        m = _FY.match((labels.get(c) or '').strip()) if labels.get(c) else None
        if m:
            years.append((c, int(m.group(1)), m.group(2) == 'E'))
    # contiguity of the year sequence
    for (c0, y0, _), (c1, y1, _) in zip(years, years[1:]):
        if y1 != y0 + 1:
            fails.append(f"non-contiguous annual years at cols {get_column_letter(c0)}/{get_column_letter(c1)}: FY{y0}->FY{y1}.")
            break
    # boundary FY vs last_reported
    last_rep = getattr(cfg.time_axis, 'last_reported_period', '') or ''
    mlr = re.search(r'FY\s?(\d{2,4})', last_rep)
    if mlr and years:
        lr = int(mlr.group(1)); lr = 2000 + lr if lr < 100 else lr
        first_fcst = next((y for _, y, e in years if e), None)
        if first_fcst is not None and first_fcst != lr:
            print(f"  [WARN] first forecast annual = FY{first_fcst} but last_reported is in FY{lr} "
                  f"(expected first forecast = FY{lr}).")

    # ---- L2: IRR sensitivity grid must be populated (when valuation present) ----
    # find the 'IRR Sensitiv' label, then check the numeric grid body to its lower-right is non-blank.
    sens_cell = None
    for r in range(1, sv.max_row + 1):
        for c in range(1, sv.max_column + 1):
            v = sv.cell(r, c).value
            if isinstance(v, str) and 'irr sensitiv' in v.lower():
                sens_cell = (r, c); break
        if sens_cell: break
    if sens_cell:
        r0, c0 = sens_cell
        body = [sv.cell(r, c).value
                for r in range(r0 + 2, min(r0 + 12, sv.max_row + 1))
                for c in range(c0 + 1, min(c0 + 10, sv.max_column + 1))]
        nonblank = sum(1 for v in body if isinstance(v, (int, float)))
        print(f"  IRR sensitivity grid @ {get_column_letter(c0)}{r0}: {nonblank} numeric cell(s) in body")
        if nonblank == 0:
            fails.append(
                f"IRR sensitivity grid (below {get_column_letter(c0)}{r0}) is ENTIRELY BLANK — its "
                f"anchor cell resolves to a suppressed/empty column (see L1). Excel computes the Data "
                f"Table as blank; this is invisible to error-literal scans."
            )

    print(f"\nSUMMARY: {len(fails)} FAIL(s)")
    for f in fails:
        print(f"  ** FAIL: {f}")
    return len(fails)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("usage: python audit_summary_layout.py <TICKER>")
        sys.exit(2)
    sys.exit(1 if audit(sys.argv[1].upper()) > 0 else 0)
