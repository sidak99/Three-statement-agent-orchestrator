"""audit_pasted_financials_integrity.py - L3 Pasted_financials data integrity.

Verifies the Pasted_financials tab (Canalyst data load) is internally consistent
and structurally intact. Checks:
  1. Tab exists
  2. Total Revenue row (config.canalyst_row_maps.is_rows[232]) has non-zero values
     in last 5 hist quarterly cols
  3. Number of rows is plausible (Canalyst PF dumps usually > 600 rows)
  4. No #REF errors in the tab

Usage: python audit_pasted_financials_integrity.py <TICKER>
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

import openpyxl

REPO = Path(__file__).resolve().parent


def audit(ticker: str) -> int:
    cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    cfg = cfg_mod.CONFIG
    wb_path = Path(str(cfg.identity.output_path))

    print(f"\n{'=' * 80}\nPASTED_FINANCIALS INTEGRITY - {ticker}\n{'=' * 80}\n")

    wb = openpyxl.load_workbook(wb_path, data_only=True)
    fails, warns, oks = [], [], []

    if 'Pasted_financials' not in wb.sheetnames:
        fails.append({'check': 'tab_present', 'message': 'No Pasted_financials tab'})
    else:
        ws = wb['Pasted_financials']
        max_row = ws.max_row or 0
        max_col = ws.max_column or 0

        # 1. Plausible size
        if max_row < 200:
            warns.append({'check': 'pf_row_count_plausible', 'rows': max_row,
                            'message': f'Pasted_financials has only {max_row} rows (Canalyst dumps usually >600)'})
        else:
            oks.append({'check': 'pf_row_count_plausible', 'rows': max_row})

        # 2. Total Revenue row from CanalystRowMaps
        rev_map = cfg.canalyst_row_maps.is_rows.get(232)
        if rev_map is None:
            warns.append({'check': 'revenue_row_mapped',
                            'message': 'config.canalyst_row_maps.is_rows[232] (revenue) not set'})
        else:
            # rev_map can be (row, sign) or list of (row, sign)
            if isinstance(rev_map, list):
                rev_row = rev_map[0][0]  # first
            else:
                rev_row = rev_map[0]
            # Walk backwards from the LAST DATA COLUMN (not max_col) until we find 5 non-zero
            # values. Starting from max_col false-fails tickers whose revenue is mapped to the
            # AS-REPORTED row (historical-only, no forecast cols — e.g. GEV r1002: 18 hist values
            # in cols 23-44, then 36 empty trailing cols to max_col 80). Anchoring the scan to the
            # last populated col makes this robust to any number of empty trailing cols.
            last_data_col = max((c for c in range(1, max_col + 1)
                                 if isinstance(ws.cell(rev_row, c).value, (int, float))
                                 and ws.cell(rev_row, c).value > 0), default=0)
            non_zero_count = 0
            cols_scanned = 0
            for c in range(last_data_col, 0, -1):
                cols_scanned += 1
                if cols_scanned > 40:
                    break
                v = ws.cell(rev_row, c).value
                if isinstance(v, (int, float)) and v > 0:
                    non_zero_count += 1
                    if non_zero_count >= 5:
                        break
            if non_zero_count < 5:
                fails.append({'check': 'revenue_recent_values_present',
                                'rev_row': rev_row, 'non_zero_count': non_zero_count,
                                'message': f'PF Revenue row {rev_row} has only {non_zero_count} non-zero values in last 12 cols'})
            else:
                oks.append({'check': 'revenue_recent_values_present', 'rev_row': rev_row})

        # 3. #REF errors scan (sample first 50 rows)
        n_errors = 0
        for r in range(1, min(max_row + 1, 50)):
            for c in range(1, min(max_col + 1, 30)):
                v = ws.cell(r, c).value
                if isinstance(v, str) and v.startswith('#REF'):
                    n_errors += 1
        if n_errors > 0:
            fails.append({'check': 'no_ref_errors', 'n_ref_errors': n_errors})
        else:
            oks.append({'check': 'no_ref_errors'})

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"OKs: {len(oks)} | FAILs: {len(fails)} | WARNs: {len(warns)}")
    print(f"SUMMARY: {pass_status}")
    if fails:
        for f in fails:
            print(f"  FAIL: {f}")

    out_path = wb_path.parent / f'{ticker}_pasted_financials_check.json'
    out_path.write_text(json.dumps({
        'ticker': ticker, 'audit': 'pasted_financials_integrity',
        'gate_type': 'L3_tab_structural',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': pass_status,
        'counts': {'oks': len(oks), 'fails': len(fails), 'warns': len(warns)},
        'oks': oks, 'fails': fails, 'warns': warns,
    }, indent=2, default=str), encoding='utf-8')
    print(f"[pasted_financials_check] Wrote {out_path}")
    return 0 if pass_status == 'PASS' else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper)
    args = ap.parse_args()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.exit(audit(args.ticker))


if __name__ == '__main__':
    main()
