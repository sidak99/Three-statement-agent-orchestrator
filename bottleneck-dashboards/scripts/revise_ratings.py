"""Pull live data from the bridge, rule-revise pc/pa/pp, emit diff.

Run after `python yf_bridge.py` is up. Writes:
- revised_ratings.json  (full per-ticker payload)
- rating_diff.md        (human-readable diff)
"""
import concurrent.futures
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "src" / "app.jsx"
BRIDGE = "http://127.0.0.1:5000"
OUT_JSON = ROOT / "scripts" / "revised_ratings.json"
OUT_DIFF = ROOT / "scripts" / "rating_diff.md"


def parse_companies(src: str):
    # Match the {t:"...",n:"...",...,pc:"X",pa:"X",pp:"X",...,th:"...",...} entries
    pattern = re.compile(
        r"\{t:\"(?P<t>[^\"]+)\","
        r"n:\"(?P<n>[^\"]+)\","
        r"x:\"(?P<x>[^\"]+)\","
        r"l:\"(?P<l>[^\"]+)\","
        r"tr:(?P<tr>\d+),"
        r"r:\"(?P<r>[^\"]+)\","
        r"mc:(?P<mc>[\d.\-]+),"
        r"pc:\"(?P<pc>[A-Z])\","
        r"pa:\"(?P<pa>[A-Z])\","
        r"pp:\"(?P<pp>[A-Z])\","
        r"th:\"(?P<th>(?:[^\"\\]|\\.)*)\"",
    )
    out = []
    for m in pattern.finditer(src):
        d = m.groupdict()
        d["tr"] = int(d["tr"])
        d["mc"] = float(d["mc"])
        out.append(d)
    return out


def fetch_quote(ticker: str):
    url = f"{BRIDGE}/quote/{ticker}"
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}"}
    except Exception as e:
        return {"error": str(e)}


def revise_pc(co, q):
    """Rule-based pc revision using live data.

    Returns new pc ('G'/'A'/'R'/'S'/'P') or None to keep original.
    Keeps S/P as-is. Only flips between G/A/R based on price/valuation.
    """
    old = co["pc"]
    if old in ("S", "P"):
        return None  # don't touch not-bottleneck or private
    if not q or q.get("error") or q.get("price") is None:
        return None
    y1 = (q.get("returns") or {}).get("y1")
    y3 = (q.get("returns") or {}).get("y3")
    fwd = q.get("peFwd")
    ttm = q.get("peTtm")
    evs = q.get("evSales")
    evb = q.get("evEbitda")

    # Filter bad data: negative multiples (yfinance noise on JP ADRs etc.)
    evs_clean = evs if (evs is not None and evs > 0) else None
    evb_clean = evb if (evb is not None and evb > 0) else None
    fwd_clean = fwd if (fwd is not None and fwd > 0) else None

    # Score "priced-in" intensity (higher = more priced in)
    score = 0
    if y1 is not None:
        if y1 > 200: score += 4
        elif y1 > 100: score += 3
        elif y1 > 50: score += 2
        elif y1 > 25: score += 1
        elif y1 < 0: score -= 1
    if y3 is not None and y3 > 300: score += 1
    if fwd_clean is not None:
        if fwd_clean > 50: score += 3
        elif fwd_clean > 35: score += 2
        elif fwd_clean > 25: score += 1
        elif fwd_clean < 15: score -= 1
    if evs_clean is not None:
        if evs_clean > 25: score += 3
        elif evs_clean > 15: score += 2
        elif evs_clean > 8: score += 1
        elif evs_clean < 3: score -= 1
    if evb_clean is not None:
        if evb_clean > 35: score += 2
        elif evb_clean > 22: score += 1
        elif evb_clean < 10: score -= 1

    # Map score to G/A/R
    if score >= 6: new = "R"
    elif score >= 2: new = "A"
    else: new = "G"

    # OVERRIDES — recent price action can't lie
    # Multi-bagged in 1Y = priced in, regardless of cheap-cycle P/E
    if y1 is not None and y1 > 200:
        new = "R"
    # 2x in 1Y can't be "alpha"
    elif y1 is not None and y1 > 100 and new == "G":
        new = "A"
    # If we have NO clean valuation data at all, don't flip to G off price alone
    if new == "G" and fwd_clean is None and evs_clean is None and evb_clean is None:
        return None

    return new if new != old else None


def main():
    src = APP.read_text(encoding="utf-8")
    cos = parse_companies(src)
    print(f"Parsed {len(cos)} companies from app.jsx", file=sys.stderr)

    # Fetch live data concurrently
    results = {}
    targets = [c for c in cos if c["mc"] > 0]
    print(f"Fetching {len(targets)} non-private tickers via bridge...", file=sys.stderr)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(fetch_quote, c["t"]): c["t"] for c in targets}
        for i, fut in enumerate(concurrent.futures.as_completed(futures), 1):
            t = futures[fut]
            results[t] = fut.result()
            if i % 25 == 0:
                print(f"  {i}/{len(targets)}", file=sys.stderr)

    # Apply rule
    diffs = []
    for c in cos:
        q = results.get(c["t"], {})
        new_pc = revise_pc(c, q)
        if new_pc:
            diffs.append({
                "t": c["t"],
                "n": c["n"],
                "l": c["l"],
                "tr": c["tr"],
                "mc": c["mc"],
                "old_pc": c["pc"],
                "new_pc": new_pc,
                "y1": (q.get("returns") or {}).get("y1"),
                "y3": (q.get("returns") or {}).get("y3"),
                "peFwd": q.get("peFwd"),
                "peTtm": q.get("peTtm"),
                "evSales": q.get("evSales"),
                "evEbitda": q.get("evEbitda"),
                "price": q.get("price"),
                "cur": q.get("currency"),
            })

    # Output JSON
    OUT_JSON.write_text(
        json.dumps({"diffs": diffs, "results": results, "companies": cos}, indent=2, default=str),
        encoding="utf-8",
    )
    print(f"\n{len(diffs)} pc-rating changes; wrote {OUT_JSON}", file=sys.stderr)

    # Output markdown diff
    diffs_sorted = sorted(diffs, key=lambda d: -d["mc"])
    md = ["# pc rating revision — rule-based diff", "",
          f"Source: live yfinance bridge.  {len(diffs)} of {len(cos)} names changed.", ""]
    md.append("| Ticker | Name | Tier | Layer | mcap $B | old pc | new pc | 1Y % | 3Y % | Fwd P/E | EV/Sales | EV/EBITDA |")
    md.append("|---|---|---|---|---:|:-:|:-:|---:|---:|---:|---:|---:|")
    def fmt(v, d=1):
        if v is None: return "—"
        return f"{v:.{d}f}"
    for d in diffs_sorted:
        md.append(f"| {d['t']} | {d['n']} | T{d['tr']} | {d['l']} | {d['mc']:.1f} | {d['old_pc']} | **{d['new_pc']}** | {fmt(d['y1'])} | {fmt(d['y3'])} | {fmt(d['peFwd'])} | {fmt(d['evSales'])} | {fmt(d['evEbitda'])} |")
    OUT_DIFF.write_text("\n".join(md), encoding="utf-8")
    print(f"Wrote {OUT_DIFF}", file=sys.stderr)


if __name__ == "__main__":
    main()
