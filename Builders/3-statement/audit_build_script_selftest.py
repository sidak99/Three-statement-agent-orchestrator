"""audit_build_script_selftest.py - L2 build-time formula syntax + structure check.

Defense-in-depth Layer 2. Catches at write-time the kind of formula bugs that
currently only surface at post-build audits (e.g. r103 sector-aware fix shipped
today required full audit run to detect; with this self-test, the malformed
formula would be flagged at build time).

v1 checks (fast — runs in seconds via openpyxl alone):
  1. No #REF / #DIV/0 / #NAME literal strings in any tab
  2. Every formula cell has balanced parens (= count of '(' matches count of ')')
  3. Every cross-tab reference resolves to an existing tab name (=Build!, =DCF!, etc.)
  4. No `*(1+0.NNNNN)` style inline literals in Build tab forecast cols (same as
     audit_build_tab_structure.py check 3b but runs as part of build self-test)
  5. Specific algebraic-row sanity: Model r103 formula on annual cols matches
     sector-aware pattern (per SECTOR_SEMANTICS adj_ebitda.add_back_sbc)

Usage: python audit_build_script_selftest.py <TICKER>
"""
from __future__ import annotations

import argparse
import importlib
import json
import re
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
    if not wb_path.exists():
        print(f"[FAIL] workbook not found: {wb_path}")
        return 1
    wb = openpyxl.load_workbook(wb_path, data_only=False)

    sector = cfg.identity.sector
    sys.path.insert(0, str(REPO))
    import sector_kpis
    sem = sector_kpis.get_sector_semantics(sector)

    print(f"\n{'=' * 80}\nBUILD SCRIPT SELF-TEST - {ticker} ({sector})\n{'=' * 80}\n")

    fails, warns, oks = [], [], []

    tab_names = set(wb.sheetnames)
    n_formulas_scanned = 0
    n_cells_scanned = 0
    excel_errors = []
    unbalanced = []
    broken_xtab = []
    inline_literals = []

    cross_tab_re = re.compile(r"=\s*(['\"]?)([A-Za-z_][A-Za-z0-9_ ]*)\1\!")
    INLINE_LITERAL_RE = re.compile(r'\*\s*\(\s*1\s*\+\s*([0-9]*\.[0-9]+)\s*\)')

    for tab_name in wb.sheetnames:
        ws = wb[tab_name]
        for r in range(1, min(ws.max_row + 1, 400)):
            for c in range(1, min(ws.max_column + 1, 75)):
                v = ws.cell(r, c).value
                if v is None:
                    continue
                n_cells_scanned += 1
                if isinstance(v, str):
                    # Excel error strings
                    if v.startswith('#') and v.endswith(('!', '0', '?', 'F', 'E', 'M')):
                        excel_errors.append({'tab': tab_name, 'cell': f'{get_column_letter(c)}{r}', 'value': v})
                    elif v.startswith('='):
                        n_formulas_scanned += 1
                        # Balanced parens
                        opens = v.count('(')
                        closes = v.count(')')
                        if opens != closes:
                            unbalanced.append({'tab': tab_name, 'cell': f'{get_column_letter(c)}{r}',
                                                'formula': v[:60], 'parens': f'{opens} ( vs {closes} )'})
                        # Cross-tab ref
                        for m in cross_tab_re.finditer(v):
                            ref_tab = m.group(2).strip()
                            if ref_tab not in tab_names:
                                broken_xtab.append({'tab': tab_name, 'cell': f'{get_column_letter(c)}{r}',
                                                     'formula': v[:60], 'broken_ref': ref_tab})
                                break
                        # Inline literal (Build tab only)
                        if tab_name == 'Build':
                            for m in INLINE_LITERAL_RE.finditer(v):
                                rate_str = m.group(1)
                                try:
                                    rate_val = float(rate_str)
                                    if 0 < rate_val < 5:  # plausible rate
                                        inline_literals.append({
                                            'tab': tab_name, 'cell': f'{get_column_letter(c)}{r}',
                                            'formula': v[:60], 'inline_rate': rate_str,
                                        })
                                        break
                                except ValueError:
                                    pass

    if excel_errors:
        fails.append({'check': 'no_excel_errors', 'count': len(excel_errors),
                       'examples': excel_errors[:5]})
    if unbalanced:
        fails.append({'check': 'balanced_parens', 'count': len(unbalanced),
                       'examples': unbalanced[:5]})
    if broken_xtab:
        fails.append({'check': 'cross_tab_refs_resolve', 'count': len(broken_xtab),
                       'examples': broken_xtab[:5]})
    if inline_literals:
        fails.append({'check': 'no_inline_literal_rates_on_build', 'count': len(inline_literals),
                       'examples': inline_literals[:5]})

    # Sector-specific spot check: r103 annual formula must match SECTOR_SEMANTICS
    ws_m = wb['Model']
    expected_r103_suffix = '-' + '159' if sem['adj_ebitda']['add_back_sbc'] else ''
    # Sample a forecast annual col (col 65 = BM usually)
    f_annual = ws_m.cell(103, 65).value
    if isinstance(f_annual, str) and f_annual.startswith('='):
        if sem['adj_ebitda']['add_back_sbc'] and '159' not in f_annual:
            warns.append({'check': 'r103_annual_sector_aware',
                            'message': f'r103 annual ({sector}) expected to include `-159` (sbc=True); found: {f_annual[:50]}'})
        elif not sem['adj_ebitda']['add_back_sbc'] and '-' + '{cl}159' in f_annual.replace(' ', ''):
            warns.append({'check': 'r103_annual_sector_aware',
                            'message': f'r103 annual ({sector}) should NOT include `-159` (sbc=False); found: {f_annual[:50]}'})

    oks.append({'scanned': {'cells': n_cells_scanned, 'formulas': n_formulas_scanned, 'tabs': len(tab_names)}})

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"Scanned: {n_cells_scanned} cells, {n_formulas_scanned} formulas across {len(tab_names)} tabs")
    print(f"Excel errors: {len(excel_errors)}")
    print(f"Unbalanced parens: {len(unbalanced)}")
    print(f"Broken cross-tab refs: {len(broken_xtab)}")
    print(f"Inline literal rates: {len(inline_literals)}")
    print(f"\nSUMMARY: {pass_status} | {len(fails)} FAIL | {len(warns)} WARN")

    out_path = wb_path.parent / f'{ticker}_build_selftest_check.json'
    out_path.write_text(json.dumps({
        'ticker': ticker, 'audit': 'build_script_selftest',
        'gate_type': 'L2_build_time_formula',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': pass_status,
        'counts': {'cells': n_cells_scanned, 'formulas': n_formulas_scanned,
                    'fails': len(fails), 'warns': len(warns), 'oks': len(oks)},
        'fails': fails, 'warns': warns,
    }, indent=2, default=str), encoding='utf-8')
    print(f"[build_selftest] Wrote {out_path}")
    return 0 if pass_status == 'PASS' else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper)
    args = ap.parse_args()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.exit(audit(args.ticker))


if __name__ == '__main__':
    main()
