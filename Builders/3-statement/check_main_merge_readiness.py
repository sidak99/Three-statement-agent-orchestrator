#!/usr/bin/env python3
"""check_main_merge_readiness.py — gate WIP models behind the feature branch (Sid 2026-06-16).

RULE: main holds ONLY validated tickers. A ticker model may merge to main only if it has a fresh
evidence-PASS (`.claude/evidence/<TICKER>_validation_evidence.json` with pass_status=PASS). A
not-yet-validated (WIP) ticker stays on the feature branch.

TRIGGER (GEV 2026-06-16): GEV merged to main as WIP (built, NOT validated — hist Adj EBITDA didn't
tie, FCF engine owed). Fine on a feature branch, but main should hold only validated work so its
history isn't a mix of done/half-done models.

USAGE (run BEFORE `gh pr merge ... --base main`):
    python Builders/3-statement/check_main_merge_readiness.py            # auto-detect touched tickers vs main
    python Builders/3-statement/check_main_merge_readiness.py GEV EBAY   # explicit tickers
Exit 0 = all touched ticker-models are validated (safe to merge to main).
Exit 2 = one or more WIP ticker-models in the diff → DO NOT merge to main; keep on the feature branch.
Non-ticker changes (tooling, gates, skills, docs, audits) are NOT gated — only ticker MODELS.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(r'C:\Users\SidSingh\Alt-Data')
EVID = REPO / '.claude' / 'evidence'

# A "ticker model" change = a config_examples/<t>_config.py or a Finance/<TICKER>/Models|Research file.
_CFG_RE = re.compile(r'config_examples/([a-z0-9]+)_config\.py$', re.I)
_FIN_RE = re.compile(r'Finance/([A-Z0-9]+)/(?:Models|Research)/', re.I)


def touched_tickers(base: str = 'origin/main') -> set[str]:
    try:
        out = subprocess.run(['git', 'diff', '--name-only', f'{base}...HEAD'],
                             cwd=REPO, capture_output=True, text=True, check=True).stdout
    except Exception as e:
        print(f"[warn] git diff failed ({e}); pass tickers explicitly", file=sys.stderr)
        return set()
    tk = set()
    for ln in out.splitlines():
        m = _CFG_RE.search(ln) or _FIN_RE.search(ln)
        if m:
            tk.add(m.group(1).upper())
    return tk


def is_validated(ticker: str) -> tuple[bool, str]:
    f = EVID / f'{ticker.upper()}_validation_evidence.json'
    if not f.exists():
        return False, 'no evidence file (never validated)'
    try:
        d = json.loads(f.read_text(encoding='utf-8'))
    except Exception as e:
        return False, f'evidence unreadable: {e}'
    status = str(d.get('pass_status', '')).upper()
    hf = d.get('hard_fails', d.get('hard_fail_count'))
    if status != 'PASS':
        return False, f'pass_status={status or "MISSING"}'
    if hf not in (0, '0', None):
        return False, f'hard_fails={hf}'
    return True, f"PASS (trust {d.get('trust_score', '?')})"


def main(argv: list[str]) -> int:
    tickers = {t.upper() for t in argv} if argv else touched_tickers()
    if not tickers:
        print("No ticker-model changes detected in the diff vs main — nothing to gate. Safe to merge.")
        return 0
    wip, ok = [], []
    for t in sorted(tickers):
        good, why = is_validated(t)
        (ok if good else wip).append((t, why))
    for t, why in ok:
        print(f"  ok    {t}: validated — {why}")
    for t, why in wip:
        print(f"  WIP   {t}: {why}")
    if wip:
        names = ', '.join(t for t, _ in wip)
        print(f"\nBLOCK: {len(wip)} WIP ticker-model(s) in the diff — {names}. "
              "main holds ONLY validated tickers. Keep these on the feature branch until "
              "`produce_validation_evidence.py <TICKER>` returns pass_status=PASS, then merge.")
        return 2
    print(f"\nOK: all {len(ok)} touched ticker-model(s) are validated — safe to merge to main.")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
