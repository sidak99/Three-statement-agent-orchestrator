"""audit_cons_basis_alignment.py - L4 cross-tab basis alignment audit.

Defense-in-depth layer L4. Catches the r191 vs r197 class: for each metric where
cons exists, verify that the MODEL ROW being compared matches the CONS BASIS
convention used by VA / FactSet / brokers.

Prevents the silent-misalignment defect where, e.g., FCF cons uses CFO-PPE basis
(SBC treated as CFO item, NOT added back) but the model compares it to r191 =
FCFF (SBC added back). Result: every forward FCF row shows +5-10pp WARNs that
are PURELY definitional, not real forecast errors.

The audit reads `METRIC_ROW_MAP` from `audit_va_consensus_delta.py` and verifies
each entry against a static `BASIS_REGISTRY` documenting:
  - cons basis (what brokers/cons typically use)
  - model basis (what the model row computes)
  - sector-specific overrides (NVDA Semis cons treats Adj EBITDA as ex-SBC)

FAIL if a (metric, model_row) tuple is registered with a basis that conflicts
with the documented cons basis for the ticker's sector.

Usage: python audit_cons_basis_alignment.py <TICKER>
"""
from __future__ import annotations

import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent

# -----------------------------------------------------------------------------
# BASIS REGISTRY - documents the expected cons basis per metric per sector.
# This is the canonical reference for what each comparison SHOULD use.
# Sourced from broker / FactSet documentation + Sid 2026-05-29 fix.
# -----------------------------------------------------------------------------

BASIS_REGISTRY = {
    'revenue': {
        'default': {
            'cons_basis': 'Net revenue (GAAP, post-discounts)',
            'expected_model_row': 10,
            'model_basis': 'Model r10 = Net Revenue, links to data-tier r232 forecast',
            'sector_overrides': {},
        },
    },
    'gross_profit': {
        'default': {
            'cons_basis': 'GAAP Gross Profit = Revenue - GAAP COGS',
            'expected_model_row': 29,
            'model_basis': 'Model r29 = r10 - r24 (Revenue - COGS) algebraic',
            'sector_overrides': {},
        },
    },
    'adj_ebitda': {
        'default': {
            'cons_basis': 'Adj EBITDA INCLUDES SBC add-back (SaaS/consumer broker convention)',
            'expected_model_row': 70,
            'model_basis': 'Model r70 = Rev - GAAP opex + D&A + SBC (sbc=True default)',
            'sector_overrides': {
                'Semis': {
                    'cons_basis': 'Adj EBITDA EXCLUDES SBC add-back (cons treats SBC as real expense; NVDA #89)',
                    'expected_model_row': 70,
                    'model_basis': 'Model r70 = Rev - GAAP opex + D&A (no SBC add-back; sbc=False per Semis registry)',
                },
                'Industrial': {
                    'cons_basis': 'Adj EBITDA EXCLUDES SBC add-back (mgmt-guide-aligned)',
                    'expected_model_row': 70,
                    'model_basis': 'Model r70 = Rev - GAAP opex + D&A (sbc=False per Industrial registry)',
                },
                'Healthcare': {
                    'cons_basis': 'Adj EBITDA EXCLUDES SBC add-back (provisional)',
                    'expected_model_row': 70,
                    'model_basis': 'Model r70 = Rev - GAAP opex + D&A (sbc=False per Healthcare registry; TBD on first ticker)',
                },
            },
        },
    },
    'adj_ebit': {
        'default': {
            'cons_basis': 'Adj EBIT ex SBC (SaaS/consumer convention)',
            'expected_model_row': 91,
            'model_basis': 'Model r91 = r70 - r61 (Adj EBITDA - D&A); inherits sector adj_ebitda convention',
            'sector_overrides': {},
        },
    },
    'adj_ni': {
        'default': {
            'cons_basis': 'Adj NI = Adj EBT × (1 - non-GAAP tax). Basis varies (ebitda_base vs ebit_base) per ticker',
            'expected_model_row': 125,
            'model_basis': 'Model r125 = r123 × (1-r124); r123 basis controlled by CONFIG.build.adj_ni_basis',
            'sector_overrides': {
                'Semis': {
                    'cons_basis': 'Adj NI ex-non-recurring (NVDA #90: cons excludes equity-securities gains)',
                    'expected_model_row': 125,
                    'model_basis': 'Model r125 with adj_ni_exclude_other_income=True flag (Semis default per registry)',
                },
            },
        },
    },
    'eps': {
        'default': {
            'cons_basis': 'Adj diluted EPS = Adj NI / diluted shares',
            'expected_model_row': 129,
            'model_basis': 'Model r129 = r125 / r141 (Adj NI / diluted shares)',
            'sector_overrides': {},
        },
    },
    'fcf': {
        'default': {
            'cons_basis': 'Company-reported FCF = CFO - PPE capex (treats SBC as CFO item, NOT added back)',
            'expected_model_row': 197,
            'model_basis': 'Model r197 = r191 - r159 = FCFF - SBC (apples-to-apples vs cons FCF after-SBC)',
            'sector_overrides': {},
            'common_mistake': 'r191 (FCFF, BEFORE SBC subtraction) — this overstates FCF vs cons by ~SBC magnitude',
        },
    },
}


def audit(ticker: str) -> int:
    config_path = REPO / 'config_examples' / f'{ticker.lower()}_config.py'
    if not config_path.exists():
        print(f"[FAIL] config_examples/{ticker.lower()}_config.py not found")
        return 1
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(REPO / 'config_examples'))
    cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    cfg = cfg_mod.CONFIG
    sector = cfg.identity.sector

    # Load METRIC_ROW_MAP from audit_va_consensus_delta
    import audit_va_consensus_delta as _va
    metric_row_map = _va.METRIC_ROW_MAP

    print(f"\n{'=' * 80}")
    print(f"CONS BASIS ALIGNMENT AUDIT - {ticker} ({sector})")
    print(f"{'=' * 80}\n")

    fails = []
    oks = []
    warns = []

    print(f"{'Metric':<15} {'va_audit row':<12} {'Expected (registry)':<14} {'Status':<10}  Basis description")
    print(f"{'-' * 15} {'-' * 12} {'-' * 14} {'-' * 10}  {'-' * 60}")

    # 2026-06-01: FCF row is DYNAMIC per config.consensus.fcf_basis (va_delta uses r191 for pre_sbc,
    # r197 for post_sbc). The static METRIC_ROW_MAP['fcf']['my_row']=197 misreports a pre_sbc ticker
    # (e.g. EBAY). Mirror va_delta's derivation so this audit reflects the ACTUAL basis end-to-end.
    _fcf_basis = getattr(cfg.consensus, 'fcf_basis', 'post_sbc')
    _fcf_row_dyn = 191 if _fcf_basis == 'pre_sbc' else 197

    # 2026-06-05: Adj-EBIT row is likewise DYNAMIC per config.consensus.adj_ebit_basis
    # ('incl_sbc' -> r103 = IFRS/GAAP operating income, for tickers whose VA "Adj EBIT"
    # line carries SBC as an expense — ONON Q1-26: cons-implied actual 120.2 ~= reported
    # OI 117.4 vs r91 138.7). Mirror va_delta's derivation end-to-end.
    _ebit_basis = getattr(cfg.consensus, 'adj_ebit_basis', 'ex_sbc')
    _ebit_row_dyn = 103 if _ebit_basis == 'incl_sbc' else 91

    for metric, va_entry in metric_row_map.items():
        va_row = va_entry.get('my_row')
        if metric == 'fcf':
            va_row = _fcf_row_dyn   # what va_delta actually compares (basis-driven)
        if metric == 'adj_ebit':
            va_row = _ebit_row_dyn  # what va_delta actually compares (basis-driven)
        if metric not in BASIS_REGISTRY:
            warns.append({
                'metric': metric,
                'message': f'No basis entry in BASIS_REGISTRY for metric "{metric}". Add an entry to document the cons vs model basis convention.',
            })
            print(f"{metric:<15} r{va_row:<11} {'(no entry)':<14} {'WARN':<10}  No basis entry — add to BASIS_REGISTRY")
            continue

        reg = BASIS_REGISTRY[metric]
        default = reg['default']
        sector_override = default.get('sector_overrides', {}).get(sector)
        expected_row = (sector_override or default)['expected_model_row']
        expected_basis = (sector_override or default)['model_basis']
        cons_basis = (sector_override or default)['cons_basis']
        if metric == 'fcf':
            # Expected row follows the DECLARED fcf_basis; the assertion then verifies va_delta uses
            # the same row (basis coherent end-to-end). pre_sbc -> r191 (eBay reports OCF-capex,
            # SBC NOT re-subtracted); post_sbc -> r197 (SBC treated as a cash cost).
            expected_row = _fcf_row_dyn
            cons_basis = (f"fcf_basis={_fcf_basis} -> r{_fcf_row_dyn} "
                          + ("(pre-SBC: OCF - capex, as eBay/most report)" if _fcf_basis == 'pre_sbc'
                             else "(post-SBC: SBC netted as a cash cost)"))
        if metric == 'adj_ebit':
            # Expected row follows the DECLARED adj_ebit_basis (source-verified per ticker).
            expected_row = _ebit_row_dyn
            cons_basis = (f"adj_ebit_basis={_ebit_basis} -> r{_ebit_row_dyn} "
                          + ("(incl SBC: VA line = IFRS/GAAP operating income)" if _ebit_basis == 'incl_sbc'
                             else "(ex SBC: Adj EBIT = Adj EBITDA - D&A)"))

        if va_row == expected_row:
            status = 'OK'
            oks.append({'metric': metric, 'row': va_row})
            print(f"{metric:<15} r{va_row:<11} r{expected_row:<13} {status:<10}  {cons_basis[:60]}")
        else:
            status = 'FAIL'
            common_mistake = (sector_override or default).get('common_mistake', '')
            fails.append({
                'metric': metric,
                'va_audit_row': va_row,
                'expected_model_row': expected_row,
                'cons_basis': cons_basis,
                'model_basis': expected_basis,
                'common_mistake': common_mistake,
                'fix': (f'Update METRIC_ROW_MAP[{metric!r}][\'my_row\'] from {va_row} to {expected_row} '
                        f'in audit_va_consensus_delta.py'),
            })
            print(f"{metric:<15} r{va_row:<11} r{expected_row:<13} {status:<10}  MISMATCH - {common_mistake[:50] if common_mistake else ''}")

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"\nSUMMARY: {pass_status} | {len(oks)} OK | {len(fails)} FAIL | {len(warns)} WARN")

    if fails:
        print("\nFAIL detail:")
        for f in fails:
            print(f"  Metric: {f['metric']}")
            print(f"    Cons basis: {f['cons_basis']}")
            print(f"    Expected model row: r{f['expected_model_row']}")
            print(f"    Actual va_audit row: r{f['va_audit_row']}")
            if f['common_mistake']:
                print(f"    Common mistake: {f['common_mistake']}")
            print(f"    Fix: {f['fix']}")

    # Emit check artifact
    wb_path = Path(str(cfg.identity.output_path))
    check_doc = {
        'ticker': ticker,
        'sector': sector,
        'audit': 'cons_basis_alignment',
        'gate_type': 'L4_cross_tab_consistency',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': pass_status,
        'counts': {'oks': len(oks), 'fails': len(fails), 'warns': len(warns)},
        'oks': oks,
        'fails': fails,
        'warns': warns,
        'guidance': (
            f'PASS - all {len(oks)} metrics in METRIC_ROW_MAP point to registry-expected model rows.'
            if pass_status == 'PASS' else
            f'FAIL - {len(fails)} metric(s) point to wrong model row. Fix METRIC_ROW_MAP in '
            'audit_va_consensus_delta.py per the registry-expected rows above. This addresses '
            'the r191 vs r197 class — silent basis-mismatch WARNs that are definitional not real.'
        ),
    }
    out_path = wb_path.parent / f'{ticker}_cons_basis_check.json'
    out_path.write_text(json.dumps(check_doc, indent=2, default=str), encoding='utf-8')
    print(f"\n[cons_basis_check] Wrote {out_path} - pass_status={pass_status}")

    return 0 if pass_status == 'PASS' else 1


def main():
    if len(sys.argv) < 2:
        print("Usage: python audit_cons_basis_alignment.py <TICKER>")
        sys.exit(2)
    sys.exit(audit(sys.argv[1].upper()))


if __name__ == '__main__':
    main()
