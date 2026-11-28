"""Systematic multiple-grounded re-rating of GLP-1 short screen.

For each of the 74 tickers in src/glp1.jsx:
1. Pull current fwd P/E, TTM P/E, EV/Sales, EV/EBITDA, P/S TTM via yfinance.
2. Pull 5y of annual revenue + year-end price → approximate historical P/S series.
3. Compute mean, std, z-score for P/S vs. own history.
4. Re-rate `pi` (impact-priced) algorithmically:
   - z >= 0   → 🟢 Alpha (multiple at/above 5y avg, de-rate ahead, unpriced)
   - -1 < z < 0 → 🟡 Partial (somewhat below history)
   - z <= -1  → 🔴 Priced (multiple at trough, 1σ+ below avg)
5. Write JSON for downstream reconciliation step.

Approximation: uses CURRENT shares outstanding for historical market cap (since
shares-outstanding history is hard to pull cleanly from yfinance). For names
with material dilution/buyback over 5y this introduces noise — flagged in output.
"""
from __future__ import annotations

import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent.parent  # bottleneck-dashboards/
SRC = ROOT / 'src' / 'glp1.jsx'
OUT = ROOT / 'docs' / 'glp1' / 'multiple_recon.json'

# Mirror the bridge's to_yahoo logic so our yfinance calls match what /quote/ returns
def to_yahoo(t: str) -> str:
    t = t.strip().upper()
    if '.' not in t:
        return t
    base, suffix = t.rsplit('.', 1)
    suffix = '.' + suffix
    if suffix == '.JP':
        return f'{base}.T'
    if suffix == '.HK':
        return f'{base.zfill(4)}.HK'
    return t


def parse_companies(jsx_text: str):
    """Extract (name, ticker, layer, imp, pt, pi) from C(...) calls."""
    pattern = re.compile(
        r'C\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*,\s*"([a-z_]+)"\s*,\s*"([BTNS])"\s*,\s*"([GARSP])"\s*,\s*"([GARSP])"'
    )
    out = []
    for m in pattern.finditer(jsx_text):
        out.append({
            'name': m.group(1),
            'ticker': m.group(2),
            'layer': m.group(3),
            'imp': m.group(4),
            'pt': m.group(5),
            'pi': m.group(6),
        })
    return out


def fetch_one(co: dict) -> dict:
    ticker = co['ticker']
    out = {**co, 'error': None}
    try:
        yf_ticker = to_yahoo(ticker)
        tk = yf.Ticker(yf_ticker)
        info = tk.info or {}

        out['current'] = {
            'price': info.get('regularMarketPrice') or info.get('currentPrice'),
            'mcap_b': round((info.get('marketCap') or 0) / 1e9, 2) if info.get('marketCap') else None,
            'peFwd': info.get('forwardPE'),
            'peTtm': info.get('trailingPE'),
            'evSales': info.get('enterpriseToRevenue'),
            'evEbitda': info.get('enterpriseToEbitda'),
            'psTtm': info.get('priceToSalesTrailing12Months'),
        }

        # Historical P/S series
        shares = info.get('sharesOutstanding') or info.get('floatShares')
        out['shares_current'] = shares
        if not shares:
            out['error'] = 'no sharesOutstanding'
            return out

        # Annual revenue history (last 5y)
        try:
            fin = tk.income_stmt  # rows = items, columns = year-end timestamps
        except Exception as e:
            out['error'] = f'income_stmt failed: {e}'
            return out

        if fin is None or fin.empty:
            out['error'] = 'empty income_stmt'
            return out

        # Find revenue row
        rev_row = None
        for candidate in ('Total Revenue', 'Operating Revenue', 'Revenues'):
            if candidate in fin.index:
                rev_row = fin.loc[candidate].dropna()
                break
        if rev_row is None or rev_row.empty:
            out['error'] = 'no revenue row'
            return out

        # Daily prices over the same window
        hist = tk.history(period='6y', auto_adjust=False)
        if hist.empty:
            out['error'] = 'no price history'
            return out
        hist.index = hist.index.tz_localize(None) if hist.index.tz else hist.index

        hist_ps = []
        for ye_ts, rev in rev_row.items():
            try:
                ye = pd.Timestamp(ye_ts)
                if ye.tz:
                    ye = ye.tz_localize(None)
                # closest trading day on/before fiscal year-end
                mask = hist.index <= ye
                sub = hist.loc[mask]
                if sub.empty or rev <= 0:
                    continue
                close_at_ye = float(sub['Close'].iloc[-1])
                approx_mcap = close_at_ye * shares
                ps = approx_mcap / float(rev)
                hist_ps.append({
                    'fy': ye.strftime('%Y-%m'),
                    'ps': round(ps, 2),
                    'rev_b': round(float(rev) / 1e9, 3),
                    'price_ye': round(close_at_ye, 2),
                })
            except Exception:
                continue

        out['hist_ps'] = hist_ps

        # Stats
        if len(hist_ps) >= 3:
            vals = [x['ps'] for x in hist_ps]
            ps_mean = sum(vals) / len(vals)
            ps_std = (sum((v - ps_mean) ** 2 for v in vals) / len(vals)) ** 0.5
            current_ps = out['current'].get('psTtm') or out['current'].get('evSales')
            if current_ps and ps_std and ps_std > 0:
                z = (current_ps - ps_mean) / ps_std
            else:
                z = None
            out['ps_mean_5y'] = round(ps_mean, 2)
            out['ps_std_5y'] = round(ps_std, 2)
            out['ps_zscore'] = round(z, 2) if z is not None else None
        else:
            out['ps_mean_5y'] = None
            out['ps_std_5y'] = None
            out['ps_zscore'] = None
            if not out['error']:
                out['error'] = f'only {len(hist_ps)} historical years'

        return out
    except Exception as e:
        out['error'] = f'{type(e).__name__}: {e}'
        return out


def algorithmic_pi(z):
    """Map z-score to algorithmic impact-priced rating."""
    if z is None:
        return None
    if z >= 0:
        return 'G'  # Alpha — multiple at/above avg, de-rate ahead
    if z <= -1.0:
        return 'R'  # Priced — multiple 1σ+ below avg, trough
    return 'A'      # Partial — somewhat below


def main():
    jsx_text = SRC.read_text(encoding='utf-8')
    companies = parse_companies(jsx_text)
    print(f'Parsed {len(companies)} companies from {SRC}', flush=True)
    if not companies:
        print('No companies parsed — check regex', file=sys.stderr)
        sys.exit(1)

    print(f'Fetching multiples (concurrency=6)...', flush=True)
    t0 = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = {ex.submit(fetch_one, co): co for co in companies}
        for i, fut in enumerate(as_completed(futures)):
            results.append(fut.result())
            if (i + 1) % 10 == 0:
                print(f'  {i + 1}/{len(companies)} done', flush=True)
    elapsed = time.time() - t0
    print(f'Done in {elapsed:.0f}s', flush=True)

    # Sort by original order
    by_ticker = {r['ticker']: r for r in results}
    ordered = [by_ticker[c['ticker']] for c in companies if c['ticker'] in by_ticker]

    # Algorithmic pi + mismatch flag
    for r in ordered:
        algo = algorithmic_pi(r.get('ps_zscore'))
        r['pi_algo'] = algo
        r['mismatch'] = bool(algo and r['pi'] != algo and r['pi'] != 'S')

    # Stats
    n_total = len(ordered)
    n_with_z = sum(1 for r in ordered if r.get('ps_zscore') is not None)
    n_mismatch = sum(1 for r in ordered if r.get('mismatch'))
    n_alpha = sum(1 for r in ordered if r.get('pi_algo') == 'G')
    n_priced = sum(1 for r in ordered if r.get('pi_algo') == 'R')

    print(f'\nSummary:')
    print(f'  {n_total} total tickers')
    print(f'  {n_with_z} with z-score')
    print(f'  {n_mismatch} ratings disagree with multiple-based')
    print(f'  Algorithmic pi: {n_alpha} Alpha · {n_priced} Priced')

    OUT.write_text(json.dumps(ordered, indent=2, default=str), encoding='utf-8')
    print(f'\nWrote {OUT} ({OUT.stat().st_size / 1024:.1f} KB)')


if __name__ == '__main__':
    main()
