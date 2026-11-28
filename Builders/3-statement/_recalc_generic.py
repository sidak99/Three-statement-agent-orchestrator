"""Force full recalc of a ticker's Model.xlsx via Excel COM. Usage: python _recalc_generic.py <TICKER>"""
import sys, win32com.client, pythoncom
from pathlib import Path

ticker = sys.argv[1].upper()
_models_dir = Path(rf"C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models")
SRC = _models_dir / f"{ticker}_Model_May_26.xlsx"
if not SRC.exists():
    # Try alt naming, then glob any month-named model (e.g. LIME_Model_Jun_26.xlsx)
    alt = _models_dir / f"{ticker}_Model.xlsx"
    if alt.exists():
        SRC = alt
    else:
        cands = [p for p in _models_dir.glob(f"{ticker}_Model*.xlsx")
                 if "_rebuild_backup" not in str(p) and "archive" not in str(p)]
        if len(cands) == 1:
            SRC = cands[0]
        elif len(cands) > 1:
            print(f"ERROR: multiple model files for {ticker}: {[p.name for p in cands]} -- disambiguate")
            sys.exit(1)
        else:
            print(f"ERROR: no model file for {ticker}")
            sys.exit(1)
pythoncom.CoInitialize()
xl = win32com.client.DispatchEx('Excel.Application')
xl.Visible = False
xl.DisplayAlerts = False
try:
    wb = xl.Workbooks.Open(str(SRC), UpdateLinks=0)
    xl.CalculateFullRebuild()
    wb.Save()
    wb.Close(SaveChanges=False)
    print(f"Recalc done: {SRC.name}")
finally:
    xl.Quit()
    pythoncom.CoUninitialize()
