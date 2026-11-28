"""Force full recalc of SPOT Model via Excel COM. Post-openpyxl-write."""
import win32com.client, pythoncom
from pathlib import Path
SRC = Path(r"C:\Users\SidSingh\Alt-Data\Finance\SPOT\Models\SPOT_Model_May_26.xlsx")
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
