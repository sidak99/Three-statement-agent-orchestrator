"""
Build the Markets-Weekly HTML dashboard.

Reads archive/<friday-date>/digest.json (produced by Step 3-5 of the weekly
routine) and writes archive/<friday-date>/digest.html — standalone HTML,
inline CSS, no build step. Schema is identical to the AI-Daily dashboard so the
two routines stay structurally consistent.

Usage:
    python scripts/build_dashboard.py --date 2026-05-29
"""

from __future__ import annotations

import argparse
import json
import sys
from html import escape
from pathlib import Path
from datetime import datetime


ROOT = Path(__file__).resolve().parents[1]


def load_digest(date: str) -> dict:
    path = ROOT / "archive" / date / "digest.json"
    if not path.exists():
        sys.exit(f"Missing {path}. Write digest.json before building dashboard.")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def render_item(idx: int, item: dict) -> str:
    title = escape(item.get("title", "(untitled)"))
    source = escape(item.get("source", ""))
    pub = escape(item.get("date", ""))
    why = escape(item.get("why_this_matters", ""))
    claim = escape(item.get("key_claim", ""))
    read_through = escape(item.get("read_through", ""))
    theme = escape(item.get("theme", ""))
    url = escape(item.get("url", ""))
    score = item.get("score", "")
    score_html = f'<span class="score">score {score}/15</span>' if score else ""

    return f"""
    <article class="item">
      <div class="item-header">
        <span class="rank">{idx}</span>
        <div class="item-title-wrap">
          <h3>{title}</h3>
          <div class="item-meta">
            <span class="src">{source}</span>
            <span class="dot">·</span>
            <span class="date">{pub}</span>
            {('<span class="dot">·</span><span class="theme">' + theme + '</span>') if theme else ''}
            {score_html}
          </div>
        </div>
      </div>
      <div class="item-body">
        <p><strong>Why this matters:</strong> {why}</p>
        <p><strong>Key claim:</strong> {claim}</p>
        <p class="readthrough"><strong>Read-through:</strong> {read_through}</p>
        {f'<p class="link"><a href="{url}" target="_blank" rel="noopener">{url}</a></p>' if url else ''}
      </div>
    </article>
    """


def render_themes_section(themes_today: list[dict]) -> str:
    if not themes_today:
        return ""
    rows = []
    for t in themes_today:
        name = escape(t.get("name", ""))
        movers = escape(t.get("movers", ""))
        direction = escape(t.get("direction", ""))
        dclass = {"bullish": "bull", "bearish": "bear", "neutral": "neu", "mixed": "neu"}.get(
            t.get("direction", "neutral").lower(), "neu"
        )
        rows.append(
            f"""
            <tr>
              <td class="theme-cell"><span class="theme-pill">{name}</span></td>
              <td class="movers">{movers}</td>
              <td><span class="dir-pill {dclass}">{direction or "—"}</span></td>
            </tr>
            """
        )
    return f"""
    <section class="themes-today">
      <h2>Themes moving this week</h2>
      <table>
        <thead><tr><th>Theme</th><th>What moved</th><th>Net direction</th></tr></thead>
        <tbody>
          {''.join(rows)}
        </tbody>
      </table>
    </section>
    """


def render_ticker_table(tickers: list[dict]) -> str:
    if not tickers:
        return ""
    rows = []
    for t in tickers:
        tk = escape(t.get("ticker", ""))
        direction = escape(t.get("direction", ""))
        dclass = {"long": "bull", "short": "bear", "watch": "neu"}.get(
            t.get("direction", "").lower(), "neu"
        )
        themes = escape(", ".join(t.get("themes", [])))
        rationale = escape(t.get("rationale", ""))
        rows.append(
            f"""
            <tr>
              <td class="ticker-cell"><strong>{tk}</strong></td>
              <td><span class="dir-pill {dclass}">{direction}</span></td>
              <td>{themes}</td>
              <td>{rationale}</td>
            </tr>
            """
        )
    return f"""
    <section class="ticker-footer">
      <h2>Ticker read-throughs</h2>
      <table>
        <thead>
          <tr><th>Ticker</th><th>Direction</th><th>Theme(s)</th><th>Rationale</th></tr>
        </thead>
        <tbody>
          {''.join(rows)}
        </tbody>
      </table>
    </section>
    """


def render_html(digest: dict) -> str:
    date = digest.get("date", "")
    items = digest.get("items", [])
    themes_today = digest.get("themes_today", [])
    tickers = digest.get("ticker_readthroughs", [])
    open_questions = digest.get("open_questions", [])
    sources_scanned = digest.get("sources_scanned", 0)
    items_html = "\n".join(render_item(i + 1, it) for i, it in enumerate(items))

    open_q_html = ""
    if open_questions:
        qs = "".join(f"<li>{escape(q)}</li>" for q in open_questions)
        open_q_html = f"""
        <section class="open-questions">
          <h2>Open questions for next week</h2>
          <ul>{qs}</ul>
        </section>
        """

    nice_date = ""
    try:
        nice_date = datetime.strptime(date, "%Y-%m-%d").strftime("%A, %B %d, %Y")
    except Exception:
        nice_date = date

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Markets-Weekly — {escape(date)}</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  :root {{
    --bg: #fafafa;
    --card: #ffffff;
    --ink: #1a1a1a;
    --muted: #6b7280;
    --line: #e5e7eb;
    --accent: #6d28d9;
    --bull: #047857;
    --bull-bg: #d1fae5;
    --bear: #b91c1c;
    --bear-bg: #fee2e2;
    --neu: #6b7280;
    --neu-bg: #e5e7eb;
    --theme: #0e7490;
    --theme-bg: #cffafe;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--bg); color: var(--ink);
         font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Arial, sans-serif;
         font-size: 15px; line-height: 1.55; }}
  .wrap {{ max-width: 880px; margin: 0 auto; padding: 32px 24px 80px; }}
  header.top {{ border-bottom: 2px solid var(--accent); padding-bottom: 18px; margin-bottom: 28px; }}
  header.top h1 {{ margin: 0 0 6px 0; font-size: 26px; letter-spacing: -0.01em; color: var(--accent); }}
  header.top .sub {{ color: var(--muted); font-size: 13px; }}
  h2 {{ font-size: 17px; margin: 36px 0 14px; padding-bottom: 6px;
        border-bottom: 1px solid var(--line); color: var(--accent); letter-spacing: -0.005em; }}
  .item {{ background: var(--card); border: 1px solid var(--line); border-radius: 8px;
           padding: 16px 18px; margin-bottom: 14px; }}
  .item-header {{ display: flex; gap: 14px; align-items: flex-start; }}
  .rank {{ background: var(--accent); color: white; width: 28px; height: 28px; border-radius: 50%;
           display: inline-flex; align-items: center; justify-content: center; font-weight: 600;
           font-size: 13px; flex-shrink: 0; }}
  .item-title-wrap {{ flex: 1; }}
  .item h3 {{ margin: 2px 0 4px 0; font-size: 16px; line-height: 1.35; }}
  .item-meta {{ color: var(--muted); font-size: 12.5px; display: flex; gap: 6px;
                flex-wrap: wrap; align-items: center; }}
  .dot {{ color: var(--line); }}
  .src {{ font-weight: 500; color: var(--ink); }}
  .theme {{ background: var(--theme-bg); color: var(--theme); padding: 1px 8px;
            border-radius: 10px; font-size: 11.5px; font-weight: 500; }}
  .score {{ margin-left: auto; color: var(--muted); font-size: 11.5px; font-style: italic; }}
  .item-body {{ margin-top: 10px; }}
  .item-body p {{ margin: 6px 0; font-size: 14px; }}
  .item-body strong {{ color: var(--accent); font-weight: 600; }}
  .readthrough {{ background: #f8fafc; padding: 8px 10px; border-left: 3px solid var(--accent);
                  border-radius: 0 4px 4px 0; }}
  .link a {{ color: var(--accent); text-decoration: none; font-size: 12.5px; word-break: break-all; }}
  .link a:hover {{ text-decoration: underline; }}

  table {{ width: 100%; border-collapse: collapse; background: var(--card);
           border: 1px solid var(--line); border-radius: 6px; overflow: hidden; }}
  th, td {{ padding: 9px 12px; text-align: left; font-size: 13.5px;
            border-bottom: 1px solid var(--line); vertical-align: top; }}
  th {{ background: #f3f4f6; font-weight: 600; font-size: 12px; text-transform: uppercase;
        letter-spacing: 0.04em; color: var(--muted); }}
  tr:last-child td {{ border-bottom: none; }}
  .theme-pill {{ background: var(--theme-bg); color: var(--theme); padding: 2px 9px;
                 border-radius: 10px; font-size: 12px; font-weight: 500; }}
  .dir-pill {{ padding: 2px 9px; border-radius: 10px; font-size: 12px; font-weight: 500;
               display: inline-block; }}
  .dir-pill.bull {{ background: var(--bull-bg); color: var(--bull); }}
  .dir-pill.bear {{ background: var(--bear-bg); color: var(--bear); }}
  .dir-pill.neu  {{ background: var(--neu-bg);  color: var(--neu);  }}
  .ticker-cell {{ font-family: ui-monospace, "SF Mono", Consolas, monospace; }}
  .movers {{ color: var(--ink); }}

  .open-questions ul {{ background: var(--card); border: 1px solid var(--line);
                        border-radius: 6px; padding: 12px 16px 12px 32px; margin: 0; }}
  .open-questions li {{ margin: 5px 0; font-size: 13.5px; }}

  .footer {{ margin-top: 56px; padding-top: 18px; border-top: 1px solid var(--line);
             color: var(--muted); font-size: 11.5px; line-height: 1.6; }}
  .footer strong {{ color: var(--ink); }}
</style>
</head>
<body>
  <div class="wrap">
    <header class="top">
      <h1>Markets-Weekly — Top 10 (non-AI markets) for an Equity Investor</h1>
      <div class="sub">{escape(nice_date)} · {len(items)} items · {escape(str(sources_scanned))} sources scanned</div>
    </header>

    {render_themes_section(themes_today)}

    <section class="top-ten">
      <h2>Top 10 items</h2>
      {items_html}
    </section>

    {render_ticker_table(tickers)}

    {open_q_html}

    <div class="footer">
      <strong>Methodology.</strong>
      <strong>Scope:</strong> Non-AI tech, consumer, software (ex-AI), and frontier-industrial developments
      over the past ~7 days. AI-specific items are covered separately by the AI-Daily routine and are
      not duplicated here.
      <strong>Source list:</strong> Tier-1 must-reads scanned in full; Tier 2 scanned for headlines
      relevant to active themes; Tier 3 reviewed on the first-Friday-of-month discovery sweep.
      Paid sources excluded by directive. Full list at <code>sources.yaml</code>.
      <strong>Active themes:</strong> consumer-brand-cycles, glp1-second-order,
      energy-transition-nuclear-fusion, defense-autonomy, software-saas-ex-ai, crypto-stablecoin,
      travel-experiential.
      <strong>Selection:</strong> Each candidate item scored 1-5 on signal (model update), investability
      (public-equity mapability), and durability (one-week news vs framing shift). Top 10 by composite (max 15).
      <strong>Read-throughs:</strong> Tickers named where evidence convergence across active themes supports
      a directional public-equity implication. Single-source ticker calls flagged "watch," not "long/short."
      <strong>Theme docs:</strong> Each kept item is logged in <code>themes/&lt;theme&gt;.md</code> with date,
      source, summary, direction, and tickers — building a chronological evidence chain.
      <strong>Caveats:</strong> Free-source-only constraint; podcast transcripts may be auto-generated
      with errors; ticker read-throughs are research framings not recommendations; private-market signal
      omitted unless it directly informs a public name. Last run: {escape(date)}.
    </div>
  </div>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True, help="YYYY-MM-DD (Friday-dated)")
    args = parser.parse_args()
    digest = load_digest(args.date)
    html = render_html(digest)
    out = ROOT / "archive" / args.date / "digest.html"
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
