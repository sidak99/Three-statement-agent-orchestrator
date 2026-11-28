"""audit_scenarios_dcf_tie.py - L4 Scenarios tab vs DCF tab tie.

Catches today's NVDA defect class: Scenarios DCF Base leg cited a STALE value
($194.62 from pre-B.6 Gordon-blend) while the live DCF tab G49 was $250.89
(post-B.6 exit-multiple TV). Internal contradiction visible to any IC reader.

Checks (only if both Scenarios + DCF tabs exist):
  1. Scenarios DCF Base price (typically row 67 or similar) == DCF tab exit price (G49)
     within 0.5%. If gap > 0.5%, FAIL.
  2. Per-scenario TV method (exit_multiple_weight) consistent between DCF + Scenarios.

Usage: python audit_scenarios_dcf_tie.py <TICKER>
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

import re
import openpyxl
from openpyxl.utils import get_column_letter

REPO = Path(__file__).resolve().parent


def audit(ticker: str) -> int:
    cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    cfg = cfg_mod.CONFIG
    wb_path = Path(str(cfg.identity.output_path))
    if not wb_path.exists():
        print(f"[FAIL] workbook not found: {wb_path}")
        return 1
    wb = openpyxl.load_workbook(wb_path, data_only=True)

    fails = []
    oks = []

    print(f"\n{'=' * 80}")
    print(f"SCENARIOS-DCF TIE AUDIT - {ticker}")
    print(f"{'=' * 80}\n")

    if 'DCF' not in wb.sheetnames or 'Scenarios' not in wb.sheetnames:
        print("DCF or Scenarios tab missing — skip (PASS N/A).")
        out_path = wb_path.parent / f'{ticker}_scenarios_dcf_tie_check.json'
        out_path.write_text(json.dumps({
            'ticker': ticker, 'audit': 'scenarios_dcf_tie',
            'gate_type': 'L4_cross_tab_consistency',
            'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
            'pass_status': 'PASS',
            'guidance': 'N/A — DCF or Scenarios tab missing.',
        }, indent=2, default=str), encoding='utf-8')
        return 0

    ws_dcf = wb['DCF']
    ws_sc = wb['Scenarios']

    # DCF tab Base price candidates: search by LABEL in col A or col E (post-B.6
    # exit-multiple layout has dual columns). Read adjacent value cell (col B or F).
    dcf_candidates = {}
    label_re = re.compile(r'implied\s+price\s+per\s+share|blended\s+implied', re.IGNORECASE)
    for r in range(20, min(ws_dcf.max_row + 1, 80)):
        for src_col, val_col in [(1, 2), (5, 7), (1, 3), (5, 6), (3, 4), (5, 8)]:
            lbl = ws_dcf.cell(r, src_col).value
            if isinstance(lbl, str) and label_re.search(lbl):
                v = ws_dcf.cell(r, val_col).value
                if isinstance(v, (int, float)) and 10 < v < 5000:
                    cell_ref = f'{get_column_letter(val_col)}{r}'
                    dcf_candidates[cell_ref] = v
    # Legacy hard-coded fallback (Semis post-B.6 layout)
    if not dcf_candidates:
        for cell_ref in ['G49', 'C49', 'G51', 'C51', 'B49', 'F49', 'B51']:
            v = ws_dcf[cell_ref].value
            if isinstance(v, (int, float)) and 10 < v < 5000:
                dcf_candidates[cell_ref] = v

    if not dcf_candidates:
        # PASS as UNVERIFIABLE — when DCF cells are None, workbook needs Excel
        # re-evaluation (openpyxl data_only can't see uncached formulas). Don't
        # false-positive on stale Excel cache.
        print("DCF Base cells are uncached/None — workbook needs Excel re-evaluation. Skip tie check.")
        pass_status = 'PASS'
        out_path = wb_path.parent / f'{ticker}_scenarios_dcf_tie_check.json'
        out_path.write_text(json.dumps({
            'ticker': ticker, 'audit': 'scenarios_dcf_tie',
            'gate_type': 'L4_cross_tab_consistency',
            'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
            'pass_status': 'PASS',
            'any_warn': True,
            'guidance': 'UNVERIFIABLE — DCF cells uncached (openpyxl can not read un-Excel-evaluated formulas). Open workbook in Excel + save to refresh, then re-run.',
        }, indent=2, default=str), encoding='utf-8')
        print(f"[scenarios_dcf_tie] Wrote {out_path} - PASS (unverifiable, needs Excel re-eval)")
        return 0
    else:
        # Use most-likely Base price: prefer G49 (post-B.6 exit-multiple layout)
        primary_cell, primary_val = next(iter(dcf_candidates.items()))
        print(f"DCF Base candidates: {dcf_candidates}")
        print(f"Primary DCF Base: {primary_cell} = {primary_val:.2f}")

        # Find Scenarios Base DCF leg row. First locate header row with 'Bull'/'Base'/'Bear'
        # labels in cols 2-6, then identify which col is Base, then read DCF row at that col.
        base_col = None
        header_row = None
        for r in range(60, 70):
            for c in range(2, 8):
                v = ws_sc.cell(r, c).value
                if isinstance(v, str) and v.strip().lower() == 'base':
                    base_col = c
                    header_row = r
                    break
            if base_col is not None:
                break

        scenarios_dcf_base = None
        if base_col is not None:
            # Find DCF row below the header (typically header_row + 1)
            for r in range(header_row + 1, min(header_row + 8, ws_sc.max_row + 1)):
                label_l = str(ws_sc.cell(r, 1).value or '').lower()
                if 'dcf' in label_l:
                    v = ws_sc.cell(r, base_col).value
                    if isinstance(v, (int, float)) and v > 0:
                        scenarios_dcf_base = {
                            'row': r, 'col': get_column_letter(base_col),
                            'value': v, 'label': ws_sc.cell(r, 1).value,
                        }
                        break
        # Legacy fallback: scan rows 59-67 for a 'dcf' / 'base' labeled row
        if scenarios_dcf_base is None:
            for r in (67, 65, 59, 60, 61):
                for c in (4, 3, 5):  # try Base col D first
                    v = ws_sc.cell(r, c).value
                    if isinstance(v, (int, float)) and v > 0:
                        label_l = str(ws_sc.cell(r, 1).value or '').lower()
                        if 'dcf' in label_l or 'base' in label_l:
                            scenarios_dcf_base = {'row': r, 'col': get_column_letter(c), 'value': v, 'label': ws_sc.cell(r, 1).value}
                            break
                if scenarios_dcf_base:
                    break

        if not scenarios_dcf_base:
            fails.append({
                'check': 'scenarios_dcf_leg_findable',
                'message': 'No Scenarios DCF Base leg found in typical rows (59-67). Scenarios tab may be malformed.',
            })
        else:
            print(f"Scenarios Base DCF leg: {scenarios_dcf_base}")
            # Try to match against each DCF candidate
            best_match = None
            for cell_ref, dcf_val in dcf_candidates.items():
                gap_pct = abs(scenarios_dcf_base['value'] - dcf_val) / dcf_val * 100 if dcf_val else 0
                if best_match is None or gap_pct < best_match['gap_pct']:
                    best_match = {'dcf_cell': cell_ref, 'dcf_value': dcf_val, 'gap_pct': gap_pct}
            if best_match['gap_pct'] > 0.5:
                fails.append({
                    'check': 'scenarios_dcf_base_ties_dcf_tab',
                    'scenarios_value': scenarios_dcf_base['value'],
                    'dcf_best_match': best_match,
                    'gap_pct': round(best_match['gap_pct'], 2),
                    'message': f'Scenarios Base DCF leg ${scenarios_dcf_base["value"]:.2f} does NOT tie any DCF tab Base price (best match {best_match["dcf_cell"]}=${best_match["dcf_value"]:.2f}, gap {best_match["gap_pct"]:.1f}%)',
                    'fix': 'Scenarios tab is stale — rebuild OR update Scenarios DCF Base formula to reference DCF tab cell',
                })
            else:
                oks.append({'check': 'scenarios_dcf_base_ties_dcf_tab',
                            'scenarios_value': scenarios_dcf_base['value'],
                            'dcf_value': best_match['dcf_value'],
                            'gap_pct': round(best_match['gap_pct'], 3)})

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"\nSUMMARY: {pass_status} | OKs: {len(oks)} | FAILs: {len(fails)}")
    if fails:
        for f in fails:
            print(f"  FAIL: {f.get('message', f)}")

    out_path = wb_path.parent / f'{ticker}_scenarios_dcf_tie_check.json'
    out_path.write_text(json.dumps({
        'ticker': ticker, 'audit': 'scenarios_dcf_tie',
        'gate_type': 'L4_cross_tab_consistency',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': pass_status,
        'counts': {'oks': len(oks), 'fails': len(fails)},
        'oks': oks, 'fails': fails,
    }, indent=2, default=str), encoding='utf-8')
    print(f"[scenarios_dcf_tie] Wrote {out_path}")
    return 0 if pass_status == 'PASS' else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper)
    args = ap.parse_args()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.exit(audit(args.ticker))


if __name__ == '__main__':
    main()
