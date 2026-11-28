"""
In-place reformatter — bring an EXISTING earnings tracker onto the shared
formatting standard (`tracker_format.py`) WITHOUT rebuilding it.

Use this to migrate a tracker that already holds data / hand-edits — especially a
post-print file with bespoke analyst formulas (SNOW's inverted margin model, the
`net-new = count - prior` and `cRPO = 50%*RPO` estimates, etc.) that a
build-from-scratch regenerate would either mis-transcribe or flatten.

What it changes:
  * Every value cell (bogey / guide / consensus / actual) -> the row's canonical
    accounting/percent format from `number_format_for(units)`.
  * Every diff cell -> the row's diff format (pp for margins, % change otherwise).
  * A margin cell stored as a x100 number (e.g. 16.35) -> the fraction (0.1635),
    so `0.0%` renders it correctly.

What it PRESERVES exactly: every value, every formula, and every fill (bogey
yellow, an intentionally-tinted Actual column, etc.). It does not move or relabel
columns and does not touch the metric / units / section / notes cells.

Usage:
    python Earnings-grid/reformat_tracker.py <tracker.xlsx> [--per-share-symbol $] [--dry-run]
"""
from __future__ import annotations
import sys
from pathlib import Path

try:
    import openpyxl
except ImportError:
    sys.exit("openpyxl not installed; pip install openpyxl")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tracker_format import number_format_for
from tracker_check import (
    VALUE_SUB_HEADERS, _norm_sub, _is_diff_sub, _is_numeric,
    check_format_consistency,
)


def reformat_tracker(
    xlsx_path: str | Path,
    *,
    per_share_symbol: str = "$",
    sub_header_row: int = 4,
    data_start_row: int = 5,
    metric_col: int = 1,
    units_col: int = 2,
    dry_run: bool = False,
) -> list[str]:
    """Reformat in place. Returns a list of human-readable change descriptions."""
    p = Path(xlsx_path)
    wb = openpyxl.load_workbook(p, data_only=False)
    ws = wb.active

    sub_by_col = {c: ws.cell(row=sub_header_row, column=c).value
                  for c in range(1, ws.max_column + 1)}

    changes: list[str] = []
    from openpyxl.utils import get_column_letter

    for r in range(data_start_row, ws.max_row + 1):
        metric = ws.cell(row=r, column=metric_col).value
        if metric in (None, ""):
            break  # blank row before the notes block
        if isinstance(metric, str) and metric.strip().lower() in ("notes", "note"):
            break
        units = ws.cell(row=r, column=units_col).value
        if units in (None, ""):
            continue  # section-header row — leave alone
        is_pct = (str(units).strip() in {"%", "pct", "margin"})
        val_nf = number_format_for(units, is_diff=False, per_share_symbol=per_share_symbol)
        diff_nf = number_format_for(units, is_diff=True, per_share_symbol=per_share_symbol)

        for c in range(1, ws.max_column + 1):
            sub = sub_by_col.get(c)
            nsub = _norm_sub(sub)
            cell = ws.cell(row=r, column=c)
            cl = get_column_letter(c)
            if nsub in VALUE_SUB_HEADERS:
                # Fix a margin stored as a x100 number -> fraction.
                if is_pct and _is_numeric(cell.value) and abs(cell.value) > 1.5:
                    old = cell.value
                    cell.value = old / 100.0
                    changes.append(f"{metric!r} {cl}: margin {old} -> fraction {cell.value:g}")
                if cell.number_format != val_nf:
                    changes.append(f"{metric!r} {cl}({nsub}): {cell.number_format!r} -> value fmt")
                    cell.number_format = val_nf
            elif _is_diff_sub(sub):
                if cell.number_format != diff_nf:
                    changes.append(f"{metric!r} {cl}({nsub}): {cell.number_format!r} -> diff fmt")
                    cell.number_format = diff_nf

    if not dry_run:
        wb.save(p)
    return changes


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    pss = "$"
    if "--per-share-symbol" in sys.argv:
        i = sys.argv.index("--per-share-symbol")
        pss = sys.argv[i + 1] if i + 1 < len(sys.argv) else "$"
    dry = "--dry-run" in sys.argv
    path = args[0]
    changes = reformat_tracker(path, per_share_symbol=pss, dry_run=dry)
    print(f"{'(dry-run) ' if dry else ''}Reformatted {path}: {len(changes)} cell-format change(s).")
    # Verify against the gate.
    problems = check_format_consistency(path, print_report=True)
    sys.exit(1 if problems else 0)
