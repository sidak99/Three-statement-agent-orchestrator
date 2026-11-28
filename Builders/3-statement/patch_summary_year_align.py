"""One-off patch: rewrite Summary tab r40-r44 direct refs to INDEX/MATCH on year labels.

The MNDY-inherited Summary template hardcoded `=Model!BG228` etc., which locks col B to
FY2020 — fine for MNDY, broken for tickers that IPO'd later (PUIG → FY2023 hist start).

Fix: replace each row's direct ref with =INDEX(Model!{row}:{row}, MATCH({col}$5, Model!$3:$3, 0))
so every Summary col self-aligns against its r5 year label.

Usage:
    python patch_summary_year_align.py                 # all 6 tickers
    python patch_summary_year_align.py MNDY PUIG       # specific tickers
"""
from __future__ import annotations
import sys
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


DEFAULT_TICKERS = ['MNDY', 'KTB', 'ETSY', 'PUIG', 'ONON', 'BIRK']

# Summary row -> Model row mapping
SUMMARY_DIRECT_REFS = {
    40: 228,   # Share price (USD) - avg
    41: 141,   # Diluted share count
    43: 226,   # Net debt
    44: 292,   # NCI
}


def patch_one(ticker: str) -> bool:
    wb_path = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker.upper()}\Models\{ticker.upper()}_Model_May_26.xlsx')
    if not wb_path.exists():
        print(f"  ! {ticker}: workbook not found at {wb_path}")
        return False

    wb = load_workbook(wb_path)
    if 'Summary' not in wb.sheetnames:
        print(f"  ! {ticker}: Summary tab missing")
        return False
    ws = wb['Summary']

    rewrites = 0
    for sum_row, model_row in SUMMARY_DIRECT_REFS.items():
        for sum_col in range(2, 13):   # B..L (includes col 12 = FY+last forecast year)
            cl = get_column_letter(sum_col)
            new_formula = (
                f"=IFERROR(INDEX(Model!{model_row}:{model_row}, "
                f"MATCH(Summary!{cl}$5, Model!$3:$3, 0)), 0)"
            )
            old_val = ws.cell(sum_row, sum_col).value
            ws.cell(sum_row, sum_col).value = new_formula
            if old_val != new_formula:
                rewrites += 1

    wb.save(wb_path)
    print(f"  {ticker:<6}: {rewrites} cells rewritten in Summary r40-r44")
    return True


def main():
    tickers = [t.upper() for t in sys.argv[1:]] if len(sys.argv) > 1 else DEFAULT_TICKERS
    print(f"Patching Summary tab year-alignment for: {tickers}\n")
    for t in tickers:
        patch_one(t)
    print("\nDone. Re-recalc + re-run audit_summary.py to verify Market cap > 0.")


if __name__ == '__main__':
    main()
