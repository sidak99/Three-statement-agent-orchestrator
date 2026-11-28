"""Release a stale Excel lock by closing a named workbook WITHOUT saving.

Used when an orphaned Excel COM instance keeps a model file open and blocks
rebuild (shutil.copy PermissionError). Binds to the running workbook via the
COM Running Object Table (GetObject by full path) and closes it with
SaveChanges=False -- the on-disk file is preserved exactly as last saved.

Excel COM only (NOT Outlook). Registered in .claude/outlook_allowed_scripts.txt.
Per feedback_no_stop_process_excel: this does NOT Stop-Process; it closes one
specific workbook in whatever instance holds it.

Usage: python _close_locked_workbook.py <full_path_to_xlsx>
"""
import sys
import win32com.client
import pythoncom


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python _close_locked_workbook.py <full_path_to_xlsx>")
        return 2
    path = sys.argv[1]
    pythoncom.CoInitialize()
    # Primary: bind directly by full path via ROT.
    try:
        wb = win32com.client.GetObject(path)
        wb.Application.DisplayAlerts = False
        name = wb.Name
        wb.Close(SaveChanges=False)
        print(f"closed '{name}' without saving (on-disk file preserved)")
        return 0
    except Exception as e:
        print(f"direct GetObject close failed ({e}); trying ROT enumeration...")

    # Fallback: enumerate ALL running Excel instances via the Running Object Table
    # and close any workbook whose path/name matches. Handles the multi-instance /
    # busy-instance case where GetObject(path) binds but .Name throws. Excel COM only
    # (per feedback_no_stop_process_excel: closes the workbook, never Stop-Process).
    import os
    base = os.path.basename(path).lower()
    closed = 0
    try:
        ctx = pythoncom.CreateBindCtx(0)
        rot = pythoncom.GetRunningObjectTable()
        for mk in rot:
            try:
                disp = mk.GetDisplayName(ctx, None)
            except Exception:
                continue
            if not disp or not disp.lower().endswith('.xlsx'):
                continue
            if base not in disp.lower() and path.lower() not in disp.lower():
                continue
            try:
                obj = rot.GetObject(mk)
                wb = win32com.client.Dispatch(obj.QueryInterface(pythoncom.IID_IDispatch))
                wb.Application.DisplayAlerts = False
                nm = wb.Name
                wb.Close(SaveChanges=False)
                closed += 1
                print(f"closed '{nm}' via ROT (no save)")
            except Exception as ee:
                print(f"  ROT close attempt on {disp} -> {ee}")
    except Exception as e:
        print(f"ROT enumeration failed: {e}")
    if closed:
        return 0
    print("could not close workbook via any method (it may be held by a busy instance)")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
