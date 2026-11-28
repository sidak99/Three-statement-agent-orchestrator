"""audit_config_comment_drift.py - L1 config comment vs behavior drift.

Catches dead-parameter / mis-documented-comment class. Example: NVDA config has
`sbc_dilution_per_qtr=2.5` with comment claiming it drives SBC dilution, but the
actual wire function uses `Build!sbc_pct × rev / price` formula path — the 2.5
literal is a dead fallback, never used.

v1 strategy:
  - Parse config_examples/<ticker>_config.py for field=value assignments
  - For each named field with a numeric/literal value, grep sector_kpis/ for usage
  - FLAG fields with values that are NOT referenced by any wire function or build
    script (= dead config). Skip dataclass-defined defaults.

Usage: python audit_config_comment_drift.py <TICKER>
"""
from __future__ import annotations

import argparse
import importlib
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent

# Fields known to be display-only or dead-fallback that should be DOCUMENTED.
# (Pre-populated; analyst can add more.)
KNOWN_DEAD_OR_DISPLAY_ONLY = {
    'sbc_dilution_per_qtr': 'Dead fallback when Build has sbc_pct row (live formula = Build!sbc_pct × rev / price)',
    'fcf_margin': 'Display-only Build row (computed = (r310+r311+r314)/r10); not a forecast driver',
}


def _grep_usage(field_name: str) -> int:
    """Count how many times field_name appears in sector_kpis/ + build_3statement_model.py."""
    targets = list((REPO / 'sector_kpis').glob('*.py'))
    targets.append(REPO / 'build_3statement_model.py')
    n = 0
    pat = re.compile(rf"\b{re.escape(field_name)}\b")
    for t in targets:
        try:
            text = t.read_text(encoding='utf-8', errors='replace')
            n += len(pat.findall(text))
        except Exception:
            pass
    return n


def audit(ticker: str) -> int:
    config_path = REPO / 'config_examples' / f'{ticker.lower()}_config.py'
    if not config_path.exists():
        print(f"[FAIL] config not found: {config_path}")
        return 1
    text = config_path.read_text(encoding='utf-8', errors='replace')

    # Find field=literal assignments in the config (e.g. `sbc_dilution_per_qtr=2.5`)
    # Patterns: name=N.NN (numeric literal)
    field_re = re.compile(r"^\s+(\w+)\s*=\s*([-+]?\d+\.?\d*)\s*,?\s*(?:#.*)?$", re.MULTILINE)
    candidates = []
    for m in field_re.finditer(text):
        field_name = m.group(1)
        value = m.group(2)
        # Skip iteration vars + loop counters
        if field_name.startswith('_') or len(field_name) < 5:
            continue
        candidates.append((field_name, value, m.start()))

    print(f"\n{'=' * 80}")
    print(f"CONFIG COMMENT DRIFT AUDIT - {ticker}")
    print(f"  Config: {config_path.name}")
    print(f"  Candidate fields (literal assignments): {len(candidates)}")
    print(f"{'=' * 80}\n")

    fails = []
    warns = []
    oks = 0

    seen = set()
    for field_name, value, _pos in candidates:
        if field_name in seen:
            continue
        seen.add(field_name)
        # Check known dead-or-display-only list first
        if field_name in KNOWN_DEAD_OR_DISPLAY_ONLY:
            note = KNOWN_DEAD_OR_DISPLAY_ONLY[field_name]
            warns.append({
                'field': field_name, 'value': value,
                'message': f'{field_name}={value} is known DEAD or DISPLAY-ONLY: {note}',
                'fix': 'Add explicit comment in config noting parameter is unused/display-only',
            })
            continue
        # Grep usage
        n_refs = _grep_usage(field_name)
        if n_refs == 0:
            warns.append({
                'field': field_name, 'value': value,
                'n_refs_in_wire_or_build': 0,
                'message': f'{field_name}={value} has 0 references in sector_kpis/ or build_3statement_model.py',
                'fix': 'Either delete the field OR document it is config-internal (e.g. used only in docstring/scenarios)',
            })
        else:
            oks += 1

    pass_status = 'PASS' if not fails else 'FAIL'
    any_warn = len(warns) > 0
    print(f"Active fields (used in wire/build): {oks}")
    print(f"Possibly-dead fields: {len(warns)}")
    print(f"\nSUMMARY: {pass_status} | OKs: {oks} | FAILs: {len(fails)} | WARNs: {len(warns)}")

    if warns:
        print("\nWARN detail (first 10):")
        for w in warns[:10]:
            print(f"  - {w['message']}")

    # Emit
    config_mod = importlib.import_module(f'{ticker.lower()}_config')
    out_dir = Path(str(config_mod.CONFIG.identity.output_path)).parent
    check_doc = {
        'ticker': ticker, 'audit': 'config_comment_drift',
        'gate_type': 'L1_config_validation',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': pass_status, 'any_warn': any_warn,
        'counts': {'oks': oks, 'fails': len(fails), 'warns': len(warns)},
        'warns': warns,
    }
    out_path = out_dir / f'{ticker}_config_comment_drift_check.json'
    out_path.write_text(json.dumps(check_doc, indent=2, default=str), encoding='utf-8')
    print(f"\n[config_comment_drift] Wrote {out_path}")
    return 0 if pass_status == 'PASS' else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper)
    args = ap.parse_args()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.exit(audit(args.ticker))


if __name__ == '__main__':
    main()
