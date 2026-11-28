import math
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf
from flask import Flask, jsonify, redirect, send_from_directory
from flask_cors import CORS

app = Flask(__name__, static_folder='static', static_url_path='/static')
CORS(app, resources={r"/*": {"origins": "*"}})


@app.route('/')
def root_redirect():
    return redirect('/semi/', code=302)


@app.route('/semi/')
def semi_index():
    return send_from_directory('static', 'index.html')


@app.route('/wetlab/')
@app.route('/wetlab/<path:filename>')
def serve_wetlab(filename='index.html'):
    return send_from_directory('static/wetlab', filename)


@app.route('/glp1/')
@app.route('/glp1/<path:filename>')
def serve_glp1(filename='index.html'):
    return send_from_directory('static/glp1', filename)


PASSTHROUGH_SUFFIXES = {
    ".KS", ".TW", ".L", ".DE", ".PA", ".AS", ".MI", ".SW",
    ".ST", ".VI", ".WA", ".AX", ".TO", ".OL", ".BR",
}


def to_yahoo(ticker: str) -> str:
    t = ticker.strip().upper()
    if "." not in t:
        return t
    base, suffix = t.rsplit(".", 1)
    suffix = "." + suffix
    if suffix == ".JP":
        return f"{base}.T"
    if suffix == ".HK":
        return f"{base.zfill(4)}.HK"
    if suffix in PASSTHROUGH_SUFFIXES:
        return t
    return t


def _clean(value):
    if value is None:
        return None
    try:
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value


def _resolve_price(info, hist):
    for key in ("regularMarketPrice", "currentPrice"):
        v = _clean(info.get(key))
        if v is not None:
            return float(v)
    if hist is not None and not hist.empty:
        last = hist["Close"].dropna()
        if not last.empty:
            return float(last.iloc[-1])
    return None


def _return_pct(hist, days):
    if hist is None or hist.empty:
        return None
    closes = hist["Close"].dropna()
    if closes.empty:
        return None
    latest_date = closes.index[-1]
    target_date = latest_date - timedelta(days=days)
    idx = closes.index.get_indexer([target_date], method="nearest")[0]
    past_price = closes.iloc[idx]
    latest_price = closes.iloc[-1]
    if past_price is None or past_price == 0 or pd.isna(past_price):
        return None
    pct = (latest_price / past_price - 1.0) * 100.0
    if pd.isna(pct) or math.isinf(pct):
        return None
    return round(float(pct), 1)


@app.route("/health")
def health():
    return jsonify({"ok": True})


@app.route("/quote/<ticker>")
def quote(ticker):
    try:
        y_ticker = to_yahoo(ticker)
        tk = yf.Ticker(y_ticker)

        try:
            info = tk.info or {}
        except Exception:
            info = {}

        try:
            hist = tk.history(period="5y", auto_adjust=True)
        except Exception:
            hist = pd.DataFrame()

        price = _resolve_price(info, hist)
        if price is None:
            return jsonify({"error": f"no price data for {ticker} ({y_ticker})"}), 404

        currency = _clean(info.get("currency"))

        market_cap_raw = _clean(info.get("marketCap"))
        market_cap = round(market_cap_raw / 1e9, 4) if market_cap_raw is not None else None

        returns = {
            "m1": _return_pct(hist, 30),
            "m3": _return_pct(hist, 90),
            "y1": _return_pct(hist, 365),
            "y3": _return_pct(hist, 1095),
            "y5": _return_pct(hist, 1825),
        }

        payload = {
            "price": price,
            "currency": currency,
            "marketCap": market_cap,
            "returns": returns,
            "peFwd": _clean(info.get("forwardPE")),
            "peTtm": _clean(info.get("trailingPE")),
            "evSales": _clean(info.get("enterpriseToRevenue")),
            "evEbitda": _clean(info.get("enterpriseToEbitda")),
        }
        return jsonify(payload)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    print("yfinance bridge running on http://127.0.0.1:5000")
    print("  Semi:    http://localhost:5000/semi/")
    print("  Wet Lab: http://localhost:5000/wetlab/")
    print("  GLP-1:   http://localhost:5000/glp1/")
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
