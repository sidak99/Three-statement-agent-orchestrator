"""
Build-time / verify-time sanity check for earnings trackers.

Catches the most common silent bug: VA / actual values get parked in code
comments instead of being wired into a data dict, so the workbook column is
declared in `COLS` but every cell renders as "n/a".

Usage at the end of any build_tracker.py:

    from pathlib import Path
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Earnings-grid"))
    from tracker_check import check_no_empty_data_columns
    problems = check_no_empty_data_columns(OUT, print_report=True)
    assert not problems, f"Tracker integrity check FAILED: {problems}"

Or run standalone:
    python Earnings-grid/tracker_check.py path/to/<TICKER>_<Q>_earnings_tracker.xlsx

A "data column" is one whose sub-header (row 4) contains an exact-match keyword:
    Consensus, Pre-report Consensus, Actual, Updated Guide Mid, Init Guide Mid
The check counts how many of the metric rows under that column contain a
numeric value (not None, not "n/a", not a string, not a formula).

A column with ZERO numeric cells is flagged as a problem — almost always
indicates a missing data dict (e.g., Q2_VA_CONSENSUS not defined / not wired
up to put_value_or_formula).
"""
from __future__ import annotations
from pathlib import Path
import sys

try:
    import openpyxl
except ImportError:
    sys.exit("openpyxl not installed; pip install openpyxl")


# Sub-header labels that should have numeric data flowing in from a Python dict
DATA_SUB_HEADERS = {
    "Consensus",
    "Pre-report Consensus",
    "Actual",
    "Updated Guide Mid",
    "Init Guide Mid",
    "Init Guide Low",
    "Init Guide High",
    "Guide Low",
    "Guide Mid",
    "Guide High",
    "Updated Guide Low",
    "Updated Guide High",
}

# Sub-headers that are formulas / diffs — exempt from the numeric check
FORMULA_SUB_HEADERS = {
    "Act − Cons", "Act - Cons",
    "Act − Guide Mid", "Act - Guide Mid",
    "Guide Mid − Cons", "Guide Mid - Cons",
    "UG Mid − IG Mid", "UG Mid - IG Mid",
    "UG Mid − Cons", "UG Mid - Cons",
}

# Value-bearing sub-headers (bogey / guide / consensus / actual). Every one of
# these in a given metric row must share that row's number format — this is what
# check_format_consistency enforces. Note: a trailing " (TBD)" suffix is stripped
# before matching, so "Guide Low (TBD)" normalizes to "Guide Low".
VALUE_SUB_HEADERS = {
    "Bogey",
    "Init Guide Low", "Init Guide Mid", "Init Guide High",
    "Updated Guide Low", "Updated Guide Mid", "Updated Guide High",
    "Guide Low", "Guide Mid", "Guide High",
    "Consensus", "Pre-report Consensus", "Actual",
}


def _norm_sub(sub) -> str:
    """Normalize a sub-header for matching: strip a trailing ' (TBD)' marker."""
    s = (sub or "").strip()
    if s.endswith("(TBD)"):
        s = s[: -len("(TBD)")].strip()
    return s


def _is_diff_sub(sub) -> bool:
    """A diff column header has a spaced dash between two labels, e.g.
    'Act − Cons' / 'Guide Mid − Cons'. The spaces matter so 'Pre-report
    Consensus' (hyphen with no surrounding spaces) is NOT misread as a diff."""
    s = _norm_sub(sub)
    return (" − " in s) or (" - " in s) or s in FORMULA_SUB_HEADERS


# Percentage / margin Units tokens (margin cells are fractions formatted 0.0%).
_PCT_UNITS = {"%", "pct", "margin"}


def _is_numeric(v) -> bool:
    if v is None:
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return True
    return False


def _is_populated(v) -> bool:
    """A cell counts as populated if it holds a number OR a formula. Margin rows
    are entirely same-column formulas (=num/den), so a numeric-literal-only test
    would wrongly flag them as empty."""
    if _is_numeric(v):
        return True
    return isinstance(v, str) and v.startswith("=")


def check_no_empty_data_columns(
    xlsx_path: str | Path,
    *,
    period_header_row: int = 3,
    sub_header_row: int = 4,
    data_start_row: int = 5,
    metric_col: int = 1,
    print_report: bool = True,
    allow_empty: set[tuple[str, str]] | None = None,
) -> list[tuple[str, str]]:
    """Scan a tracker xlsx and return a list of (period, sub_header) tuples
    that are declared in COLS but contain zero numeric cells in the metric
    rows. An empty list means the tracker is healthy.

    `allow_empty` whitelists known-empty (period, sub) pairs — e.g., a column
    that's intentionally placeholder because guidance hasn't been issued.
    """
    allow_empty = allow_empty or set()
    p = Path(xlsx_path)
    wb = openpyxl.load_workbook(p, data_only=False)
    ws = wb.active

    # Resolve period header (row 3) using merge anchors
    period_by_col: dict[int, str] = {}
    last_period = ""
    for c in range(1, ws.max_column + 1):
        v = ws.cell(row=period_header_row, column=c).value
        if v not in (None, ""):
            last_period = v
        period_by_col[c] = last_period

    sub_by_col: dict[int, str] = {
        c: ws.cell(row=sub_header_row, column=c).value
        for c in range(1, ws.max_column + 1)
    }

    # Find metric rows: scan downward from data_start_row until we hit a
    # row whose metric col is None / a section header / a "Notes" anchor.
    metric_rows: list[int] = []
    for r in range(data_start_row, ws.max_row + 1):
        v = ws.cell(row=r, column=metric_col).value
        if v is None or v == "":
            # Could be a blank between data and notes. Stop on first blank.
            break
        if isinstance(v, str) and v.strip().lower() in ("notes", "note"):
            break
        # Skip section headers (these have specific fill / are merged across cols)
        # Heuristic: section labels are short uppercase phrases without numeric children.
        # We just include the row and let the numeric check naturally skip if all blank.
        metric_rows.append(r)

    # Scan each "data" column
    problems: list[tuple[str, str]] = []
    coverage: list[tuple[str, str, int, int]] = []  # (period, sub, numeric, total)
    for c in range(1, ws.max_column + 1):
        sub = sub_by_col.get(c) or ""
        if sub not in DATA_SUB_HEADERS:
            continue
        period = period_by_col.get(c, "")
        n_numeric = 0
        n_total = 0
        for r in metric_rows:
            v = ws.cell(row=r, column=c).value
            # Section-header rows leave the data cells empty; ignore those
            if v in (None, ""):
                continue
            n_total += 1
            if _is_numeric(v):
                n_numeric += 1
        coverage.append((period, sub, n_numeric, n_total))
        if n_numeric == 0 and n_total > 0 and (period, sub) not in allow_empty:
            problems.append((period, sub))

    if print_report:
        print(f"\nTracker integrity check: {p.name}")
        print("-" * 78)
        print(f"{'Period':<12} {'Sub-header':<28} {'Numeric / Total':>18}  Status")
        print("-" * 78)
        for period, sub, n, t in coverage:
            status = "OK"
            if n == 0 and t > 0:
                status = ("WHITELISTED" if (period, sub) in allow_empty
                         else "EMPTY (FAIL)")
            elif n < t:
                status = f"partial ({n}/{t})"
            print(f"{period:<12} {sub:<28} {n:>8} / {t:<7}  {status}")
        print("-" * 78)
        if problems:
            print(f"FAIL: {len(problems)} data column(s) with zero numeric cells.")
            print("  This almost always means a data dict (e.g. Q2_VA_CONSENSUS)")
            print("  was not defined or not wired into put_value_or_formula().")
            for p_, s_ in problems:
                print(f"    - {p_} / {s_}")
        else:
            print("OK: every data column has at least one numeric cell.")

    return problems


def check_metric_rows_have_at_least_one_value(
    xlsx_path: str | Path,
    *,
    period_header_row: int = 3,
    sub_header_row: int = 4,
    data_start_row: int = 5,
    metric_col: int = 1,
    print_report: bool = True,
    allow_empty: set[str] | None = None,
) -> list[str]:
    """Find metric rows where NO `DATA_SUB_HEADERS` column contains a numeric value.

    Complements check_no_empty_data_columns: that catches an entire column being
    blank, this catches a single metric being blank across every data column.
    Common cause: a missing-on-KV metric (e.g., Non-GAAP product gross margin)
    was left as `None` in the data dicts because the analyst forgot to check
    Reconciliation / EBITDA / KPI tabs.

    `allow_empty` whitelists metric names that are genuinely not tracked by VA
    for this ticker (e.g., NRR for a B2C name).
    """
    allow_empty = allow_empty or set()
    p = Path(xlsx_path)
    wb = openpyxl.load_workbook(p, data_only=False)
    ws = wb.active

    # Resolve period header (row 3) using merge anchors
    period_by_col: dict[int, str] = {}
    last_period = ""
    for c in range(1, ws.max_column + 1):
        v = ws.cell(row=period_header_row, column=c).value
        if v not in (None, ""):
            last_period = v
        period_by_col[c] = last_period
    sub_by_col: dict[int, str] = {
        c: ws.cell(row=sub_header_row, column=c).value
        for c in range(1, ws.max_column + 1)
    }
    # Data columns only
    data_cols = [c for c in range(1, ws.max_column + 1) if sub_by_col.get(c) in DATA_SUB_HEADERS]

    # Walk metric rows
    empty_rows: list[str] = []
    coverage: list[tuple[str, int, int]] = []
    for r in range(data_start_row, ws.max_row + 1):
        metric = ws.cell(row=r, column=metric_col).value
        if metric in (None, ""):
            break
        if isinstance(metric, str) and metric.strip().lower() in ("notes", "note"):
            break
        # Skip section-header rows. These are merged across all columns, so the
        # ONLY cell with a value in the row is column 1; cells 2..N read as
        # empty/None. Distinguish from a metric row by checking whether the
        # 'units' column (col 2) has a value (data rows always do, section
        # rows don't).
        units_val = ws.cell(row=r, column=2).value
        if units_val in (None, ""):
            continue  # section header — skip
        n_numeric = sum(1 for c in data_cols if _is_populated(ws.cell(row=r, column=c).value))
        n_total   = sum(1 for c in data_cols
                        if ws.cell(row=r, column=c).value not in (None, ""))
        coverage.append((str(metric), n_numeric, n_total))
        if n_numeric == 0 and str(metric) not in allow_empty:
            empty_rows.append(str(metric))

    if print_report:
        print(f"\nMetric-row coverage: {p.name}")
        print("-" * 78)
        print(f"{'Metric':<50} {'Numeric / Total':>18}")
        print("-" * 78)
        for m, n, t in coverage:
            status = " (FAIL)" if n == 0 and m not in allow_empty else ""
            wl = " (whitelisted)" if m in allow_empty else ""
            print(f"{m[:50]:<50} {n:>8} / {t:<7}{status}{wl}")
        if empty_rows:
            print(f"\nFAIL: {len(empty_rows)} metric row(s) with zero numeric cells.")
            print("  These are tracked in METRICS / COLS but never populated.")
            print("  Check VA's non-KV schedules (Reconciliation / EBITDA / KPI / Segment)")
            print("  and derive the value if necessary.")
            for m in empty_rows:
                print(f"    - {m}")
        else:
            print("\nOK: every metric row has at least one numeric cell across data columns.")
    return empty_rows


def check_format_consistency(
    xlsx_path: str | Path,
    *,
    period_header_row: int = 3,
    sub_header_row: int = 4,
    data_start_row: int = 5,
    metric_col: int = 1,
    units_col: int = 2,
    print_report: bool = True,
) -> list[str]:
    """Catch the formatting drift that hit the MDB Q1 FY27 tracker.

    For each metric row, the value columns (bogey / guide / consensus / actual,
    per VALUE_SUB_HEADERS) must all share that row's expected number format, and
    margin (% units) rows must store fractions and scale their pp-diffs by 100.

    Flags four issue classes:
      [fmt]    a value cell's number_format differs from the row's expected
               format (catches General/0.00 TBD cells, the EPS $-vs-General
               mismatch, and any per-column drift).
      [pct]    a margin (% units) value cell holds a literal number > 1.5 — i.e.
               a x100 number (16.35) instead of a fraction (0.1635), or a cell
               formatted with the legacy 0.0"%" display hack.
      [ppdiff] a margin-row diff formula is missing the mandatory *100 scaling.
      [chgdiff] a non-margin diff formula uses *100 (should be (a-b)/b % change).

    Returns a list of human-readable problem strings; empty == healthy.
    """
    from openpyxl.utils import get_column_letter

    p = Path(xlsx_path)
    wb = openpyxl.load_workbook(p, data_only=False)
    ws = wb.active

    # Lazily import the canonical formats so this module stays importable even
    # if tracker_format is missing; fall back to literals if so.
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from tracker_format import number_format_for
    except Exception:
        number_format_for = None  # type: ignore

    sub_by_col = {c: ws.cell(row=sub_header_row, column=c).value
                  for c in range(1, ws.max_column + 1)}

    problems: list[str] = []
    for r in range(data_start_row, ws.max_row + 1):
        metric = ws.cell(row=r, column=metric_col).value
        if metric in (None, ""):
            break
        if isinstance(metric, str) and metric.strip().lower() in ("notes", "note"):
            break
        units = ws.cell(row=r, column=units_col).value
        if units in (None, ""):
            continue  # section-header row
        is_pct = (str(units).strip() in _PCT_UNITS)

        # Expected value format for this row.
        if number_format_for is not None:
            expected = number_format_for(units, is_diff=False)
        else:
            expected = "0.0%" if is_pct else None

        # ---- value-column checks -----------------------------------------
        value_fmts: dict[str, list[str]] = {}
        fill_groups: dict[str, list[str]] = {}   # fill color -> cells (for [fill])
        for c in range(1, ws.max_column + 1):
            sub = sub_by_col.get(c)
            nsub = _norm_sub(sub)
            if nsub not in VALUE_SUB_HEADERS:
                continue
            cell = ws.cell(row=r, column=c)
            fmt = cell.number_format
            cl = get_column_letter(c)
            value_fmts.setdefault(fmt, []).append(f"{cl}({nsub})")

            # [fill]: the guidance + consensus baseline cells in a row should all
            # share one fill. Bogey (analyst input, yellow), Actual (often
            # intentionally tinted to highlight the print, e.g. SNOW's ACT_FILL),
            # and TBD placeholders are legitimately tinted differently, so they're
            # excluded. This catches a margin formula cell wrongly using the green
            # diff fill in a guide/consensus column (the MDB margin-guide bug).
            is_tbd_text = isinstance(cell.value, str) and cell.value.strip().upper() == "TBD"
            if nsub not in ("Bogey", "Actual") and not is_tbd_text:
                color = None
                try:
                    if cell.fill is not None and cell.fill.patternType:
                        color = cell.fill.start_color.rgb
                        if not isinstance(color, str):
                            color = str(color)
                except Exception:
                    color = None
                fill_groups.setdefault(color, []).append(f"{cl}({nsub})")

            # [pct]: margin value cell holding a x100 literal number
            if is_pct and _is_numeric(cell.value) and abs(cell.value) > 1.5:
                problems.append(
                    f"[pct] {metric!r} {cl}: margin stored as {cell.value} "
                    f"(x100) — must be a FRACTION (<=1.5), e.g. {cell.value/100:g}")
            # legacy 0.0"%" display hack
            if is_pct and '"%"' in (fmt or ""):
                problems.append(
                    f"[pct] {metric!r} {cl}: uses 0.0\"%\" display-hack format — "
                    f"store a fraction with 0.0% instead")

            # [fmt]: value cell format deviates from the row's expected format
            if expected is not None and fmt != expected:
                problems.append(
                    f"[fmt] {metric!r} {cl}({nsub}): number_format "
                    f"{fmt!r} != expected {expected!r}")

        # [fill]: data-bearing value cells in the row use >1 fill color
        if len(fill_groups) > 1:
            desc = "; ".join(f"{color}={cells}" for color, cells in fill_groups.items())
            problems.append(
                f"[fill] {metric!r}: data value cells have inconsistent fills "
                f"(bogey/TBD excluded) — {desc}")

        # ---- diff-column checks ------------------------------------------
        for c in range(1, ws.max_column + 1):
            sub = sub_by_col.get(c)
            if not _is_diff_sub(sub):
                continue
            cell = ws.cell(row=r, column=c)
            f = cell.value
            if not (isinstance(f, str) and f.startswith("=")):
                continue
            cl = get_column_letter(c)
            if is_pct and "*100" not in f:
                problems.append(
                    f"[ppdiff] {metric!r} {cl}({_norm_sub(sub)}): margin diff "
                    f"missing *100 scaling — pp diff = (a-b)*100")
            if (not is_pct) and "*100" in f:
                problems.append(
                    f"[chgdiff] {metric!r} {cl}({_norm_sub(sub)}): non-margin diff "
                    f"uses *100 — should be (a-b)/b percent change")

    if print_report:
        print(f"\nFormat-consistency check: {p.name}")
        print("-" * 78)
        if problems:
            print(f"FAIL: {len(problems)} formatting issue(s).")
            for msg in problems:
                print(f"  - {msg}")
        else:
            print("OK: every value column shares its row format; margins are "
                  "fractions; diffs scale correctly.")
    return problems


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python tracker_check.py <tracker.xlsx>")
    problems = check_no_empty_data_columns(sys.argv[1], print_report=True)
    empty_rows = check_metric_rows_have_at_least_one_value(sys.argv[1], print_report=True)
    fmt_problems = check_format_consistency(sys.argv[1], print_report=True)
    sys.exit(1 if (problems or empty_rows or fmt_problems) else 0)
