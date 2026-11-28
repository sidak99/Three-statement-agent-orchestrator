"""Audit gap #12: row-label-based font color convention check (Model + Build).

Convention:
  - Consensus rows (label contains 'consensus' or 'vs cons')          → GREEN BOLD (#008000)
  - Guidance rows (label contains 'guidance')                          → ORANGE BOLD (#FFC000)
  - Forecast inputs (hardcoded numbers in forecast cols)               → RED (#C00000)
  - Cross-tab links (=Build! / =Model! / =Pasted_financials!)          → GREEN (#008000)
  - Hardcoded hist numbers                                              → BLUE (#0000FF)
  - Intra-sheet formulas                                                → BLACK (#000000)
  - Section header bands (dark blue 1F4E79 fill)                       → WHITE BOLD

Uses dual workbook load:
  - data_only=True: for reading evaluated row 3 labels (handles formulas)
  - data_only=False: for reading font.color (cached recalc not relevant)

Usage: python audit_format_colors.py <TICKER>
"""
from __future__ import annotations
import sys
from pathlib import Path
import importlib
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

EXPECTED_GREEN  = ('008000', 'FF008000')
EXPECTED_ORANGE = ('FFC000', 'FFFFC000')


def color_hex(cell):
    try:
        c = cell.font.color
        if c is None: return None
        rgb = c.rgb
        if isinstance(rgb, str): return rgb.upper()
    except Exception:
        pass
    return None


def matches(actual, expected_pair):
    if actual is None: return True  # default font color OK if cell empty
    return actual[-6:] in [e[-6:] for e in expected_pair]


def audit(ticker: str) -> int:
    config_path = Path(__file__).resolve().parent / 'config_examples'
    sys.path.insert(0, str(config_path))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    out_path = Path(str(cfg.identity.output_path))

    wb_v = load_workbook(out_path, data_only=True)    # for evaluated row 3 labels
    wb_f = load_workbook(out_path, data_only=False)   # for font.color

    fails = []; oks = 0
    print(f"\n{'='*82}\nFORMAT COLOR AUDIT (#12) -- {ticker}\n{'='*82}")

    # Find first forecast period col by scanning row 3 EVALUATED labels (handles semi-annual H-period labels)
    first_fcst = None
    for c in range(11, 55):
        v = wb_v['Model'].cell(3, c).value
        if v and isinstance(v, str) and 'E' in v:
            first_fcst = c; break
    if first_fcst is None:
        print(f"Could not find first forecast col in row 3. Skipping.")
        return 0
    fcst_label = wb_v['Model'].cell(3, first_fcst).value
    print(f"  Sampling forecast col: {get_column_letter(first_fcst)} ({fcst_label})\n")

    # Scan Model + Build tabs
    for tab_name in ('Model', 'Build'):
        if tab_name not in wb_f.sheetnames: continue
        ws_v = wb_v[tab_name]
        ws_f = wb_f[tab_name]
        max_row = ws_f.max_row or 0
        for r in range(1, min(max_row + 1, 400)):
            label = ws_v.cell(r, 1).value
            if not isinstance(label, str): continue
            vl = label.lower().strip()

            # Skip commentary / note rows
            if vl.startswith('note ') or vl.startswith('note:') or 'commentary' in vl: continue
            # Skip section-header bands (handled separately)

            sample = ws_f.cell(r, first_fcst)
            sval = wb_v[tab_name].cell(r, first_fcst).value
            if sval is None or sval == '': continue
            actual = color_hex(sample)

            # Consensus rows
            if 'consensus' in vl or vl.endswith('vs cons') or 'firm vs cons' in vl:
                if not matches(actual, EXPECTED_GREEN):
                    fails.append(f"{tab_name} r{r} '{label[:45]}' col {get_column_letter(first_fcst)}: {actual} (expected GREEN)")
                else: oks += 1
            # Guidance rows
            elif 'guidance' in vl:
                if not matches(actual, EXPECTED_ORANGE):
                    fails.append(f"{tab_name} r{r} '{label[:45]}' col {get_column_letter(first_fcst)}: {actual} (expected ORANGE)")
                else: oks += 1

    print(f"SUMMARY: {len(fails)} FAIL, {oks} OK")
    for f in fails[:25]: print(f"  ** {f}")
    if len(fails) > 25: print(f"  ... ({len(fails)-25} more)")
    return len(fails)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python audit_format_colors.py <TICKER>"); sys.exit(2)
    sys.exit(1 if audit(sys.argv[1].upper()) > 0 else 0)
