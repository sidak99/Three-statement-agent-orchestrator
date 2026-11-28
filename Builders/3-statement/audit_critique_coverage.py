"""audit_critique_coverage.py — G12d: the critique must ADDRESS the complete audit suite.

The problem this closes (UTZ 2026-06-11): two adversarial critiques on the SAME model scored
0.90 then 0.65 — the only difference was WHICH audits each agent chose to run. The first ran a
subset and missed real defects (missing methodology sections, stale CP sign-offs, wrong EPS
decomposition); the second ran archetype_compliance / cp_signoffs / cons_divergence_evidence /
fcf_bridge and caught them. Leaving audit-DISCOVERY to agent discretion is non-deterministic — the
exact failure mode feedback_no_fatigue_excuse says to replace with a mechanical gate.

The fix is two-part:
  (1) audit_critique_prep.py now captures the COMPLETE validate_ticker AUDIT_SCRIPTS pipeline
      (parsed live so it can't drift) + an EXTENDED list, and writes a manifest of every audit's
      FAIL/WARN count to <TICKER>_critique_audit_manifest.json. The agent grades a handed list.
  (2) THIS gate verifies the saved critique file actually ADDRESSED every audit that produced a
      FAIL (or crashed). A critique that didn't mention a FAIL-producing audit by name did not
      grade it → coverage FAIL → validate_ticker G12d blocks. Discovery is mechanical; the agent's
      job is judgment on a complete, pre-built list.

Usage:
    python audit_critique_coverage.py <TICKER> [--critique-file <path>]
Emits Finance/<TICKER>/Models/<TICKER>_critique_coverage.json ; exit 1 on FAIL.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

BUILDER = Path(__file__).resolve().parent
FINANCE_DIR = BUILDER.parent.parent / 'Finance'
CRIT_DIR = BUILDER / 'critiques'


def _stem(script: str) -> str:
    """audit_cp_signoffs.py -> cp_signoffs ; assumption_sanity_check_generic.py -> sanity_check_generic"""
    s = script
    if s.endswith('.py'):
        s = s[:-3]
    for pre in ('audit_', 'assumption_'):
        if s.startswith(pre):
            s = s[len(pre):]
    return s


def _referenced(stem: str, text_lower: str, full_script: str) -> bool:
    """Is this audit named in the critique? Match the full script name OR the stem with flexible
    word separators (cp_signoffs -> 'cp signoffs' / 'cp-signoffs' / 'cp_signoffs')."""
    if full_script.lower() in text_lower or full_script[:-3].lower() in text_lower:
        return True
    # build a flexible regex from the stem
    parts = [re.escape(p) for p in stem.split('_') if p]
    if not parts:
        return False
    patt = r'[_ \-]*'.join(parts)
    return re.search(patt, text_lower) is not None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker')
    ap.add_argument('--critique-file', default=None)
    args = ap.parse_args()
    T = args.ticker.upper()

    manifest_path = FINANCE_DIR / T / 'Models' / f'{T}_critique_audit_manifest.json'
    out_path = FINANCE_DIR / T / 'Models' / f'{T}_critique_coverage.json'

    print('=' * 80)
    print(f'CRITIQUE COVERAGE GATE (G12d) — {T}')
    print('=' * 80)

    if not manifest_path.exists():
        # No manifest = audit_critique_prep was not run before the critique (e.g. a ticker validated
        # before this gate shipped, 2026-06-11). Treat as ADVISORY-SKIP, NOT a block — blocking would
        # red-screen the whole previously-validated fleet on re-validation. Coverage is enforced
        # whenever the prep workflow IS used (the build_ticker skill mandates it for new tickers); a
        # missing manifest just means coverage wasn't checked, not that a defect exists.
        res = {'ticker': T, 'pass_status': 'SKIP',
               'detail': f'no critique manifest ({manifest_path.name}) — coverage not enforced; '
                         f'run audit_critique_prep.py before the critique to enable G12d coverage.'}
        out_path.write_text(json.dumps(res, indent=2), encoding='utf-8')
        print('[SKIP]', res['detail'])
        return 0
    manifest = json.loads(manifest_path.read_text(encoding='utf-8', errors='replace'))

    # Locate the critique file
    if args.critique_file:
        crit = Path(args.critique_file)
    else:
        crit = CRIT_DIR / f'{T}_{date.today().isoformat()}.md'
        if not crit.exists():
            cands = sorted(CRIT_DIR.glob(f'{T}_*.md'))
            crit = cands[-1] if cands else crit
    if not crit.exists():
        res = {'ticker': T, 'pass_status': 'FAIL', 'detail': f'no critique file found ({crit.name})'}
        out_path.write_text(json.dumps(res, indent=2), encoding='utf-8')
        print('[FAIL]', res['detail'])
        return 1

    text_lower = crit.read_text(encoding='utf-8', errors='replace').lower()

    must_address = manifest.get('must_address', [])
    audits = manifest.get('audits', {})
    unaddressed = []
    for script in must_address:
        if not _referenced(_stem(script), text_lower, script):
            info = audits.get(script, {})
            tag = 'CRASHED' if info.get('crashed') else f"{info.get('fails', '?')} FAIL"
            unaddressed.append(f'{script} ({tag})')

    n = manifest.get('n_audits', len(audits))
    print(f'  Suite size: {n} audits | must-address (FAIL/crash): {len(must_address)}')
    for s in must_address:
        info = audits.get(s, {})
        tag = 'CRASHED' if info.get('crashed') else f"{info.get('fails')} FAIL/{info.get('warns')} WARN"
        mark = 'OK' if s not in [u.split(' ')[0] for u in unaddressed] else 'NOT ADDRESSED'
        print(f'    [{mark:13}] {s} ({tag})')

    if unaddressed:
        res = {'ticker': T, 'pass_status': 'FAIL', 'critique_file': crit.name,
               'n_audits': n, 'unaddressed': unaddressed,
               'detail': f'{len(unaddressed)} FAIL/crash-producing audit(s) NOT addressed in critique: '
                         + '; '.join(unaddressed)}
        out_path.write_text(json.dumps(res, indent=2), encoding='utf-8')
        print(f'\n[FAIL] critique did not address {len(unaddressed)} failing audit(s):')
        for u in unaddressed:
            print('   -', u)
        print('Fix: re-run the critique from the audit_critique_prep package so every audit is graded.')
        return 1

    res = {'ticker': T, 'pass_status': 'PASS', 'critique_file': crit.name,
           'n_audits': n, 'n_must_address': len(must_address),
           'detail': f'critique addressed all {len(must_address)} FAIL/crash-producing audit(s) across {n}-audit suite'}
    out_path.write_text(json.dumps(res, indent=2), encoding='utf-8')
    print(f'\n[PASS] {res["detail"]}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
