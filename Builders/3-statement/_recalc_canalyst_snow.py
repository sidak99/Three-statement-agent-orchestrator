"""Force full recalc of the SNOW Canalyst file via Excel COM.

Needed after openpyxl write — openpyxl doesn't compute formulas; saving via openpyxl
invalidates the formula cache (data_only=True reads return None until Excel recomputes).

Usage: python _recalc_canalyst_snow.py
"""
import win32com.client, pythoncom
from pathlib import Path

SRC = Path(r"C:\Users\SidSingh\alt-data\Finance\SNOW\Models\Canalyst\Snowflake SNOW US.xlsx")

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
