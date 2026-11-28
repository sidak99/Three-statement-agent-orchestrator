"""Force recalc via COM, then check ETSY shares + EPS rows."""
import win32com.client, pythoncom
from openpyxl import load_workbook
from pathlib import Path

OUT = Path(r"C:\Users\SidSingh\Alt-Data\Finance\ETSY\Models\ETSY_Model_May_26.xlsx")

pythoncom.CoInitialize()
xl = win32com.client.gencache.EnsureDispatch('Excel.Application')
xl.Visible=False; xl.DisplayAlerts=False
try:
    wb = xl.Workbooks.Open(str(OUT), UpdateLinks=0)
    xl.CalculateFullRebuild(); wb.Save(); wb.Close(SaveChanges=False)
finally:
    xl.Quit(); pythoncom.CoUninitialize()

wb = load_workbook(OUT, data_only=True)
ws = wb['Model']
print('Q1-26 (col 31) after COM save:')
for r, lbl in [(125, 'Adj NI ex SBC'), (128, 'Adj EPS-Basic'), (129, 'Adj EPS-Diluted'),
               (133, 'NI incl SBC (GAAP)'), (136, 'EPS-Basic'), (137, 'EPS-Diluted'),
               (140, 'Basic shares disp'), (141, 'Diluted shares disp'),
               (249, 'GAAP NI'), (250, 'EPS-Basic data'), (251, 'EPS-Diluted data'),
               (252, 'Basic shares data'), (253, 'Diluted shares data')]:
    v = ws.cell(r, 31).value
    v_str = f'{v:.3f}' if isinstance(v,(int,float)) else str(v)
    print(f'  r{r:3} {lbl:25}: {v_str}')
