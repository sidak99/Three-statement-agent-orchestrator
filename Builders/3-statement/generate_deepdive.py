"""generate_deepdive.py <TICKER> — GENERIC Deep Dive generator.

Replaces the ticker-hardcoded `generate_<ticker>_deepdive.py` wrappers (e.g.
generate_birk_deepdive.py, which inlined BIRK's entire research dict) — a
feedback_generic_sector_agnostic_design anti-pattern that doesn't scale.

Loads the ticker's research JSON from Finance/<TICKER>/Research/*_research_data.json
(most recent) and renders the Deep Dive via the generic deep_dive.generator engine. If no
research JSON exists, produces the TODO template skeleton (same path Stage 0b uses), which
the analyst / Stage-0b agent then fills in.

Usage:
  python generate_deepdive.py <TICKER>                  # auto-find research json
  python generate_deepdive.py <TICKER> --research <p>   # explicit research json
"""
import sys
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deep_dive.generator import generate_deep_dive


def find_research_json(ticker: str):
    """Most-recent Finance/<TICKER>/Research/*research_data*.json, or None."""
    rd = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Research')
    if not rd.exists():
        return None
    cands = sorted(rd.glob('*research_data*.json'), reverse=True)
    return cands[0] if cands else None


def main():
    ap = argparse.ArgumentParser(description='Generic Deep Dive generator (any ticker).')
    ap.add_argument('ticker')
    ap.add_argument('--research', type=Path, default=None,
                    help='Override path to the research_data.json (default: auto-find).')
    args = ap.parse_args()
    ticker = args.ticker.upper()

    rpath = args.research or find_research_json(ticker)
    if rpath and Path(rpath).exists():
        data = json.loads(Path(rpath).read_text(encoding='utf-8'))
        print(f"[deepdive] {ticker}: rendering from {Path(rpath).name}")
        out = generate_deep_dive(ticker, research_data=data)
    else:
        print(f"[deepdive] {ticker}: no research_data.json found -> TODO template skeleton "
              f"(fill it in, then re-run).")
        out = generate_deep_dive(ticker, research_data=None)
    print(f"[deepdive] wrote {out}")


if __name__ == '__main__':
    main()
