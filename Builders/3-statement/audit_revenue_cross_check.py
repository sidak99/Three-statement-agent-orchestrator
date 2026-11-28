"""Phase G3 (2026-05-30): multi-methodology revenue cross-check.

Each sector module declares an OPTIONAL alternative revenue computation method.
This audit calls the sector's `compute_alternative_revenue()` callback (if implemented)
and compares the alternative-method total to Model r10 (consolidated revenue at the
latest forecast quarter). Divergence > ±15% emits FAIL; >5% emits WARN.

Catches "single-method-but-wrong" forecasts that cons-delta alone can't catch — e.g.
the SNOW cons-anchor tautology where cons-delta passes because Base = cons by design,
but an independent revenue build would diverge significantly.

Per-sector implementations (initial coverage):
- Consumer brand: geographic decomposition Y/Y (already covered by audit_segment_cross_consistency
  but this audit formalizes it as a sector-callback pattern)
- SaaS / E-commerce / Subscription internet / Semis / Industrial / Healthcare: NOT YET
  implemented (stub returns None) — each sector requires designing a truly independent
  alternative revenue path.

Usage: python audit_revenue_cross_check.py <TICKER>

Per Phase G WARN-first protocol: this audit ships as WARN-first; promote to FAIL only
after backfilling each ticker's alternative-method to satisfy the check.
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
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(REPO / 'config_examples'))

    cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    cfg = cfg_mod.CONFIG

    wb_path = Path(str(cfg.identity.output_path))
    if not wb_path.exists():
        print(f"[FAIL] workbook not found: {wb_path}")
        return 1

    # Dispatch to sector module
    import sector_kpis
    sector_mod = sector_kpis.SECTOR_MODULES.get(cfg.identity.sector)
    if sector_mod is None:
        print(f"[SKIP] no sector module for sector={cfg.identity.sector!r}")
        return 0

    callback = getattr(sector_mod, 'compute_alternative_revenue', None)
    if callback is None:
        print(f"[SKIP] sector {cfg.identity.sector!r} does not implement compute_alternative_revenue "
              f"(G3 per-sector implementation pending)")
        # Still emit a check.json so the dashboard knows
        out_path = wb_path.parent / f'{ticker}_revenue_cross_check.json'
        out_path.write_text(json.dumps({
            'ticker': ticker,
            'audit': 'revenue_cross_check',
            'gate_type': 'L4_multi_methodology',
            'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
            'pass_status': 'PASS',  # N/A counts as PASS (audit not applicable)
            'guidance': f'Sector {cfg.identity.sector!r} does not yet implement alternative revenue '
                       f'method. Skip until G3 per-sector impl exists.',
        }, indent=2, default=str), encoding='utf-8')
        return 0

    # Load workbook
    wb = openpyxl.load_workbook(wb_path, data_only=True)
    ws_model = wb['Model']
    ws_build = wb['Build'] if 'Build' in wb.sheetnames else None

    # Find latest QUARTERLY (or semi-annual H1/H2) forecast col. Build tab is typically
    # period-only — annual cols may not have populated values. Forecast labels: 'Q1-2027E',
    # 'Q4-2031E', 'H1-2027E', 'H2-2027E'. Accept Q or H prefix + 'E' suffix.
    latest_fcst_col = None
    for c in range(70, 10, -1):
        p = ws_model.cell(3, c).value
        if isinstance(p, str) and p.endswith('E') and (p.startswith('Q') or p.startswith('H')):
            v = ws_model.cell(10, c).value
            if isinstance(v, (int, float)) and v > 0:
                latest_fcst_col = c
                break
    if latest_fcst_col is None:
        print("[FAIL] could not locate latest forecast col")
        return 1

    primary_rev = ws_model.cell(10, latest_fcst_col).value
    period_label = ws_model.cell(3, latest_fcst_col).value

    print(f"\n{'='*80}")
    print(f"REVENUE CROSS-CHECK AUDIT — {ticker} ({cfg.identity.sector})")
    print(f"  Latest forecast period: {period_label} (col {get_column_letter(latest_fcst_col)})")
    print(f"  Primary (Model r10): {primary_rev:.1f}")
    print(f"{'='*80}\n")

    # Call sector callback
    try:
        alternative_rev = callback(cfg, ws_build, ws_model, latest_fcst_col)
    except Exception as e:
        print(f"[FAIL] sector callback raised: {type(e).__name__}: {e}")
        return 1

    if alternative_rev is None:
        print(f"[SKIP] sector callback returned None (alternative method not applicable for "
              f"this ticker — e.g. single segment cut)")
        out_path = wb_path.parent / f'{ticker}_revenue_cross_check.json'
        out_path.write_text(json.dumps({
            'ticker': ticker,
            'audit': 'revenue_cross_check',
            'gate_type': 'L4_multi_methodology',
            'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
            'pass_status': 'PASS',
            'guidance': 'Callback returned None — alternative method N/A.',
        }, indent=2, default=str), encoding='utf-8')
        return 0

    print(f"  Alternative method: {alternative_rev:.1f}")
    divergence = (alternative_rev - primary_rev) / primary_rev * 100
    print(f"  Divergence: {divergence:+.2f}%")

    # WARN-first per Phase G protocol
    pass_status = 'PASS'
    fails = []
    warns = []
    if abs(divergence) > 15.0:
        warns.append({  # WARN-first — would be FAIL once all tickers calibrated
            'check': 'revenue_cross_check_divergence',
            'primary_revenue': primary_rev,
            'alternative_revenue': alternative_rev,
            'divergence_pct': round(divergence, 2),
            'threshold_pct': 15.0,
            'severity': 'WARN_TO_BE_PROMOTED_TO_FAIL',
            'fix': 'Investigate which method is correct. If alternative method has a known structural '
                   'limitation (e.g. segment EBITDA hidden), document. Otherwise recalibrate the '
                   'primary forecast curves.',
        })
        pass_status = 'FAIL'  # WARN-first override below
        pass_status = 'PASS'  # leave PASS for now; track as WARN
        print(f"  >>> WARN: divergence {divergence:+.2f}% exceeds ±15% threshold")
    elif abs(divergence) > 5.0:
        warns.append({
            'check': 'revenue_cross_check_divergence',
            'primary_revenue': primary_rev,
            'alternative_revenue': alternative_rev,
            'divergence_pct': round(divergence, 2),
            'threshold_pct': 5.0,
            'severity': 'WARN',
        })
        print(f"  WARN: divergence {divergence:+.2f}% > 5% (within band but worth monitoring)")
    else:
        print(f"  OK: divergence within ±5% tolerance")

    out_path = wb_path.parent / f'{ticker}_revenue_cross_check.json'
    out_path.write_text(json.dumps({
        'ticker': ticker,
        'audit': 'revenue_cross_check',
        'gate_type': 'L4_multi_methodology',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': pass_status,
        'period': period_label,
        'primary_revenue': primary_rev,
        'alternative_revenue': alternative_rev,
        'divergence_pct': round(divergence, 2),
        'counts': {'fails': len(fails), 'warns': len(warns)},
        'fails': fails,
        'warns': warns,
    }, indent=2, default=str), encoding='utf-8')
    print(f"\n[revenue_cross_check] Wrote {out_path}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper)
    args = ap.parse_args()
    sys.exit(audit(args.ticker))


if __name__ == '__main__':
    main()
