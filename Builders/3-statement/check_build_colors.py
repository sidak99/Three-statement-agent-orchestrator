"""Verify Consensus rows are green + Guidance rows are orange in Build tab."""
from openpyxl import load_workbook
OUT = r"C:\Users\SidSingh\Alt-Data\Finance\ETSY\Models\ETSY_Model_May_26.xlsx"
wb = load_workbook(OUT, data_only=False)
ws = wb['Build']

EXPECTED_GREEN = ['008000', 'FF008000', '00008000']
EXPECTED_ORANGE = ['FFC000', 'FFFFC000', '00FFC000']

print(f"{'Row':<5} {'Label':<50} {'Type':<10} {'Q2-26E font color':<20} {'Status'}")
print('-' * 110)
for r in range(1, ws.max_row + 1):
    label = ws.cell(r, 1).value
    if not isinstance(label, str): continue
    s = label.strip()
    if 'Consensus' in s:
        expected_type = 'CONS'
        expected = EXPECTED_GREEN
    elif 'Guidance' in s:
        expected_type = 'GUIDE'
        expected = EXPECTED_ORANGE
    else:
        continue
    # Check col 32 (Q2-26E) which should have a value for both Cons and Guide
    cell = ws.cell(r, 32)
    font_rgb = cell.font.color.rgb if (cell.font and cell.font.color) else None
    label_cell = ws.cell(r, 1)
    label_rgb = label_cell.font.color.rgb if (label_cell.font and label_cell.font.color) else None
    ok = font_rgb in expected or label_rgb in expected
    status = 'OK' if ok else '** WRONG'
    print(f"r{r:<4} {s[:48]:<50} {expected_type:<10} val={font_rgb}/lbl={label_rgb}  {status}")
