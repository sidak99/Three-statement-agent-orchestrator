"""Verify ETSY + ONON fixes (skip COM recalc -- values may be from last save)."""
from openpyxl import load_workbook
from pathlib import Path

for tic, path in [('ETSY', r'C:\Users\SidSingh\Alt-Data\Finance\ETSY\Models\ETSY_Model_May_26.xlsx'),
                  ('ONON', r'C:\Users\SidSingh\Alt-Data\Finance\ONON\Models\ONON_Model_May_26.xlsx')]:
    wb=load_workbook(path, data_only=True); ws=wb['Model']
    fy_col = 65
    print(f'\n=== {tic} r80 EBITDA margin guidance ===')
    cell = ws.cell(80, fy_col)
    print(f'  Value: {cell.value}')
    print(f'  Number format: {cell.number_format!r}')
    if cell.comment:
        print(f'  Comment: {cell.comment.text}')
    else:
        print('  Comment: None')

# ETSY Build r65 buyback hist
print()
wb = load_workbook(r'C:\Users\SidSingh\Alt-Data\Finance\ETSY\Models\ETSY_Model_May_26.xlsx', data_only=True)
ws_b = wb['Build']
for r in range(1, ws_b.max_row + 1):
    label = ws_b.cell(r, 1).value
    if label and 'Buyback' in str(label):
        print(f'=== ETSY Build r{r} {label} hist ===')
        for c, lbl in [(28,'Q3-25'),(29,'Q4-25'),(30,'Q1-26 actual'),(31,'Q1-26')]:
            v = ws_b.cell(r, c).value
            v_str = f'{v:.1f}' if isinstance(v,(int,float)) else str(v)
            print(f'  {lbl}: {v_str}')
        break

# Also check Build formula at r65
wb_f = load_workbook(r'C:\Users\SidSingh\Alt-Data\Finance\ETSY\Models\ETSY_Model_May_26.xlsx', data_only=False)
ws_bf = wb_f['Build']
for r in range(1, ws_bf.max_row + 1):
    label = ws_bf.cell(r, 1).value
    if label and 'Buyback' in str(label):
        f = ws_bf.cell(r, 31).value  # Q1-26 col
        print(f'  Q1-26 formula: {f}')
        break

# ETSY consensus quarterly
print()
print('=== ETSY consensus rows Q2-26E (col 32) ===')
ws_m = wb['Model']
for r, name in [(17,'rev'),(35,'GP'),(77,'EBITDA'),(98,'EBIT'),(130,'NI')]:
    v = ws_m.cell(r, 32).value
    v_str = f'{v:.1f}' if isinstance(v,(int,float)) else str(v)
    print(f'  r{r} Cons {name} Q2-26E: {v_str}')
