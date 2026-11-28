"""Render the multiple-grounded reconciliation table as HTML + a compact markdown summary.

Input: docs/glp1/multiple_recon.json (from multiple_recon.py)
Output:
- docs/glp1/multiple_recon.html (sortable HTML; mismatches highlighted)
- docs/glp1/multiple_recon.md (compact markdown for the chat)

Reading order: mismatches first, sorted by |z|.
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA = ROOT / 'docs' / 'glp1' / 'multiple_recon.json'
HTML_OUT = ROOT / 'docs' / 'glp1' / 'multiple_recon.html'
MD_OUT = ROOT / 'docs' / 'glp1' / 'multiple_recon.md'

# Also copy HTML to static/ for in-browser preview
PREVIEW_OUT = ROOT / 'static' / 'multiple-recon-preview.html'

with DATA.open('r', encoding='utf-8') as f:
    rows = json.load(f)

RATING_LABEL = {'G': 'Alpha', 'A': 'Partial', 'R': 'Priced', 'S': 'N/A', 'P': 'Private', None: '—'}
RATING_COLOR = {'G': 'emerald', 'A': 'amber', 'R': 'rose', 'S': 'slate', 'P': 'zinc', None: 'slate'}


def chip(code, color_override=None):
    color = color_override or RATING_COLOR.get(code, 'slate')
    label = RATING_LABEL.get(code, '—')
    return (f'<span class="inline-flex items-center justify-center min-w-[58px] px-2 py-0.5 rounded text-[10px] font-mono '
            f'bg-{color}-500/15 text-{color}-400 border border-{color}-500/40">{label}</span>')


def num(v, fmt='{:.2f}'):
    if v is None:
        return '<span class="text-slate-600">—</span>'
    try:
        return fmt.format(float(v))
    except Exception:
        return str(v)


def z_color(z):
    if z is None:
        return 'text-slate-600'
    if z >= 0:
        return 'text-emerald-400'
    if z <= -1:
        return 'text-rose-400'
    return 'text-amber-400'


# Sort: mismatches first (by |z| desc), then matches (by z asc)
def sort_key(r):
    z = r.get('ps_zscore')
    if r.get('mismatch') and z is not None:
        return (0, -abs(z))
    if z is not None:
        return (1, z)
    return (2, 0)

rows_sorted = sorted(rows, key=sort_key)
mismatches = [r for r in rows_sorted if r.get('mismatch')]
errors = [r for r in rows if r.get('error') and not r.get('ps_zscore')]

# Stats
n_total = len(rows)
n_with_z = sum(1 for r in rows if r.get('ps_zscore') is not None)
n_mismatch = sum(1 for r in rows if r.get('mismatch'))
n_algo_G = sum(1 for r in rows if r.get('pi_algo') == 'G')
n_algo_R = sum(1 for r in rows if r.get('pi_algo') == 'R')
n_algo_A = sum(1 for r in rows if r.get('pi_algo') == 'A')

# Mismatch direction tallies
n_over_priced = sum(1 for r in mismatches if r['pi'] in ('G', 'A') and r['pi_algo'] == 'R')  # I had Alpha/Partial, multi says Priced
n_under_priced = sum(1 for r in mismatches if r['pi'] in ('R', 'A') and r['pi_algo'] == 'G')  # I had Priced/Partial, multi says Alpha


# ============ HTML ============
def row_html(r):
    t = r['ticker']
    is_mm = r.get('mismatch')
    row_class = 'bg-rose-500/5' if is_mm else ''
    cur = r.get('current') or {}
    psttm = cur.get('psTtm')
    evs = cur.get('evSales')
    pefwd = cur.get('peFwd')
    return f'''<tr class="{row_class} hover:bg-slate-800/30">
  <td class="px-3 py-2 font-mono font-semibold text-slate-100">{t}</td>
  <td class="px-3 py-2 text-slate-200">{r['name']}</td>
  <td class="px-2 py-2 text-center text-[10px] text-slate-400">{r['layer']}</td>
  <td class="px-2 py-2 text-center">{chip(r['imp'])}</td>
  <td class="px-2 py-2 text-center">{chip(r['pi'])}</td>
  <td class="px-2 py-2 text-center">{chip(r.get('pi_algo'))}</td>
  <td class="px-2 py-2 text-center font-mono text-[11px] {z_color(r.get('ps_zscore'))}">{num(r.get('ps_zscore'), '{:+.2f}')}</td>
  <td class="px-2 py-2 text-right text-[11px] text-slate-300">{num(psttm)}</td>
  <td class="px-2 py-2 text-right text-[11px] text-slate-300">{num(r.get('ps_mean_5y'))}</td>
  <td class="px-2 py-2 text-right text-[11px] text-slate-300">{num(pefwd, '{:.1f}')}</td>
  <td class="px-2 py-2 text-right text-[11px] text-slate-300">{num(evs)}</td>
  <td class="px-2 py-2 text-[10px] text-slate-500">{'⚠️ ' + r.get('error', '') if r.get('error') else ''}</td>
</tr>'''


body_rows = '\n'.join(row_html(r) for r in rows_sorted)

html = f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>GLP-1 Short Screen — Multiple Reconciliation 2026-05-19</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <style>body {{ margin: 0; background: #020617; color: #f1f5f9; font-family: system-ui, -apple-system, sans-serif; }}</style>
</head>
<body class="min-h-screen bg-slate-950 text-slate-100">
<div class="max-w-[1500px] mx-auto px-6 py-6">

  <div class="border-b border-slate-800 pb-4 mb-6">
    <div class="text-[10px] uppercase tracking-widest text-emerald-400 mb-1">Multiple Reconciliation · 2026-05-19</div>
    <h1 class="text-2xl font-bold tracking-tight">My qualitative `pi` rating vs. multiple-grounded `pi` rating</h1>
    <p class="text-sm text-slate-400 mt-2 max-w-3xl">
      Method: pull each ticker's current P/S TTM and approximate 5y annual P/S history (year-end price × current shares ÷ FY revenue).
      Compute z-score: z = (current − 5y mean) / 5y std.
      Re-rate <code>pi</code>: z ≥ 0 → 🟢 Alpha (de-rate ahead) · −1 &lt; z &lt; 0 → 🟡 Partial · z ≤ −1 → 🔴 Priced (trough).
    </p>
  </div>

  <div class="grid grid-cols-2 md:grid-cols-5 gap-2 mb-6">
    <div class="bg-slate-800/40 border border-slate-700/40 rounded-md px-3 py-2">
      <div class="text-[10px] uppercase tracking-wide text-slate-500">Total names</div>
      <div class="text-lg font-bold">{n_total}</div>
    </div>
    <div class="bg-emerald-500/10 border border-emerald-500/30 rounded-md px-3 py-2">
      <div class="text-[10px] uppercase tracking-wide text-emerald-400">Algo Alpha (G)</div>
      <div class="text-lg font-bold text-emerald-300">{n_algo_G}</div>
    </div>
    <div class="bg-amber-500/10 border border-amber-500/30 rounded-md px-3 py-2">
      <div class="text-[10px] uppercase tracking-wide text-amber-400">Algo Partial (A)</div>
      <div class="text-lg font-bold text-amber-300">{n_algo_A}</div>
    </div>
    <div class="bg-rose-500/10 border border-rose-500/30 rounded-md px-3 py-2">
      <div class="text-[10px] uppercase tracking-wide text-rose-400">Algo Priced (R)</div>
      <div class="text-lg font-bold text-rose-300">{n_algo_R}</div>
    </div>
    <div class="bg-slate-800/40 border border-rose-500/30 rounded-md px-3 py-2">
      <div class="text-[10px] uppercase tracking-wide text-rose-400">Mismatches</div>
      <div class="text-lg font-bold text-rose-300">{n_mismatch}</div>
    </div>
  </div>

  <div class="bg-slate-900/40 border border-slate-800 rounded-md p-3 mb-6">
    <div class="text-[10px] uppercase tracking-wide text-slate-500 mb-1">Mismatch direction</div>
    <div class="grid grid-cols-2 gap-3 text-[11px] text-slate-300">
      <div>
        <span class="text-rose-300 font-semibold">{n_over_priced}</span> names I rated <span class="font-mono">G/A</span> but multiple says <span class="font-mono text-rose-400">R Priced</span> →
        the market <em>has</em> already discounted these. Likely <strong>not great shorts</strong>.
      </div>
      <div>
        <span class="text-emerald-300 font-semibold">{n_under_priced}</span> names I rated <span class="font-mono">R/A</span> but multiple says <span class="font-mono text-emerald-400">G Alpha</span> →
        the multiple has NOT compressed; <strong>de-rate may still be ahead</strong>.
      </div>
    </div>
  </div>

  <div class="bg-slate-900/30 border border-slate-800 rounded-md overflow-hidden">
    <div class="overflow-x-auto">
      <table class="w-full text-xs">
        <thead class="bg-slate-800/30 text-[10px] uppercase tracking-wider text-slate-500">
          <tr>
            <th class="px-3 py-2 text-left">Ticker</th>
            <th class="px-3 py-2 text-left">Name</th>
            <th class="px-2 py-2 text-center">Layer</th>
            <th class="px-2 py-2 text-center">Impact</th>
            <th class="px-2 py-2 text-center">My pi</th>
            <th class="px-2 py-2 text-center">Algo pi</th>
            <th class="px-2 py-2 text-center">Z-score</th>
            <th class="px-2 py-2 text-right">P/S TTM</th>
            <th class="px-2 py-2 text-right">P/S 5y avg</th>
            <th class="px-2 py-2 text-right">Fwd P/E</th>
            <th class="px-2 py-2 text-right">EV/Sales</th>
            <th class="px-2 py-2 text-left">Note</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-800/60">
          {body_rows}
        </tbody>
      </table>
    </div>
  </div>

  <div class="mt-6 bg-slate-900/40 border border-slate-800 rounded-md p-4 text-[11px] text-slate-400">
    <div class="text-slate-300 font-semibold mb-2">Method notes</div>
    <ul class="list-disc pl-5 space-y-1">
      <li><strong>Approximation</strong>: historical P/S uses current shares × historical year-end price ÷ FY revenue. Introduces noise for names with material share-count changes over 5y (dilution, buybacks). Flag in errors column if extreme.</li>
      <li><strong>Baseline window</strong>: ~5y (typical yfinance income_stmt depth). For names with pre-GLP-1 era prior to 2022, this captures the right pre-thesis baseline.</li>
      <li><strong>Why P/S not P/E</strong>: GLP-1 names often have cyclical earnings; P/S is more stable across cycles for z-score work. Fwd P/E + EV/Sales shown for additional context.</li>
      <li><strong>Thresholds</strong>: z ≥ 0 → Alpha (multi at/above historical avg); −1 &lt; z &lt; 0 → Partial; z ≤ −1 → Priced (1σ+ below avg). Adjust thresholds if too harsh/lenient.</li>
      <li><strong>Errors</strong> column: tickers with insufficient history, no income statement, or no shares outstanding from yfinance — fall back to qualitative rating.</li>
    </ul>
  </div>
</div>
</body>
</html>
'''

HTML_OUT.write_text(html, encoding='utf-8')
PREVIEW_OUT.write_text(html, encoding='utf-8')

# ============ Markdown summary ============
md_lines = []
md_lines.append('# GLP-1 Short Screen — Multiple Reconciliation (2026-05-19)\n')
md_lines.append(f'**{n_total}** tickers · **{n_with_z}** with z-score · **{n_mismatch}** mismatches between qualitative and multiple-based `pi`.\n')
md_lines.append(f'Algorithmic pi distribution: 🟢 **{n_algo_G}** Alpha · 🟡 **{n_algo_A}** Partial · 🔴 **{n_algo_R}** Priced.\n')
md_lines.append('---\n')

md_lines.append('## Direction of mismatch\n')
md_lines.append(f'- 🔴→{n_over_priced} names I rated Alpha/Partial but multiple says **Priced** (1σ+ below historical avg). The de-rate already happened — these are NOT great shorts.\n')
md_lines.append(f'- 🟢→{n_under_priced} names I rated Priced/Partial but multiple says **Alpha** (at/above historical avg). De-rate may still be ahead.\n')
md_lines.append('\n')

# Top mismatches I should revisit
md_lines.append('## Top mismatches sorted by |z|\n')
md_lines.append('| Ticker | Name | My `pi` | Algo `pi` | z | P/S TTM | P/S 5y avg | Direction |\n')
md_lines.append('|---|---|---|---|---:|---:|---:|---|\n')
for r in mismatches[:25]:
    z = r.get('ps_zscore') or 0
    psttm = r.get('current', {}).get('psTtm') or 0
    psmean = r.get('ps_mean_5y') or 0
    direction = (
        '🔴 already priced' if r['pi'] in ('G', 'A') and r['pi_algo'] == 'R'
        else '🟢 unpriced' if r['pi'] in ('R', 'A') and r['pi_algo'] == 'G'
        else '↔'
    )
    md_lines.append(
        f'| `{r["ticker"]}` | {r["name"]} | {RATING_LABEL[r["pi"]]} | **{RATING_LABEL[r["pi_algo"]]}** | '
        f'{z:+.2f} | {psttm:.2f} | {psmean:.2f} | {direction} |\n'
    )

# Errors
if errors:
    md_lines.append('\n## Errors (no z-score available)\n')
    for r in errors:
        md_lines.append(f'- `{r["ticker"]}` — {r["name"]}: {r.get("error", "unknown")}\n')

MD_OUT.write_text(''.join(md_lines), encoding='utf-8')

print(f'Wrote {HTML_OUT}')
print(f'Wrote {PREVIEW_OUT}')
print(f'Wrote {MD_OUT}')
print(f'Open: http://127.0.0.1:5000/static/multiple-recon-preview.html')
