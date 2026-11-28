"""Verify ETSY guide-vs-actual backfill rendering."""
from openpyxl import load_workbook
wb = load_workbook(r"C:\Users\SidSingh\Alt-Data\Finance\ETSY\Models\ETSY_Model_May_26.xlsx", data_only=True)
ws_b = wb['Build']; ws_m = wb['Model']
COLS = [(27,'Q1-25'),(28,'Q2-25'),(29,'Q3-25'),(30,'Q4-25'),(31,'Q1-26'),(32,'Q2-26E'),(65,'FY26E')]

print("=== ETSY Build tab cons/guide rows (hist backfill + forward) ===")
header = "Row   Label                                     "
for _, lbl in COLS:
    header += f"  {lbl:>8}"
print(header)
print("-" * len(header))

for r in range(1, ws_b.max_row + 1):
    label = ws_b.cell(r, 1).value
    if not isinstance(label, str): continue
    s = label.strip()
    if 'Consensus' in s or 'Guidance' in s or 'Firm vs Cons' in s:
        line = f"r{r:<4} {s[:42]:<42}"
        for c, lbl in COLS:
            v = ws_b.cell(r, c).value
            if isinstance(v, (int, float)):
                if abs(v) < 1:
                    line += f"  {v*100:>7.1f}%"
                else:
                    line += f"  {v:>8,.0f}"
            else:
                line += f"  {'.':>8}"
        print(line)

print()
print("=== ETSY Model tab r80 (Adj EBITDA margin guidance) ===")
for c, lbl in COLS:
    v = ws_m.cell(80, c).value
    v_str = f"{v*100:.1f}%" if isinstance(v,(int,float)) else "."
    cell = ws_m.cell(80, c)
    color = cell.font.color.rgb if (cell.font and cell.font.color) else None
    print(f"  {lbl}: {v_str:>8}  color={color}")
