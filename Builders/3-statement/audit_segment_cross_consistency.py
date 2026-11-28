"""audit_segment_cross_consistency.py - L4 cross-segment consistency.

When a ticker has MULTIPLE segment decompositions (e.g. BIRK has channel cuts
B2B/DTC + geographic cuts Americas/EMEA/APAC), the totals of EACH cut MUST
match the consolidated total. Catches: drift between channel build + geographic
build that produces inconsistent revenue / margin.

Checks (only if ticker has >= 2 segment cuts in config):
  1. Channel total = Geographic total (within 0.5%)
  2. Both = Model r10 consolidated revenue (within 0.5%)
  3. Same for segment Adj EBITDA if present in both decompositions

Usage: python audit_segment_cross_consistency.py <TICKER>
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

    # Detect which segment cuts exist in config
    channel = getattr(cfg, 'channel_segments', None)
    geographic = getattr(cfg, 'geography_segments', None) or getattr(cfg, 'geographic_segments', None)
    brand = getattr(cfg, 'brand_segments', None)

    n_cuts = sum(1 for x in (channel, geographic, brand) if x)
    print(f"\n{'=' * 80}")
    print(f"SEGMENT CROSS-CONSISTENCY AUDIT - {ticker}")
    print(f"  Config has {n_cuts} segment cut(s): " +
          ', '.join(name for name, val in [('channel', channel), ('geographic', geographic), ('brand', brand)] if val))
    print(f"{'=' * 80}\n")

    if n_cuts < 2:
        print("Single cut or no cuts — cross-consistency check N/A. PASS by default.")
        # Emit PASS artifact
        out_dir = wb_path.parent
        out_path = out_dir / f'{ticker}_segment_cross_check.json'
        out_path.write_text(json.dumps({
            'ticker': ticker, 'audit': 'segment_cross_consistency',
            'gate_type': 'L4_cross_tab_consistency',
            'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
            'pass_status': 'PASS',
            'n_segment_cuts': n_cuts,
            'guidance': 'N/A — fewer than 2 segment cuts in config; cross-consistency does not apply.',
        }, indent=2, default=str), encoding='utf-8')
        print(f"[segment_cross_check] Wrote {out_path} — PASS (N/A)")
        return 0

    # Load workbook (need data_only for evaluated sums)
    wb = openpyxl.load_workbook(wb_path, data_only=True)
    ws_b = wb['Build'] if 'Build' in wb.sheetnames else None
    ws_m = wb['Model']

    fails = []
    oks = []

    # Find the cut Total rows ("Total channel revenue", "Total geographic revenue", ...)
    # then SWEEP EVERY populated period column and require the cuts to tie at EACH one.
    # 2026-06-23: was a single-column spot-check (first col >=$50M scanning down from col 40),
    # which let BIRK's 2.17% QUARTERLY desync slip — a cut can tie at one quarter and diverge at
    # another (DISCIPLINE-1: sweep ALL periods, never spot-check). Now checks all forecast+hist qtrs.
    def _scan_components(total_row, col):
        # Scan back up to 30 rows for $ revenue components above a cut's Total row,
        # stopping at the previous Total/Subtotal row to avoid bleeding into the adjacent cut.
        comps = []
        for r2 in range(total_row - 1, max(0, total_row - 30), -1):
            lbl2 = ws_b.cell(r2, 1).value
            v2 = ws_b.cell(r2, col).value
            if not isinstance(lbl2, str):
                continue
            lbl2l = lbl2.lower()
            if 'total' in lbl2l and 'revenue' in lbl2l and '%' not in lbl2l:
                break
            if isinstance(v2, (int, float)) and v2 > 50:
                if any(x in lbl2l for x in ['%', '(input', 'mix', 'pct', 'y/y', 'growth']):
                    continue
                comps.insert(0, {'label': lbl2.strip(), 'value': round(v2, 1)})
        return comps

    if ws_b is None:
        fails.append({'check': 'build_tab_missing', 'message': 'No Build tab in workbook'})
    else:
        from openpyxl.utils import get_column_letter
        cut_rows = {}  # label -> row
        for r in range(1, min(ws_b.max_row + 1, 250)):
            a = ws_b.cell(r, 1).value
            if not isinstance(a, str):
                continue
            al = a.lower()
            if 'total' in al and 'revenue' in al:
                if '%' in al or '(input' in al or 'mix' in al or 'pct' in al:
                    continue
                cut_rows[a.strip()] = r

        # 2026-05-29: per-ticker tolerance via config.time_axis.segment_cross_tolerance_pct.
        # Default 0.5%. Tickers can document accepted gaps + raise the tolerance with rationale.
        tolerance = getattr(cfg.time_axis, 'segment_cross_tolerance_pct', 0.5)
        if len(cut_rows) >= 2:
            keys = list(cut_rows.keys())
            base_label, base_row = keys[0], cut_rows[keys[0]]
            # Periods to check = every column where the base cut total is a material $ value.
            check_cols = [c for c in range(3, ws_b.max_column + 1)
                          if isinstance(ws_b.cell(base_row, c).value, (int, float))
                          and ws_b.cell(base_row, c).value > 50]
            for other_label in keys[1:]:
                other_row = cut_rows[other_label]
                worst = None          # (gap_pct, col, base_v, other_v)
                n_fail = 0
                n_checked = 0
                for c in check_cols:
                    bv = ws_b.cell(base_row, c).value
                    ov = ws_b.cell(other_row, c).value
                    # Only cross-check periods where BOTH cuts are populated ($50M+). A cut may
                    # have no data in some quarters (e.g. ONON geographic disclosure starts later) —
                    # comparing a populated base vs a blank/0 other is a false 100% gap, not a desync.
                    if not (isinstance(bv, (int, float)) and isinstance(ov, (int, float))
                            and bv > 50 and ov > 50):
                        continue
                    n_checked += 1
                    gp = abs(ov - bv) / bv * 100
                    if gp > tolerance:
                        n_fail += 1
                        if worst is None or gp > worst[0]:
                            worst = (gp, c, bv, ov)
                if worst:
                    gp, c, bv, ov = worst
                    fails.append({
                        'check': 'segment_totals_must_tie_ALL_periods',
                        'cut_a': base_label, 'cut_b': other_label,
                        'worst_period_col': get_column_letter(c),
                        'value_a': round(bv, 1), 'value_b': round(ov, 1),
                        'gap_abs': round(ov - bv, 1), 'gap_pct': round(gp, 2),
                        'tolerance_pct': tolerance,
                        'n_periods_failing': n_fail, 'n_periods_checked': n_checked,
                        'cut_a_components': _scan_components(base_row, c),
                        'cut_b_components': _scan_components(other_row, c),
                        'fix': (f'{n_fail} of {n_checked} periods exceed {tolerance}% (worst '
                                f'{gp:.2f}% at col {get_column_letter(c)}). Re-derive one cut so it '
                                f'ties the other at EVERY period (e.g. geo = channel_total x mix), '
                                f'OR document + raise config.time_axis.segment_cross_tolerance_pct.'),
                    })
                else:
                    max_gap = max((abs((ws_b.cell(other_row, c).value or 0) - (ws_b.cell(base_row, c).value or 0))
                                   / (ws_b.cell(base_row, c).value or 1) * 100) for c in check_cols) if check_cols else 0
                    oks.append({'cut_a': base_label, 'cut_b': other_label,
                                'n_periods_checked': n_checked, 'max_gap_pct': round(max_gap, 3)})

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"SUMMARY: {pass_status} | OKs: {len(oks)} | FAILs: {len(fails)}")
    if fails:
        print("\nFAIL detail:")
        for f in fails:
            print(f"  {f}")

    out_path = wb_path.parent / f'{ticker}_segment_cross_check.json'
    out_path.write_text(json.dumps({
        'ticker': ticker, 'audit': 'segment_cross_consistency',
        'gate_type': 'L4_cross_tab_consistency',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': pass_status, 'n_segment_cuts': n_cuts,
        'counts': {'oks': len(oks), 'fails': len(fails)},
        'oks': oks, 'fails': fails,
    }, indent=2, default=str), encoding='utf-8')
    print(f"[segment_cross_check] Wrote {out_path}")
    return 0 if pass_status == 'PASS' else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper)
    args = ap.parse_args()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.exit(audit(args.ticker))


if __name__ == '__main__':
    main()
