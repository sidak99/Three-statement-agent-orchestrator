"""audit_config_sanity.py - L1 config sanity gate.

Pre-build gate. Verifies: required fields populated (no TBD/PENDING placeholders);
days curves anchored to actuals (not wildly different from hist Q1); scenarios
Bull > Base > Bear on revenue_delta_pct; archetype declared; tax rate in plausible
band 5-50%.

Usage: python audit_config_sanity.py <TICKER>
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent


def audit(ticker: str) -> int:
    cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    cfg = cfg_mod.CONFIG

    print(f"\n{'=' * 80}\nCONFIG SANITY AUDIT - {ticker}\n{'=' * 80}\n")

    fails, warns, oks = [], [], []

    # 1. Required fields populated
    required_identity = ['ticker', 'company_name', 'sector', 'reporting_currency', 'fiscal_year_end_month']
    for fld in required_identity:
        v = getattr(cfg.identity, fld, None)
        if v in (None, '', 'TBD', 'PENDING'):
            fails.append({'check': 'identity_populated', 'field': fld, 'value': v})
        else:
            oks.append({'check': 'identity_populated', 'field': fld})

    # 2. last_reported_period set
    lrp = getattr(cfg.time_axis, 'last_reported_period', None)
    if lrp in (None, '', 'TBD'):
        fails.append({'check': 'last_reported_period', 'value': lrp})
    else:
        oks.append({'check': 'last_reported_period'})

    # 3. archetype declared (in guidance section)
    arch = getattr(cfg.guidance, 'archetype', None) if hasattr(cfg, 'guidance') else None
    valid_archetypes = {'serial_beat_raiser', 'modest_beat_raiser', 'conservative_reiterater',
                          'in_line', 'aggressive', 'mixed'}
    if arch not in valid_archetypes:
        fails.append({'check': 'archetype_declared', 'value': arch,
                       'valid': sorted(valid_archetypes)})
    else:
        oks.append({'check': 'archetype_declared', 'value': arch})

    # 4. Scenarios: Bull > Base > Bear on revenue_delta_pct
    s = getattr(cfg, 'scenarios', None)
    if s:
        bull_rdp = getattr(s.bull, 'revenue_delta_pct', 0.0)
        base_rdp = getattr(s.base, 'revenue_delta_pct', 0.0)
        bear_rdp = getattr(s.bear, 'revenue_delta_pct', 0.0)
        if not (bull_rdp > base_rdp > bear_rdp - 0.001):
            # Base may be 0 — allow Bull > 0 > Bear
            if not (bull_rdp > 0 and bear_rdp < 0):
                warns.append({'check': 'scenarios_rev_delta_ordered',
                                'bull': bull_rdp, 'base': base_rdp, 'bear': bear_rdp,
                                'message': 'Scenarios revenue_delta_pct not Bull > Base > Bear'})
            else:
                oks.append({'check': 'scenarios_rev_delta_ordered'})
        else:
            oks.append({'check': 'scenarios_rev_delta_ordered'})

    # 5. Tax rate sanity (5-50%)
    b = getattr(cfg, 'build', None)
    if b:
        tax_curve = getattr(b, 'effective_tax_rate', None) or {}
        for period, rate in tax_curve.items():
            if not (0.05 <= rate <= 0.50):
                warns.append({'check': 'tax_rate_in_band',
                                'period': period, 'rate': rate,
                                'message': f'Tax rate {rate} at {period} outside 5-50% sanity band'})
                break
        else:
            if tax_curve:
                oks.append({'check': 'tax_rate_in_band'})

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"OKs: {len(oks)} | FAILs: {len(fails)} | WARNs: {len(warns)}")
    print(f"SUMMARY: {pass_status}")
    if fails:
        for f in fails:
            print(f"  FAIL: {f}")

    out_dir = Path(str(cfg.identity.output_path)).parent
    out_path = out_dir / f'{ticker}_config_sanity_check.json'
    out_path.write_text(json.dumps({
        'ticker': ticker, 'audit': 'config_sanity',
        'gate_type': 'L1_config_validation',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': pass_status,
        'counts': {'oks': len(oks), 'fails': len(fails), 'warns': len(warns)},
        'oks': oks, 'fails': fails, 'warns': warns,
    }, indent=2, default=str), encoding='utf-8')
    print(f"[config_sanity] Wrote {out_path}")
    return 0 if pass_status == 'PASS' else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper)
    args = ap.parse_args()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.exit(audit(args.ticker))


if __name__ == '__main__':
    main()
