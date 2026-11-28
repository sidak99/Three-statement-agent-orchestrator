"""Force full recalc of the SNOW model via an ISOLATED Excel instance (DispatchEx,
so any Excel the user has open is left untouched), then verify the share-count +
EPS rows across the first forecast quarters. One-off utility for the diluted-share fix."""
import win32com.client, pythoncom
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from pathlib import Path

OUT = Path(r"C:\Users\SidSingh\alt-data\Finance\SNOW\Models\SNOW_Model_May_26.xlsx")

pythoncom.CoInitialize()
xl = win32com.client.DispatchEx('Excel.Application')   # dedicated new instance
xl.Visible = False; xl.DisplayAlerts = False
try:
    wb = xl.Workbooks.Open(str(OUT), UpdateLinks=0)
    xl.CalculateFullRebuild(); wb.Save(); wb.Close(SaveChanges=False)
finally:
    xl.Quit(); pythoncom.CoUninitialize()

wb = load_workbook(OUT, data_only=True)
m = wb['Model']
cols = list(range(30, 42))  # AD (last hist) .. AO
print('period :', [m.cell(3, c).value for c in cols])
def row(r, lbl):
    out = []
    for c in cols:
        v = m.cell(r, c).value
        out.append(f'{v:.2f}' if isinstance(v, (int, float)) else str(v))
    print(f'  r{r} {lbl:18}', out)
row(252, 'Basic')
row(253, 'Diluted')
# premium = diluted/basic - 1
prem = []
for c in cols:
    b = m.cell(252, c).value; d = m.cell(253, c).value
    prem.append(f'{(d/b-1)*100:.2f}%' if isinstance(b, (int, float)) and b else 'n/a')
print('  premium (dil/basic-1)', prem)
row(137, 'GAAP EPS-Dil')
row(129, 'Adj EPS-Dil')
