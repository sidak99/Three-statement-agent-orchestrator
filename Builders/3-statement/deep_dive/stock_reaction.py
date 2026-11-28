"""Stock reaction analysis -- the HARDEST section of the Deep Dive Report.

The section must EXPLAIN THE REASON for each move, not just report the %. For each of the
last 4 quarterly prints:
  (a) 1-day + 5-day stock move (yfinance)
  (b) Beat/miss vs consensus (from CONFIG.consensus.values backfill, if loaded)
  (c) Beat/miss vs prior guidance (from CONFIG.guidance.values backfill)
  (d) Earnings call Q&A focus (analyst-provided OR transcript WebFetch)
  (e) Post-earnings news synthesis (WebSearch ±5 days from print)
  (f) DRIVER -- the synthesised WHY (the payload). Combine (b)-(e) PLUS forward
      guidance/margin commentary into one explanation of why the stock moved as it did.
      When the move CONTRADICTS the headline (down on a raise, up on a miss) the driver
      MUST reconcile it. Worked example the rule comes from: UTZ fell -12.6% 1-day post
      Q3-2025 DESPITE an organic-guidance raise + an Adj-EBITDA reaffirmation -- the driver
      had to explain the 2026 EBITDA-margin-expansion walk-back, the gross-margin/potato-crop
      quality of the beat, the thinness of the raise (EBITDA/EPS only reaffirmed), and the
      California/Insignia leverage+communication concern. `generator._verify_stock_reaction_drivers`
      WARNs when a material move (|1-day|>=5%) is left with a placeholder/thin driver.

Returns a structured list of dicts ready to feed into sections.section_stock_reaction.

Usage:
    from deep_dive.stock_reaction import build_stock_reaction
    reactions = build_stock_reaction('ONON', [
        '2026-05-12', '2026-03-03', '2025-11-12', '2025-08-12',
    ])
"""
from __future__ import annotations
from datetime import datetime, timedelta
from typing import Optional
import yfinance as yf


# Map our internal ticker -> Yahoo Finance ticker (for non-US listings)
YAHOO_TICKER_MAP = {
    'PUIG': 'PUIG.MC',   # PUIG trades on Madrid
    # ONON, ETSY, KTB, MNDY are NYSE/NASDAQ -- yfinance default works
}


def get_yahoo_ticker(internal_ticker: str) -> str:
    return YAHOO_TICKER_MAP.get(internal_ticker.upper(), internal_ticker.upper())


def fetch_price_reaction(ticker: str, earnings_date: str) -> dict:
    """Fetch 1-day + 5-day stock move around an earnings date.

    earnings_date: 'YYYY-MM-DD' (the date of the earnings RELEASE / call).
    1-day: close on earnings_date vs close on prior trading day.
    5-day: close on (earnings_date + 5 trading days) vs close on prior trading day.
    """
    yticker = get_yahoo_ticker(ticker)
    earnings_dt = datetime.strptime(earnings_date, '%Y-%m-%d')

    # Pull 15 calendar days before through 15 after to get enough data
    start = earnings_dt - timedelta(days=15)
    end = earnings_dt + timedelta(days=15)

    try:
        hist = yf.Ticker(yticker).history(
            start=start.strftime('%Y-%m-%d'),
            end=end.strftime('%Y-%m-%d'),
            auto_adjust=True,
        )
    except Exception as e:
        return {'error': f'yfinance fetch failed: {e}', 'one_day': None, 'five_day': None}

    if hist.empty:
        return {'error': 'no price data', 'one_day': None, 'five_day': None}

    # Find the index closest to but not exceeding earnings_date
    # Closes after earnings call (if pre-market: same day; if after-market: next day)
    # Use simple convention: earnings_date close = release day close
    dates = hist.index.date.tolist()
    earnings_d = earnings_dt.date()

    # Find prior trading day's close (day before earnings_date)
    prior_idx = None
    for i, d in enumerate(dates):
        if d >= earnings_d:
            prior_idx = max(0, i - 1)
            break
    if prior_idx is None:
        return {'error': 'earnings date outside data window', 'one_day': None, 'five_day': None}

    prior_close = float(hist.iloc[prior_idx]['Close'])

    # 1-day: close on earnings_date (or next trading day if weekend) vs prior_close
    one_day_idx = prior_idx + 1
    if one_day_idx >= len(hist):
        return {'error': 'no 1-day data', 'one_day': None, 'five_day': None}
    one_day_close = float(hist.iloc[one_day_idx]['Close'])

    # 5-day: close 5 trading days after earnings vs prior_close
    five_day_idx = min(prior_idx + 5, len(hist) - 1)
    five_day_close = float(hist.iloc[five_day_idx]['Close'])

    return {
        'prior_close': round(prior_close, 2),
        'one_day_close': round(one_day_close, 2),
        'five_day_close': round(five_day_close, 2),
        'one_day_pct': round((one_day_close / prior_close - 1) * 100, 2),
        'five_day_pct': round((five_day_close / prior_close - 1) * 100, 2),
        'one_day': f'{(one_day_close/prior_close - 1)*100:+.1f}%',
        'five_day': f'{(five_day_close/prior_close - 1)*100:+.1f}%',
        'earnings_date': earnings_date,
    }


def _one_day_move_from_hist(hist, d) -> Optional[float]:
    """1-day move (%) for earnings date `d` from a pre-pulled history DataFrame.
    Same convention as fetch_price_reaction: prior-trading-day close vs earnings-day
    (or next-trading-day) close."""
    dates = hist.index.date.tolist()
    prior_idx = None
    for i, dd in enumerate(dates):
        if dd >= d:
            prior_idx = max(0, i - 1)
            break
    if prior_idx is None or prior_idx + 1 >= len(hist):
        return None
    pc = float(hist.iloc[prior_idx]['Close'])
    cc = float(hist.iloc[prior_idx + 1]['Close'])
    if pc <= 0:
        return None
    return (cc / pc - 1) * 100.0


def compute_earnings_move_sigma(ticker: str, lookback: int = 10) -> Optional[float]:
    """Per-stock EARNINGS-DAY 1-day-move volatility (%), for the vol-relative reaction gate
    (Sid 2026-06-15 — flag a move that is large RELATIVE TO THE STOCK'S OWN earnings-reaction
    history, not a fixed 5%). Pulls the stock's historical earnings dates + one 3y daily
    history (two network calls total), computes the 1-day move at each PAST earnings date, and
    returns the population stdev of those signed moves. Returns None if earnings dates are
    unavailable or fewer than 6 usable prints (caller then falls back to a fixed cutoff)."""
    import datetime as _dt, statistics as _st
    yticker = get_yahoo_ticker(ticker)
    try:
        tk = yf.Ticker(yticker)
        ed = tk.get_earnings_dates(limit=lookback * 3)
        hist = tk.history(period='3y', auto_adjust=True)
    except Exception:
        return None
    if ed is None or len(ed) == 0 or hist is None or hist.empty:
        return None
    today = _dt.date.today()
    past = []
    for ts in ed.index:
        try:
            d = ts.date()
        except Exception:
            continue
        if d < today:
            past.append(d)
    past = sorted(set(past))[-lookback:]
    moves = [m for d in past if (m := _one_day_move_from_hist(hist, d)) is not None]
    if len(moves) < 6:
        return None
    return round(_st.pstdev(moves), 3)


def quarter_from_date(date_str: str) -> str:
    """Convert YYYY-MM-DD release date to fiscal quarter label.

    Quarter being reported = LATEST calendar quarter end (Mar 31 / Jun 30 / Sep 30 / Dec 31)
    BEFORE the release date. Q4 reports are usually Feb-Mar of NEXT year.
    """
    dt = datetime.strptime(date_str, '%Y-%m-%d')
    yr = dt.year
    # Quarter ends
    q_ends = [
        (datetime(yr - 1, 12, 31), f'Q4 {yr-1}'),
        (datetime(yr, 3, 31), f'Q1 {yr}'),
        (datetime(yr, 6, 30), f'Q2 {yr}'),
        (datetime(yr, 9, 30), f'Q3 {yr}'),
        (datetime(yr, 12, 31), f'Q4 {yr}'),
    ]
    # Find latest end before release date
    best = None
    for end, label in q_ends:
        if end < dt:
            best = label
    return best or f'Q? {yr}'


def build_stock_reaction(ticker: str, earnings_dates: list[str],
                        consensus_diff: Optional[dict] = None,
                        guidance_diff: Optional[dict] = None,
                        call_focus: Optional[dict] = None) -> list[dict]:
    """Build the stock_reaction list-of-dicts for the Deep Dive Report.

    Args:
        ticker: internal ticker (ONON, ETSY, etc.)
        earnings_dates: list of 'YYYY-MM-DD' strings, most recent first
        consensus_diff: optional dict keyed by earnings_date -> str describing beat/miss
                        e.g. {'2026-05-12': 'Rev +0.5% vs cons, EBITDA +1.2pt'}
        guidance_diff: optional dict keyed by earnings_date -> str describing vs prior guide
        call_focus: optional dict keyed by earnings_date -> str describing Q&A focus

    Returns: list of dicts ready for sections.section_stock_reaction.
    """
    # Per-stock earnings-day move vol (for the vol-relative reaction gate). Computed once
    # here (network) and stamped onto each reaction dict so the offline verify gate reads it.
    sigma = compute_earnings_move_sigma(ticker)
    reactions = []
    for date in earnings_dates:
        reaction = fetch_price_reaction(ticker, date)
        quarter = quarter_from_date(date)
        reactions.append({
            'print_date': date,
            'quarter': quarter,
            'one_day': reaction.get('one_day', '?'),
            'one_day_pct': reaction.get('one_day_pct'),
            'five_day': reaction.get('five_day', '?'),
            'earnings_move_sigma': sigma,   # per-stock earnings-day 1-day-move stdev (%), or None
            'vs_consensus': (consensus_diff or {}).get(date, '[analyst to fill]'),
            'vs_guidance': (guidance_diff or {}).get(date, '[analyst to fill]'),
            'call_focus': (call_focus or {}).get(date, '[analyst to fill]'),
            # driver = the EXPLAINED why (reconcile contradictions, e.g. down-on-a-raise).
            # Left as a placeholder the verify gate flags for material (|1-day|>=5%) moves.
            'driver': '[explain WHY: synthesize beat/miss vs cons + vs guide + Q&A + fwd guidance/margin + news; reconcile if the move contradicts the headline]',
            'sources': [f'Yahoo Finance {date}'],
        })
    return reactions


if __name__ == '__main__':
    import sys, json
    if len(sys.argv) < 2:
        print("Usage: python -m deep_dive.stock_reaction <TICKER> [earnings_date1 date2 ...]")
        sys.exit(1)
    ticker = sys.argv[1].upper()
    dates = sys.argv[2:] if len(sys.argv) > 2 else ['2026-05-12', '2026-03-03', '2025-11-12', '2025-08-12']
    reactions = build_stock_reaction(ticker, dates)
    for r in reactions:
        print(f"{r['print_date']} ({r['quarter']}): 1d {r['one_day']}, 5d {r['five_day']}")
