"""Refresh Model!A2 stock price for one or all tickers via yfinance.

Yahoo ticker map handles non-US listings (PUIG on Madrid → PUIG.MC).
Writes the latest available close + price-as-of date + source to Model tab.

Usage:
    python refresh_stock_prices.py                # all 6 tickers
    python refresh_stock_prices.py MNDY KTB       # specific tickers
"""
from __future__ import annotations
import sys
from pathlib import Path

from project_paths import BUILDER_DIR, models_dir as ticker_models_dir
from validate_ticker import load_config
from datetime import datetime
import yfinance as yf
from openpyxl import load_workbook


YAHOO_TICKER_MAP = {
    'PUIG': 'PUIG.MC',
}

DEFAULT_TICKERS = ['MNDY', 'KTB', 'ETSY', 'PUIG', 'ONON', 'BIRK', 'HUBS', 'SPOT', 'WWW']


def fetch_latest_close(yticker: str) -> tuple[float, str] | None:
    """Return (close_price, date_str) for latest available close. None on failure."""
    try:
        hist = yf.Ticker(yticker).history(period='5d', auto_adjust=False)
        if hist.empty: return None
        # 2026-06-05: the most recent bar can be NaN (incomplete intraday/glitch) — use the
        # last bar with a VALID close (ONON 2026-06-04 NaN wrote A2=nan -> G2/G7/G8b cascade).
        hist = hist[hist['Close'].notna()]
        if hist.empty: return None
        last_row = hist.iloc[-1]
        return float(last_row['Close']), str(hist.index[-1].date())
    except Exception as e:
        print(f"  ! yfinance fetch failed for {yticker}: {e}")
        return None


def refresh_one(ticker: str) -> bool:
    yticker = YAHOO_TICKER_MAP.get(ticker.upper(), ticker.upper())
    result = fetch_latest_close(yticker)
    if result is None:
        print(f"  ! {ticker}: no price data via yfinance")
        return False
    price, date = result
    config_path = BUILDER_DIR / 'config_examples' / f'{ticker.lower()}_config.py'
    cfg = load_config(ticker)[0] if config_path.is_file() else None
    wb_path = Path(cfg.identity.output_path) if cfg is not None and cfg.identity.output_path else (
        ticker_models_dir(ticker) / f'{ticker.upper()}_Model_May_26.xlsx'
    )
    if not wb_path.exists():
        print(f"  ! {ticker}: workbook not found at {wb_path}")
        return False
    wb = load_workbook(wb_path)
    ws = wb['Model']
    old_val = ws['A2'].value
    # 2026-06-05: FX-listed reporters (SPOT EUR/USD, ONON CHF/USD) — write the live FX rate
    # (listing ccy per 1 model ccy) into DCF C52 so the implied-PPS-vs-price comparison is
    # currency-consistent (the builder writes C51 = C49*C52/C50-1 for these tickers).
    _fx_done = ''
    if cfg is not None:
        _rep = cfg.identity.reporting_currency
        _lst = (getattr(cfg.identity, 'listing_currency', '') or '').strip()
        if _lst and _lst != _rep and 'DCF' in wb.sheetnames:
            _fxres = fetch_latest_close(f'{_rep}{_lst}=X')
            if _fxres:
                _fxrate, _fxdate = _fxres
                wb['DCF']['C52'] = float(_fxrate)
                _fx_done = f' | FX {_rep}{_lst} {_fxrate:.4f} -> DCF C52'
    # 2026-06-01: IDEMPOTENT — skip the save if the price is already set to this value. A blind
    # re-save bumps the workbook mtime and falsely staleness the CP sign-offs / methodology
    # (audit_cp_signoffs compares signoff mtime vs workbook mtime). A price refresh (A2 cell) is
    # NOT a model change, so it must not invalidate analytical sign-offs.
    if isinstance(old_val, (int, float)) and abs(float(old_val) - float(price)) < 0.005 and not _fx_done:
        print(f"  {ticker:<6} {yticker:<8}: ${price:.2f}  ({date})   unchanged — skip save (idempotent)")
        return True
    ws['A2'].value = price
    ws['A2'].number_format = '"$"#,##0.00'
    # Add a date note in A3 if not already
    ws['A3'].value = f'Price as of {date} (yfinance {yticker})'
    ws['A3'].font = ws['A3'].font.copy(italic=True, size=9, color='808080')
    wb.save(wb_path)
    print(f"  {ticker:<6} {yticker:<8}: ${price:.2f}  ({date})   was: {old_val}{_fx_done}")
    return True


def main():
    tickers = [t.upper() for t in sys.argv[1:]] if len(sys.argv) > 1 else DEFAULT_TICKERS
    print(f"Refreshing Model!A2 stock prices for: {tickers}\n")
    for t in tickers:
        refresh_one(t)


if __name__ == '__main__':
    main()
