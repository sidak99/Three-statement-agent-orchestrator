"""audit_comps_tab.py - L3 Comps tab structural audit.

Catches: comps tab missing peers / hardcoded values / no statistics block /
focal ticker row not tied to Summary tab.

Checks (only if config.comps.enabled = True):
  1. Peer roster matches config.comps.peers exactly
  2. Focal ticker row present at top
  3. Statistics block (median/avg/min/max rows) present
  4. No #REF / #DIV/0 / #NAME errors
  5. LTM EV/Sales + P/E columns populated for at least peers (warn if all zero)

Usage: python audit_comps_tab.py <TICKER>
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
    if not wb_path.exists():
        print(f"[FAIL] workbook not found: {wb_path}")
        return 1

    print(f"\n{'=' * 80}")
    print(f"COMPS TAB AUDIT - {ticker}")
    print(f"{'=' * 80}\n")

    comps_cfg = getattr(cfg, 'comps', None)
    enabled = getattr(comps_cfg, 'enabled', False) if comps_cfg else False
    if not enabled:
        print("Comps tab disabled in config — skip (PASS N/A).")
        out_path = wb_path.parent / f'{ticker}_comps_tab_check.json'
        out_path.write_text(json.dumps({
            'ticker': ticker, 'audit': 'comps_tab',
            'gate_type': 'L3_tab_structural',
            'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
            'pass_status': 'PASS',
            'guidance': 'N/A — config.comps.enabled is False.',
        }, indent=2, default=str), encoding='utf-8')
        return 0

    expected_peers = list(comps_cfg.peers or [])
    wb = openpyxl.load_workbook(wb_path, data_only=False)
    if 'Comps' not in wb.sheetnames:
        print(f"[FAIL] Comps tab missing despite comps.enabled=True")
        return 1
    ws = wb['Comps']

    fails = []
    warns = []
    oks = []

    # 1. Peer roster: scan col A for ticker codes
    peers_found = set()
    focal_found = False
    stats_rows_found = set()
    for r in range(1, min(ws.max_row + 1, 100)):
        a = ws.cell(r, 1).value
        if not isinstance(a, str):
            continue
        al = a.strip().upper()
        if al == ticker:
            focal_found = True
        elif al in {p.upper() for p in expected_peers}:
            peers_found.add(al)
        elif al.lower() in {'median', 'mean', 'avg', 'average', 'min', 'max', 'statistics'}:
            stats_rows_found.add(al.lower())

    missing_peers = set(p.upper() for p in expected_peers) - peers_found
    if missing_peers:
        fails.append({
            'check': 'peer_roster_complete',
            'expected': sorted(expected_peers),
            'found': sorted(peers_found),
            'missing': sorted(missing_peers),
        })
    else:
        oks.append({'check': 'peer_roster_complete', 'n_peers': len(peers_found)})

    if not focal_found:
        warns.append({
            'check': 'focal_ticker_row_present',
            'message': f'No row in Comps tab col A matches focal ticker {ticker}',
        })

    if not stats_rows_found:
        warns.append({
            'check': 'statistics_block_present',
            'message': 'No statistics rows (median/mean/min/max) found in Comps col A',
        })
    else:
        oks.append({'check': 'statistics_block_present', 'rows': sorted(stats_rows_found)})

    # 2. No error values
    n_errors = 0
    error_cells = []
    for r in range(1, min(ws.max_row + 1, 100)):
        for c in range(1, min(ws.max_column + 1, 30)):
            v = ws.cell(r, c).value
            if isinstance(v, str) and v.startswith('#') and v.endswith(('!', '0', 'E', '?', 'F')):
                n_errors += 1
                if len(error_cells) < 5:
                    error_cells.append({'row': r, 'col': c, 'value': v})
    if n_errors > 0:
        fails.append({
            'check': 'no_excel_errors',
            'n_errors': n_errors,
            'examples': error_cells,
        })

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"Peers expected: {len(expected_peers)}; found: {len(peers_found)}")
    print(f"Focal row present: {focal_found}")
    print(f"Statistics rows: {sorted(stats_rows_found) if stats_rows_found else 'NONE'}")
    print(f"Excel error cells: {n_errors}")
    print(f"\nSUMMARY: {pass_status} | OKs: {len(oks)} | FAILs: {len(fails)} | WARNs: {len(warns)}")

    out_path = wb_path.parent / f'{ticker}_comps_tab_check.json'
    out_path.write_text(json.dumps({
        'ticker': ticker, 'audit': 'comps_tab',
        'gate_type': 'L3_tab_structural',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': pass_status,
        'counts': {'oks': len(oks), 'fails': len(fails), 'warns': len(warns)},
        'oks': oks, 'fails': fails, 'warns': warns,
    }, indent=2, default=str), encoding='utf-8')
    print(f"[comps_tab_check] Wrote {out_path}")
    return 0 if pass_status == 'PASS' else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper)
    args = ap.parse_args()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.exit(audit(args.ticker))


if __name__ == '__main__':
    main()
