"""Audit a 3-statement model workbook for Excel error values across all tabs.

Generic version of `Alt-Data\\Finance\\MNDY\\Models\\audit_errors.py`. Accepts the workbook
path as a CLI arg (or falls back to the path in --path / first positional).

Usage:
    python audit_errors.py "C:\\path\\to\\<TICKER>_Model.xlsx"
"""
import argparse
import sys
import time
import win32com.client as win32
import openpyxl
from openpyxl.utils import get_column_letter

ERROR_VALUES = {'#REF!', '#DIV/0!', '#VALUE!', '#NAME?', '#NUM!', '#N/A', '#NULL!'}


def audit(path: str) -> int:
    """Recalc the workbook via Excel COM, then scan every tab for error strings.
    Returns the total error-cell count (0 = clean).
    """
    # Recalc via Excel COM so data_only=True returns evaluated values. Best-effort: the workbook is
    # normally already recalced by _recalc_generic.py before the audit pipeline runs, so if the file
    # is locked/read-only (a concurrent COM instance), we skip the re-recalc and read the on-disk
    # (already-evaluated) file rather than CRASH the audit. (2026-06-02: a read-only Save() COM error
    # was being miscounted as a hard FAIL by validate_ticker's dead-gate guard.)
    try:
        excel = win32.DispatchEx('Excel.Application')
        excel.Visible = False
        excel.DisplayAlerts = False
        wb_x = excel.Workbooks.Open(path)
        wb_x.Application.CalculateFullRebuild()
        wb_x.Save()
        wb_x.Close(SaveChanges=True)
        excel.Quit()
        time.sleep(1)
    except Exception as e:
        print(f"  [warn] COM re-recalc skipped ({type(e).__name__}); reading already-recalced on-disk file.")
        try:
            wb_x.Close(SaveChanges=False)
            excel.Quit()
        except Exception:
            pass

    wb_v = openpyxl.load_workbook(path, data_only=True)
    wb_f = openpyxl.load_workbook(path, data_only=False)

    total_errors = 0
    for sheet_name in wb_v.sheetnames:
        ws_v = wb_v[sheet_name]
        ws_f = wb_f[sheet_name]
        sheet_errors = []
        max_r = ws_v.max_row or 0
        max_c = ws_v.max_column or 0
        for r in range(1, max_r + 1):
            for c in range(1, max_c + 1):
                v = ws_v.cell(r, c).value
                if isinstance(v, str) and v in ERROR_VALUES:
                    f = ws_f.cell(r, c).value
                    sheet_errors.append((r, c, v, f))
        if sheet_errors:
            print(f"\n=== {sheet_name} ({len(sheet_errors)} errors) ===")
            for r, c, v, f in sheet_errors[:30]:
                cl = get_column_letter(c)
                fshort = (f[:60] + '...') if isinstance(f, str) and len(f) > 60 else f
                print(f"  {cl}{r}: {v}   formula={fshort}")
            if len(sheet_errors) > 30:
                print(f"  ... and {len(sheet_errors) - 30} more")
            total_errors += len(sheet_errors)
        else:
            print(f"{sheet_name}: clean")

    print(f"\nTOTAL ERROR CELLS: {total_errors}")
    return total_errors


def _resolve_workbook(arg: str) -> str:
    """Accept a .xlsx PATH or a TICKER (resolved via config.identity.output_path).
    Fixes the dead-gate bug: validate_ticker invokes audits as `python X.py <TICKER>`,
    but this script expected a path -> it used to crash + (pre-guard) score 0 FAIL."""
    from pathlib import Path
    if arg.lower().endswith('.xlsx') and Path(arg).exists():
        return arg
    import importlib
    cfg_dir = Path(__file__).resolve().parent / 'config_examples'
    sys.path.insert(0, str(cfg_dir))
    cfg = importlib.import_module(f'{arg.lower()}_config').CONFIG
    return str(cfg.identity.output_path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('workbook', help='Workbook .xlsx path OR ticker (resolved via config)')
    args = p.parse_args()
    total = audit(_resolve_workbook(args.workbook))
    print(f"SUMMARY: {total} FAIL")   # parseable token for validate_ticker runner (avoids dead-gate-guard false-FAIL)
    sys.exit(0 if total == 0 else 1)


if __name__ == '__main__':
    main()
