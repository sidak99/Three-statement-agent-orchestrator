"""Audit gap #5: Build tab cons cell values match CONFIG.consensus.values.

Catches the silent-failure case where step 6f writes a different value than what's in
CONFIG (e.g., if a config key is malformed, the wire fails silently, leaving the cell
with stale template content). Cross-verifies CONFIG → Workbook for every populated cons key.

Usage: python audit_build_cons_sync.py <TICKER>
"""
from __future__ import annotations
import sys
from pathlib import Path
import importlib
from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string

# Same mapping the builder uses (build_3statement_model.py:CONSENSUS_METRIC_ROW)
CONSENSUS_METRIC_ROW = {
    'revenue':      17,
    'gross_profit': 35,
    'adj_ebitda':   77,
    'adj_ebit':     98,
    'adj_ni':      130,
}


def audit(ticker: str) -> int:
    config_path = Path(__file__).resolve().parent / 'config_examples'
    sys.path.insert(0, str(config_path))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG

    out_path = Path(str(cfg.identity.output_path))
    wb_v = load_workbook(out_path, data_only=True)
    ws = wb_v['Model']

    fails = []; oks = 0
    print(f"\n{'='*78}\nBUILD CONS SYNC AUDIT (#5) -- {ticker}\n{'='*78}")

    for (metric, col), cfg_val in cfg.consensus.values.items():
        cons_row = CONSENSUS_METRIC_ROW.get(metric)
        if cons_row is None:
            continue   # metric not template-routed (e.g. 'eps'/'fcf'); skip
        col_idx = column_index_from_string(col)
        wb_val = ws.cell(cons_row, col_idx).value
        if wb_val is None:
            fails.append(f"{metric} {col}: CONFIG has {cfg_val:,.2f} but workbook r{cons_row} EMPTY")
            continue
        if not isinstance(wb_val, (int, float)):
            fails.append(f"{metric} {col}: workbook r{cons_row} = {wb_val} (non-numeric)")
            continue
        # Compare with tolerance for rounding
        if abs(wb_val - cfg_val) / max(abs(cfg_val), 0.01) > 0.001:
            fails.append(f"{metric} {col}: CONFIG {cfg_val:,.2f} vs workbook r{cons_row} {wb_val:,.2f} (Δ {abs(wb_val-cfg_val):,.2f})")
        else:
            oks += 1

    print(f"SUMMARY: {len(fails)} FAIL, {oks} OK ({len(fails)+oks} cons values cross-checked)")
    for f in fails[:25]: print(f"  ** {f}")
    if len(fails) > 25: print(f"  ... ({len(fails)-25} more)")
    return len(fails)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python audit_build_cons_sync.py <TICKER>"); sys.exit(2)
    sys.exit(1 if audit(sys.argv[1].upper()) > 0 else 0)
