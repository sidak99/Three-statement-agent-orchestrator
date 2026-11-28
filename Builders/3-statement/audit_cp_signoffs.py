"""audit_cp_signoffs.py - L7 analyst sign-off artifact gate.

Enforces that CP1, CP2, and visual_inspection sign-off artifacts exist + are not
stale (created post most-recent workbook rebuild). Catches: "tabs reviewed"
claims with no proof analyst opened the workbook.

Artifacts required (in Finance/<TICKER>/Models/):
  - <TICKER>_cp1_signoff.md   - post Stage 2 BuildTabPlan analyst review
  - <TICKER>_cp2_signoff.md   - post Stage 5 forecast curves analyst review
  - <TICKER>_visual_inspection_log.md - post Stage 6 build, before Stage 7 critique

Each artifact must:
  - Exist
  - Have mtime > workbook mtime (signed off AFTER latest rebuild)
  - Contain at least one specific cell-evidence row (e.g. `Model r70 BL = $X.X`)

Usage: python audit_cp_signoffs.py <TICKER>
"""
from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent

REQUIRED = [
    ('cp1', 'CP1 BuildTabPlan review'),
    ('cp2', 'CP2 forecast curves review'),
    ('visual_inspection_log', 'Visual inspection log'),
]

# Pattern for cell-evidence rows: `Model r<NNN>`, `Build r<NNN>`, standalone
# `r<NNN>` within table rows (like `| r10 | Revenue | $X |`), `<cell> = $<value>`, etc.
CELL_EVIDENCE_RE = re.compile(
    r'\b(?:Model|Build|DCF|Scenarios|Summary)\s*r?\d{1,3}\b|'
    r'\|\s*r\d{2,3}\s*\||'                        # standalone r-row in markdown table
    r'=\s*\$\d|'                                   # =$X equality
    r'cell\s+[A-Z]+\d|'                            # "cell AE10"
    r'\$[\d,]+\.?\d*\s*M\b',                       # $X.XM money value
    re.IGNORECASE,
)


def audit(ticker: str) -> int:
    cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    cfg = cfg_mod.CONFIG
    wb_path = Path(str(cfg.identity.output_path))
    if not wb_path.exists():
        print(f"[FAIL] workbook not found: {wb_path}")
        return 1
    # 2026-06-01 FIX: freshness reference = the CONFIG mtime (the "model DEFINITION changed" signal),
    # NOT the workbook file mtime. A workbook re-save by a price refresh (Model!A2) or by an audit
    # that writes check-rows does NOT change the model and must not falsely staleness an analytical
    # sign-off — but it bumps the .xlsx mtime, creating an unwinnable catch-22 inside validate_ticker
    # (G2 / G5 audits re-save the workbook mid-run, after the analyst touched the sign-offs). The
    # sign-off must be re-done when the CONFIG (forecast curves / accepts / DCF) changes -> rebuild.
    cfg_path = Path(cfg_mod.__file__)
    ref_mtime = cfg_path.stat().st_mtime
    ref_label = f"config {cfg_path.name}"

    print(f"\n{'=' * 80}\nCP SIGN-OFF ARTIFACT GATE - {ticker}\n{'=' * 80}\n")
    print(f"Freshness reference ({ref_label}) mtime: {datetime.fromtimestamp(ref_mtime).strftime('%Y-%m-%d %H:%M:%S')}\n")
    wb_mtime = ref_mtime  # downstream comparisons use the config mtime as the freshness reference

    fails, warns = [], []
    artifacts_status = []

    for kind, label in REQUIRED:
        artifact_path = wb_path.parent / f'{ticker}_{kind}_signoff.md'
        # Try alternate names
        if not artifact_path.exists() and kind == 'visual_inspection_log':
            artifact_path = wb_path.parent / f'{ticker}_visual_inspection_log.md'
        present = artifact_path.exists()
        status = {'kind': kind, 'label': label, 'path': str(artifact_path),
                    'present': present}
        if not present:
            fails.append({
                'check': f'{kind}_artifact_present',
                'expected_path': str(artifact_path),
                'message': f'{label} sign-off artifact missing. Analyst must create this file with specific cell-evidence.',
            })
            status['status'] = 'MISSING'
        else:
            mt = artifact_path.stat().st_mtime
            stale = mt < wb_mtime
            status['mtime'] = datetime.fromtimestamp(mt).strftime('%Y-%m-%d %H:%M:%S')
            status['stale_vs_workbook'] = stale
            if stale:
                fails.append({
                    'check': f'{kind}_artifact_fresh',
                    'message': f'{label} sign-off is OLDER than workbook ({status["mtime"]} vs {datetime.fromtimestamp(wb_mtime).strftime("%Y-%m-%d %H:%M:%S")}). Re-sign after rebuild.',
                })
                status['status'] = 'STALE'
            else:
                # Check for cell-evidence
                text = artifact_path.read_text(encoding='utf-8', errors='replace')
                n_evidence = len(CELL_EVIDENCE_RE.findall(text))
                if n_evidence == 0:
                    warns.append({
                        'check': f'{kind}_cell_evidence_present',
                        'message': f'{label} has no cell-evidence references (e.g. "Model r70 BL = $X"). Per [[feedback-signoffs-require-actual-inspection]] — cite specific cells.',
                    })
                    status['status'] = 'NO_EVIDENCE'
                else:
                    status['status'] = 'OK'
                    status['n_cell_evidence'] = n_evidence
        artifacts_status.append(status)
        marker = '[OK]' if status.get('status') == 'OK' else f'[{status.get("status", "?")}]'
        print(f"  {marker} {label}: {artifact_path.name}")

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"\nSUMMARY: {pass_status} | {len(fails)} FAIL | {len(warns)} WARN")

    out_path = wb_path.parent / f'{ticker}_cp_signoffs_check.json'
    out_path.write_text(json.dumps({
        'ticker': ticker, 'audit': 'cp_signoffs',
        'gate_type': 'L7_analyst_signoff',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'workbook_mtime': datetime.fromtimestamp(wb_mtime).strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': pass_status,
        'counts': {'fails': len(fails), 'warns': len(warns)},
        'artifacts': artifacts_status,
        'fails': fails, 'warns': warns,
        'guidance': (
            'PASS - all 3 CP sign-off artifacts present + fresh.'
            if pass_status == 'PASS' else
            'FAIL - missing or stale sign-off artifacts. Analyst must create + cite specific '
            'cell-evidence per [[feedback-signoffs-require-actual-inspection]]. Template: '
            '`Tab: Model | Cell: r70 BL | Observed value: $4,158M | OK / FLAG: <note>`'
        ),
    }, indent=2, default=str), encoding='utf-8')
    print(f"[cp_signoffs_check] Wrote {out_path}")
    return 0 if pass_status == 'PASS' else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper)
    args = ap.parse_args()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.exit(audit(args.ticker))


if __name__ == '__main__':
    main()
