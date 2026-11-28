"""Apply algorithmic `pi` ratings from multiple_recon.json to src/glp1.jsx in place.

For each C() call in glp1.jsx, if the ticker has a non-null algorithmic rating
in the recon JSON, replace the 6th argument (pi) with the algo rating.
Names without a z-score (yfinance errors, recent IPOs) keep their qualitative pi.

Whitespace and surrounding text preserved via regex capture groups.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SRC = ROOT / 'src' / 'glp1.jsx'
RECON = ROOT / 'docs' / 'glp1' / 'multiple_recon.json'

with RECON.open('r', encoding='utf-8') as f:
    recon = json.load(f)

# Build ticker -> algo pi map (skip nulls)
algo_map = {r['ticker']: r['pi_algo'] for r in recon if r.get('pi_algo')}
print(f'Algo ratings available for {len(algo_map)} tickers')

PATTERN = re.compile(
    r'(C\(\s*"[^"]+"\s*,\s*")'    # group 1: opening + name + sep
    r'([^"]+)'                     # group 2: ticker
    r'("\s*,\s*"[a-z_]+"\s*,\s*"[BTNS]"\s*,\s*"[GARSPN]"\s*,\s*")'  # group 3: middle
    r'([GARSPN])'                  # group 4: existing pi
    r'(")'                         # group 5: closing quote
)

src = SRC.read_text(encoding='utf-8')

changes = []

def replace(m):
    ticker = m.group(2)
    old_pi = m.group(4)
    new_pi = algo_map.get(ticker)
    if new_pi is None or new_pi == old_pi:
        return m.group(0)
    changes.append((ticker, old_pi, new_pi))
    return m.group(1) + m.group(2) + m.group(3) + new_pi + m.group(5)

new_src = PATTERN.sub(replace, src)

if new_src == src:
    print('No changes needed.')
    sys.exit(0)

SRC.write_text(new_src, encoding='utf-8')
print(f'Wrote {SRC} with {len(changes)} rating updates:\n')

# Print changes grouped by direction
upgrades = [c for c in changes if c[2] == 'G']
downgrades = [c for c in changes if c[2] == 'R']
moves = [c for c in changes if c[2] == 'A']

if upgrades:
    print('Upgraded to Alpha (multiple at/above historical — de-rate ahead):')
    for t, o, n in upgrades:
        print(f'  {t}: {o} -> {n}')
    print()
if downgrades:
    print('Downgraded to Priced (multiple at trough — crowded short):')
    for t, o, n in downgrades:
        print(f'  {t}: {o} -> {n}')
    print()
if moves:
    print('Moved to Partial:')
    for t, o, n in moves:
        print(f'  {t}: {o} -> {n}')
