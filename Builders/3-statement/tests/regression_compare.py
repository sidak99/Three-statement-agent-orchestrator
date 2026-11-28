"""Regression: compare NEW (generic builder) output vs OLD (MNDY-specific builder) output."""
import openpyxl
from openpyxl.utils import get_column_letter

NEW = r'C:\Users\SidSingh\Alt-Data\Finance\MNDY\Models\MNDY_Model_May_26_NEW.xlsx'
OLD = r'C:\Users\SidSingh\Alt-Data\Finance\MNDY\Models\MNDY_Model_May_26_OLD.xlsx'

wb_new = openpyxl.load_workbook(NEW, data_only=False)
wb_old = openpyxl.load_workbook(OLD, data_only=False)

print("Sheet comparison:")
print(f"  NEW sheets: {wb_new.sheetnames}")
print(f"  OLD sheets: {wb_old.sheetnames}")

if set(wb_new.sheetnames) != set(wb_old.sheetnames):
    print("DIVERGENCE: sheet sets differ")

diffs_by_sheet = {}
sample_diffs = {}

for sheet in wb_new.sheetnames:
    if sheet not in wb_old.sheetnames: continue
    ws_n = wb_new[sheet]
    ws_o = wb_old[sheet]
    max_r = max(ws_n.max_row or 0, ws_o.max_row or 0)
    max_c = max(ws_n.max_column or 0, ws_o.max_column or 0)
    diffs = 0
    sd = []
    for r in range(1, max_r + 1):
        for c in range(1, max_c + 1):
            v_n = ws_n.cell(r, c).value
            v_o = ws_o.cell(r, c).value
            if v_n != v_o:
                diffs += 1
                if len(sd) < 10:
                    sd.append((r, c, repr(v_n)[:40], repr(v_o)[:40]))
    diffs_by_sheet[sheet] = diffs
    sample_diffs[sheet] = sd

print("\nDiff counts by sheet:")
for sheet, n in diffs_by_sheet.items():
    print(f"  {sheet}: {n} cells differ")

for sheet, sd in sample_diffs.items():
    if sd:
        print(f"\nFirst diffs in {sheet}:")
        for r, c, n, o in sd:
            print(f"  r{r} {get_column_letter(c)}: NEW={n}  OLD={o}")
