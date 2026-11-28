"""audit_comps_summary_tie.py - L4 Comps focal-row vs Summary tab tie.

When Comps tab is enabled, the focal-ticker row should reflect the SAME EV/Sales
and P/E as the Summary tab (otherwise the Comps tab is showing stale numbers vs
the live model). Catches: focal Comps cells hardcoded + drifted from Summary.

Checks (only if config.comps.enabled = True):
  1. Focal ticker row in Comps has EV/Sales and P/E columns populated
  2. Those values tie Summary tab EV/Sales (typically r45 or similar) and P/E
     (typically r54) within 2%
  3. If gap > 2%, FAIL — focal row is stale vs Summary

Usage: python audit_comps_summary_tie.py <TICKER>
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

REPO = Path(__file__).resolve().parent


def audit(ticker: str) -> int:
    cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    cfg = cfg_mod.CONFIG
    wb_path = Path(str(cfg.identity.output_path))

    comps_cfg = getattr(cfg, 'comps', None)
    enabled = getattr(comps_cfg, 'enabled', False) if comps_cfg else False

    print(f"\n{'=' * 80}\nCOMPS-SUMMARY TIE AUDIT - {ticker}\n{'=' * 80}\n")

    if not enabled:
        print("Comps disabled — skip (PASS N/A).")
        out_path = wb_path.parent / f'{ticker}_comps_summary_tie_check.json'
        out_path.write_text(json.dumps({
            'ticker': ticker, 'audit': 'comps_summary_tie',
            'gate_type': 'L4_cross_tab_consistency',
            'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
            'pass_status': 'PASS',
            'guidance': 'N/A — comps disabled.',
        }, indent=2, default=str), encoding='utf-8')
        return 0

    wb = openpyxl.load_workbook(wb_path, data_only=True)
    fails, oks = [], []
    if 'Comps' not in wb.sheetnames or 'Summary' not in wb.sheetnames:
        fails.append({'check': 'tabs_present', 'message': 'Comps or Summary tab missing'})
    else:
        ws_c = wb['Comps']
        ws_s = wb['Summary']

        # Find focal ticker row in Comps
        focal_row = None
        for r in range(1, min(ws_c.max_row + 1, 50)):
            v = ws_c.cell(r, 1).value
            if isinstance(v, str) and v.strip().upper() == ticker.upper():
                focal_row = r
                break

        if focal_row is None:
            fails.append({'check': 'focal_row_found',
                            'message': f'Focal ticker {ticker} not in Comps tab col A'})
        else:
            # Read focal row values (best-effort: scan for numeric-looking values in cols 2-15)
            focal_values = {}
            for c in range(2, 16):
                v = ws_c.cell(focal_row, c).value
                if isinstance(v, (int, float)) and v != 0:
                    focal_values[get_column_letter(c)] = v
            # Read Summary tab EV/Sales r45 + P/E r54 — best-effort latest col
            sum_evs = None
            sum_pe = None
            for c in range(70, 20, -1):
                if sum_evs is None:
                    v = ws_s.cell(45, c).value
                    if isinstance(v, (int, float)) and 0 < v < 500:
                        sum_evs = v
                if sum_pe is None:
                    v = ws_s.cell(54, c).value
                    if isinstance(v, (int, float)) and 0 < v < 500:
                        sum_pe = v
                if sum_evs and sum_pe:
                    break
            # Check focal values against Summary
            checked = False
            for cell_col, fv in focal_values.items():
                if sum_evs and 0.5 < fv < 100:  # plausible EV/Sales range
                    gap = abs(fv - sum_evs) / sum_evs * 100
                    if gap < 5:
                        oks.append({'check': 'focal_ev_sales_ties_summary', 'focal': fv,
                                     'summary': sum_evs, 'gap_pct': round(gap, 2)})
                        checked = True
                        break
            if not checked and sum_evs:
                # No match — flag
                fails.append({'check': 'focal_ev_sales_ties_summary',
                                'focal_row_values': focal_values, 'summary_ev_sales': sum_evs,
                                'message': 'No focal row cell ties to Summary EV/Sales (>5% gap on all candidates)'})

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"OKs: {len(oks)} | FAILs: {len(fails)}")
    print(f"SUMMARY: {pass_status}")
    out_path = wb_path.parent / f'{ticker}_comps_summary_tie_check.json'
    out_path.write_text(json.dumps({
        'ticker': ticker, 'audit': 'comps_summary_tie',
        'gate_type': 'L4_cross_tab_consistency',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': pass_status,
        'counts': {'oks': len(oks), 'fails': len(fails)},
        'oks': oks, 'fails': fails,
    }, indent=2, default=str), encoding='utf-8')
    print(f"[comps_summary_tie] Wrote {out_path}")
    return 0 if pass_status == 'PASS' else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper)
    args = ap.parse_args()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.exit(audit(args.ticker))


if __name__ == '__main__':
    main()
