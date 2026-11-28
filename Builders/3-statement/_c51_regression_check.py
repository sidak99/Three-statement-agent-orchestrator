"""C.5.1 milestone — sector-semantics registry HUBS/ETSY/etc. regression diff.

Compares Model-tab r70 / r91 / r103 / r123 / r125 / r133 formulas + values between
<TICKER>_Model_PRE_C51.xlsx (pre-migration snapshot) and <TICKER>_Model_May_26.xlsx
(post-migration rebuild). PASS if all checked formulas + cell values match.

Usage:
    python _c51_regression_check.py <TICKER>

Pre-req: BEFORE rebuilding with the new code, snapshot the old workbook:
    cp <TICKER>_Model_May_26.xlsx <TICKER>_Model_PRE_C51.xlsx
Then rebuild via `python build_3statement_model.py <TICKER>` and run this script.

Sectors with adj_ebitda.add_back_sbc=True (SaaS / Consumer brand / E-commerce /
Subscription internet) MUST produce identical r70 formulas because the registry
preserves the prior `f"={cl}10-{cl}59+{cl}61+{cl}159"` string. Sectors with
add_back_sbc=False (Semis / Industrial / Healthcare) will produce different r70
formulas (no `+{cl}159`) — this is the INTENDED behavior change.
"""
import sys
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter


CHECK_ROWS = [
    (70, 'Adj EBITDA'),
    (91, 'Adj EBIT (ex SBC)'),
    (103, 'EBIT incl SBC'),
    (123, 'Adj EBT (ex SBC)'),
    (125, 'Adj NI (ex SBC)'),
    (133, 'NI incl SBC'),
]
COL_RANGE = range(17, 71)  # cols Q..BR


def load_cells(path: Path) -> dict:
    wb = openpyxl.load_workbook(path, data_only=False)
    if 'Model' not in wb.sheetnames:
        print(f"ERROR: no Model sheet in {path}")
        sys.exit(2)
    ws = wb['Model']
    out = {}
    for row, _label in CHECK_ROWS:
        for col in COL_RANGE:
            cl = get_column_letter(col)
            out[(row, cl)] = ws.cell(row, col).value
    return out


def main():
    if len(sys.argv) < 2:
        print("Usage: python _c51_regression_check.py <TICKER>")
        sys.exit(2)
    ticker = sys.argv[1].upper()
    model_dir = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models')
    pre = model_dir / f'{ticker}_Model_PRE_C51.xlsx'
    post = model_dir / f'{ticker}_Model_May_26.xlsx'
    if not pre.exists():
        print(f"ERROR: snapshot not found at {pre}")
        print(f"Snapshot the pre-migration build first: copy {post.name} -> {pre.name}")
        sys.exit(2)
    if not post.exists():
        print(f"ERROR: post-migration model not found at {post}")
        sys.exit(2)

    pre_cells = load_cells(pre)
    post_cells = load_cells(post)
    diffs = []
    same = 0
    for key in sorted(set(pre_cells.keys()) | set(post_cells.keys())):
        pv = pre_cells.get(key)
        ppv = post_cells.get(key)
        if pv == ppv:
            same += 1
            continue
        if isinstance(pv, (int, float)) and isinstance(ppv, (int, float)) and abs(pv - ppv) < 0.001:
            same += 1
            continue
        diffs.append((key, pv, ppv))

    row_labels = dict(CHECK_ROWS)
    print(f"\n[c51] {ticker} regression — {len(pre_cells)} cells checked, "
          f"rows {[r for r, _ in CHECK_ROWS]}")
    print(f"[c51]   Identical: {same}")
    print(f"[c51]   Diverged:  {len(diffs)}")
    if diffs:
        print("\nDIVERGED CELLS:")
        for (row, cl), pv, ppv in diffs[:40]:
            print(f"  r{row} ({row_labels.get(row, '?')}) col {cl}:")
            print(f"     PRE:  {pv}")
            print(f"     POST: {ppv}")
        if len(diffs) > 40:
            print(f"  ... and {len(diffs) - 40} more")
        print(f"\n[c51] {ticker} FAIL — registry rewrite changed cells that should be identical.")
        sys.exit(1)
    print(f"\n[c51] {ticker} PASS — every checked cell identical pre vs post C.5.1 migration.")
    sys.exit(0)


if __name__ == '__main__':
    main()
