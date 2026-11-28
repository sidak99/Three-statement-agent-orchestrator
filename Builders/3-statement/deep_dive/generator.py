"""Top-level Deep Dive Report generator.

Usage:
    from deep_dive.generator import generate_deep_dive
    generate_deep_dive('ONON', research_data=<dict>)

Or via CLI:
    python -m deep_dive.generator ONON

The research_data dict has these keys (each section's content):
    header / products / business_model / industry / growth_strategy /
    operating_drivers / historical_financials / stock_reaction /
    guidance_track_record / scenarios / risks / valuation / future_work

When called without explicit research_data, the generator produces a TEMPLATE
.docx with placeholder TODO bullets in each section. Analyst (or Claude in a
follow-up pass) fills in the actual content.

Output (two files, side by side):
    Alt-Data/Finance/<TICKER>/Research/<YYYY-MM-DD>_<TICKER>_DeepDive.docx
    Alt-Data/Finance/<TICKER>/Research/<YYYY-MM-DD>_research_data.json
        (machine-readable; consumed by Stage 2 BuildTabPlan helper and Stage 5
        forecast-curves helper. Same 12-section structure as the dict.)
"""
from __future__ import annotations
import json
import sys
from pathlib import Path
from datetime import datetime, date
from docx import Document

from .materials_intake import discover_materials, ensure_intake_folder, materials_summary
from . import sections as sec


def _template_research_data(ticker: str) -> dict:
    """Return a template research_data dict with TODO placeholders.

    Used when generator is invoked WITHOUT pre-filled data -- produces a skeleton
    .docx that Claude (in a follow-up pass) or the analyst fills in by editing.
    """
    today = datetime.now().strftime('%Y-%m-%d')
    return {
        'header': {
            'ticker': ticker,
            'company_name': f'[TODO: full company name]',
            'date': today,
            'long_short': 'Long',
            'share_price': '[TODO: $X.XX]',
            'market_cap': '[TODO: $X.XB]',
            'ev': '[TODO: $X.XB]',
            'framework': '[TODO: Compounder / Disruptor / Turnaround / Special situation]',
            'sector_geo': '[TODO: Sector, Geo]',
            'idea_source': '[TODO: IPO / Screen / Conference / Analyst recommendation]',
            'next_earnings': '[TODO: date]',
        },
        'products': [
            {'name': '[TODO: Product 1]', 'description': '[TODO: Description]'},
        ],
        'business_model': {
            'overview': '[TODO: 1-2 paragraph business model overview]',
            'revenue_composition': '[TODO: Revenue % by product/segment/geography]',
            'unit_economics': '[TODO: ARPU, CAC, payback, LTV/CAC, retention rates]',
        },
        'industry': {
            'overview': '[TODO: Industry overview, structure, growth drivers]',
            'market_size': '[TODO: TAM $X.XB, growing at Y% CAGR per source]',
            'competition': [
                {'category': '[TODO: Category 1]', 'analysis': '[TODO: Competitors + dynamics]'},
            ],
            'swot': {
                'strengths': ['[TODO: Strength]'],
                'weaknesses': ['[TODO: Weakness]'],
                'opportunities': ['[TODO: Opportunity]'],
                'threats': ['[TODO: Threat]'],
            },
        },
        'growth_strategy': {
            'overview': '[TODO: Mgmt-stated path forward]',
            'pillars': [
                {'name': '[TODO: Pillar 1]', 'description': '[TODO: Description]'},
            ],
        },
        'operating_drivers': {
            'revenue_formula': '[TODO: Revenue = function of (driver1) x (driver2) x (driver3)]',
            'revenue_drivers': ['[TODO: Driver 1]', '[TODO: Driver 2]'],
            'margin_drivers': ['[TODO: Margin driver 1]'],
        },
        'historical_financials': {
            'commentary': '[TODO: Trajectory commentary]',
            'table': [
                {'Year': 'FY21', 'Revenue': '[TODO]', 'GM%': '[TODO]', 'EBITDA%': '[TODO]', 'FCF': '[TODO]'},
                {'Year': 'FY22', 'Revenue': '[TODO]', 'GM%': '[TODO]', 'EBITDA%': '[TODO]', 'FCF': '[TODO]'},
                {'Year': 'FY23', 'Revenue': '[TODO]', 'GM%': '[TODO]', 'EBITDA%': '[TODO]', 'FCF': '[TODO]'},
                {'Year': 'FY24', 'Revenue': '[TODO]', 'GM%': '[TODO]', 'EBITDA%': '[TODO]', 'FCF': '[TODO]'},
                {'Year': 'FY25', 'Revenue': '[TODO]', 'GM%': '[TODO]', 'EBITDA%': '[TODO]', 'FCF': '[TODO]'},
            ],
        },
        'stock_reaction': [
            {'print_date': '[TODO]', 'quarter': '[TODO Q?-?]', 'one_day': '[TODO ±X%]',
             'five_day': '[TODO ±X%]', 'vs_consensus': '[TODO beat/miss by X%]',
             'vs_guidance': '[TODO beat/miss prior guide by X%]',
             'call_focus': '[TODO key topics from Q&A]',
             'driver': '[TODO what caused the reaction]', 'sources': ['[TODO]']},
        ],
        'guidance_track_record': {
            'commentary': '[TODO: pattern -- serial beat-and-raiser / in-line / aggressive]',
            'table': [
                {'Print': '[TODO]', 'Initial guide': '[TODO]', 'Final actual': '[TODO]', 'Beat (bps)': '[TODO]'},
            ],
            'archetype': '[TODO: Serial beat-and-raiser / In-line / Aggressive]',
        },
        'scenarios': {
            'bull': {
                'thesis': '[TODO: Bull thesis in 1 sentence]',
                'drivers': ['[TODO: Specific named driver 1]', '[TODO: Driver 2]'],
                'numbers': {
                    'FY+1 revenue growth': '[TODO X%]',
                    'FY+3 GM%': '[TODO X%]',
                    'FY+5 EBITDA margin': '[TODO X%]',
                    'Terminal multiple': '[TODO Xx EV/EBITDA]',
                },
                'target_price': '[TODO $X.XX (X% upside)]',
            },
            'base': {
                'thesis': '[TODO: Base thesis = mgmt guide outcome]',
                'drivers': ['[TODO]'],
                'numbers': {'FY+1 revenue growth': '[TODO]'},
                'target_price': '[TODO]',
            },
            'bear': {
                'thesis': '[TODO: Bear thesis]',
                'drivers': ['[TODO: Specific bear driver]'],
                'numbers': {'FY+1 revenue growth': '[TODO]'},
                'target_price': '[TODO]',
            },
        },
        'risks': [
            {'category': 'Competitive', 'risk': '[TODO]', 'description': '[TODO]'},
            {'category': 'Regulatory', 'risk': '[TODO]', 'description': '[TODO]'},
            {'category': 'Secular', 'risk': '[TODO]', 'description': '[TODO]'},
            {'category': 'Execution', 'risk': '[TODO]', 'description': '[TODO]'},
        ],
        'valuation': {
            'summary': '[TODO: Current vs historical multiple, peer relative]',
            'current_multiples': {
                'EV/Sales': '[TODO Xx]',
                'EV/EBITDA': '[TODO Xx]',
                'P/E': '[TODO Xx]',
            },
            'peer_comp_commentary': '[TODO: peer valuation context]',
            'historical_band': '[TODO X-Yx EV/Sales over last 5 years]',
        },
        'future_work': [
            '[TODO: Open question 1 -- needs expert call]',
            '[TODO: Open question 2 -- needs analyst follow-up]',
        ],
        # 'Key investor debate' framing (2026-06-11): one paragraph on what the call hinges on,
        # rendered above the Bull/Bear cases (Base is intentionally omitted — it lives in the model).
        'key_debate': '[TODO: one paragraph -- what the call hinges on (transitory vs structural, '
                      'the single variable that decides bull vs bear)]',
        # Optional quantified driver-sizing table (the analyst does the math). Omit if not yet sized.
        'scenario_sizing': {
            'title': 'Driver sizing -- [key debate]',
            'columns': ['Driver', 'Input', 'Near-term', 'By FY+5', 'Basis'],
            'rows': [['[TODO driver]', '[TODO input]', '[TODO]', '[TODO]', '[TODO basis]']],
            'source': None,
        },
        # Filled in the post-build 'review' pass (phase='review'); None -> forward-reference note.
        'alt_data': None,        # {'prose': str|list, 'figures': [{'path','caption','source'}]}
        'financial_data': None,  # {'scenario_note': str, 'summary_image': path, 'caption', 'source'}
    }


def _verify_rendered(output_path: Path) -> None:
    """Re-read the saved .docx and run a presentation checklist. HARD-RAISE on template
    placeholders that leaked into the report; WARN on residual ALL-CAPS emphasis or
    un-normalized $M/$B magnitudes. Prints the Heading-1 section order for an at-a-glance
    order check. This is the step whose absence let formatting defects ship (2026-06-08)."""
    import re as _re
    from docx import Document as _Doc
    doc = _Doc(str(output_path))
    paras = [p.text for p in doc.paragraphs if p.text.strip()]
    full = '\n'.join(paras)

    # HARD placeholders (from the skeleton template — must never reach a delivered report)
    hard = ['[TODO', 'TODO:', '[analyst', '[ANALYST', 'X% of revenue', '$X.X',
            '±X%', 'Xx EV', '[?]', '???']
    hits = [h for h in hard if h in full]
    if hits:
        raise ValueError(f"[deep_dive verify] HARD FAIL — template placeholders in report: {hits}")

    # Soft: residual ALL-CAPS emphasis (len>=3 alpha, not acronym/ticker, no digit/&//)
    from . import sections as _sec
    shout = sorted({w for w in _re.findall(r'[A-Za-z][A-Za-z&/.\-0-9]*', full)
                    if len(_re.sub(r'[^A-Za-z]', '', w)) >= 3
                    and not any(c.islower() for c in w)
                    and w not in _sec.PRESERVE_ACRONYMS
                    and not _re.search(r'[0-9&/]', w)})
    cur = sorted(set(_re.findall(r'\$\s?\d[\d,\.]*\s?[BMK]\b', full)))
    soft_tbd = 'TBD' in full

    print("  [deep_dive verify] checklist:")
    print(f"    - paragraphs rendered: {len(paras)}")
    headers = [p.text for p in doc.paragraphs if p.style and p.style.name == 'Heading 1' and p.text.strip()]
    print(f"    - section order (H1): {' > '.join(headers)}")
    print(f"    - template placeholders: {'NONE' if not hits else hits}")
    print(f"    - residual ALL-CAPS emphasis: {'NONE' if not shout else shout} "
          f"{'(review: add real acronyms to PRESERVE_ACRONYMS)' if shout else ''}")
    print(f"    - un-normalized $ magnitudes ($M/$B/$K): {'NONE' if not cur else cur}")
    print(f"    - standalone 'TBD': {'present (verify each is an intentional forward ref)' if soft_tbd else 'none'}")
    # Surface every token the de-shout changed so a wrongly-lowercased acronym gets caught
    # (add it to sections.PRESERVE_ACRONYMS). This is the mitigation for the broad de-shout rule.
    if _sec.DESHOUT_LOG:
        changed = sorted({f'{a}->{b}' for a, b in _sec.DESHOUT_LOG})
        print(f"    - de-shouted {len(changed)} token(s) (review for mis-lowercased acronyms): {changed}")
    # Jargon guard: non-obvious acronyms that should be defined on first use. Warn if one
    # appears in the report without its expansion present anywhere (define it via the glossary
    # or spell it out in research_data). Standard finance acronyms are intentionally excluded.
    JARGON = ['TDP', 'TDPs', 'ACV', 'MULO', 'PNOC', 'DBNR', 'NDR', 'GMV', 'ARPU', 'RPO', 'TAM',
              'CFA', 'QSR', 'PMPM', 'MLR', 'NPS', 'BoP', 'EoP']
    gloss = {k.upper() for k in (getattr(_sec, 'GLOSSARY', {}) or {})}
    undef = []
    for j in JARGON:
        if _re.search(rf'(?<![A-Za-z]){_re.escape(j)}(?![A-Za-z])', full):
            # consider defined if its glossary expansion '(J)' pattern appears, or J in glossary
            if f'({j})' not in full and j.upper() not in gloss:
                undef.append(j)
    if undef:
        print(f"    - undefined jargon (define on first use via research_data['glossary']): {sorted(set(undef))}")


def _parse_magnitude(s: str) -> float | None:
    """Parse a $-magnitude string to a common unit ($mn). Handles bn/b/billion,
    mn/m/million, k/thousand, and bare $. Returns None if no number found.
    '$41.4bn' -> 41400.0 ; '$1,408mn' -> 1408.0 ; '$125mn' -> 125.0"""
    import re as _re
    if s is None:
        return None
    txt = str(s).lower().replace(',', '')
    m = _re.search(r'(-?\d+(?:\.\d+)?)', txt)
    if not m:
        return None
    val = float(m.group(1))
    tail = txt[m.end():]
    if _re.match(r'\s*(bn|b\b|billion)', tail):
        return val * 1000.0          # $bn -> $mn
    if _re.match(r'\s*(mn|mm|m\b|million)', tail):
        return val                    # already $mn
    if _re.match(r'\s*(k\b|thousand)', tail):
        return val / 1000.0           # $k -> $mn
    return val                        # bare number — caller's responsibility to keep units consistent


def _parse_pct(s: str) -> float | None:
    """Parse a percent/share string to a fraction. '~14%' -> 0.14 ; '3%' -> 0.03 ;
    '0.14' -> 0.14. Returns None if no number found."""
    import re as _re
    if s is None:
        return None
    m = _re.search(r'(-?\d+(?:\.\d+)?)', str(s).replace(',', ''))
    if not m:
        return None
    val = float(m.group(1))
    return val / 100.0 if '%' in str(s) else (val if val <= 1.0 else val / 100.0)


def _num_in_quote(value: str, quote: str) -> bool:
    """True if the headline number in `value` actually appears in `quote`. Matches the
    numeric core (e.g. '14' from '~14%', '41.4' from '$41.4bn') as a standalone token so
    '3' does not spuriously match '30 states'. The point: a figure's source_quote must
    literally contain the figure — the discipline that catches a number attached to the
    wrong noun."""
    import re as _re
    if not value or not quote:
        return False
    m = _re.search(r'\d+(?:\.\d+)?', str(value).replace(',', ''))
    if not m:
        return False
    core = m.group(0)
    q = str(quote).replace(',', '')
    # standalone number (allow %, $, decimal, but not embedded in a longer number)
    return bool(_re.search(rf'(?<!\d){_re.escape(core)}(?!\d)', q))


def _verify_key_figures(research_data: dict, output_path: Path) -> None:
    """Source-quote ledger gate (2026-06-15). research_data['key_figures'] is a list of
    headline quantitative claims, each:
        {id, label, value, unit?, metric?, source_quote, source_file,
         partition?, qualifier?}
    Plus research_data['key_figure_relations']: arithmetic cross-checks, currently:
        {type:'share_implies_revenue', share, category_size, revenue, tol?}
        (each field is a key_figure id; FAIL if |share*category/revenue - 1| > tol)

    HARD-RAISES when a figure's value is absent from its source_quote, or an arithmetic
    relation breaches tolerance (this is what catches a market-share % attached to the
    wrong noun — see UTZ 14%-vs-3% miss). WARNS on missing source_file, a competition
    partition not summing to ~100%, or a duplicated metric with differing values and no
    distinguishing qualifier. Backward-compatible: no ledger -> WARN + skip."""
    import re as _re
    figs = research_data.get('key_figures')
    print("  [deep_dive key-figure gate]:")
    if not figs:
        print("    - WARN: no 'key_figures' ledger — numeric/source gate SKIPPED. "
              "Populate research_data['key_figures'] so headline numbers are source-checked.")
        return

    by_id = {f.get('id'): f for f in figs if f.get('id')}
    hard_fails: list[str] = []
    warns: list[str] = []

    # 1. Every figure's value must appear in its quoted source sentence.
    for f in figs:
        fid = f.get('id', '?')
        val, quote, src = f.get('value'), f.get('source_quote'), f.get('source_file')
        if not quote:
            hard_fails.append(f"[{fid}] no source_quote (value={val!r})")
        elif not _num_in_quote(val, quote):
            hard_fails.append(f"[{fid}] value {val!r} not found in source_quote: {quote!r}")
        if not src:
            warns.append(f"[{fid}] no source_file cited")

    # 2. Arithmetic relations.
    for rel in (research_data.get('key_figure_relations') or []):
        if rel.get('type') == 'share_implies_revenue':
            sh = by_id.get(rel.get('share'));  cat = by_id.get(rel.get('category_size'))
            rev = by_id.get(rel.get('revenue'))
            tol = float(rel.get('tol', 0.30))
            if not (sh and cat and rev):
                warns.append(f"share_implies_revenue: missing referenced figure(s) {rel}")
                continue
            share = _parse_pct(sh.get('value')); csize = _parse_magnitude(cat.get('value'))
            actual = _parse_magnitude(rev.get('value'))
            if None in (share, csize, actual) or actual == 0:
                warns.append(f"share_implies_revenue: unparseable values {rel}")
                continue
            implied = share * csize
            off = abs(implied / actual - 1.0)
            line = (f"{sh['id']}={share:.1%} x {cat['id']}=${csize:,.0f}mn => implied "
                    f"${implied:,.0f}mn vs {rev['id']} ${actual:,.0f}mn (off {off:.0%}, tol {tol:.0%})")
            if off > tol:
                hard_fails.append(f"share_implies_revenue BREACH: {line}")
            else:
                print(f"    - share_implies_revenue OK: {line}")

    # 3. Partition groups should sum to ~100%.
    parts: dict[str, list] = {}
    for f in figs:
        if f.get('partition'):
            parts.setdefault(f['partition'], []).append(f)
    for pname, members in parts.items():
        total = sum((_parse_pct(m.get('value')) or 0.0) for m in members)
        if abs(total - 1.0) > 0.02:
            warns.append(f"partition '{pname}' sums to {total:.0%} (not ~100%): "
                         f"{[m.get('id') for m in members]}")
        else:
            print(f"    - partition '{pname}' sums to {total:.0%} OK")

    # 4. Same metric, different value, no distinguishing qualifier -> ambiguous label.
    by_metric: dict[str, list] = {}
    for f in figs:
        if f.get('metric'):
            by_metric.setdefault(f['metric'], []).append(f)
    for metric, members in by_metric.items():
        vals = {(_parse_pct(m.get('value')) or _parse_magnitude(m.get('value'))) for m in members}
        if len(vals) > 1 and any(not m.get('qualifier') for m in members):
            warns.append(f"metric '{metric}' has differing values "
                         f"{[m.get('value') for m in members]} — add a 'qualifier' to each "
                         f"(e.g. volume vs dollar share) so they don't read as a contradiction")

    for w in warns:
        print(f"    - WARN: {w}")
    if hard_fails:
        msg = "; ".join(hard_fails)
        raise ValueError(f"[deep_dive key-figure gate] HARD FAIL — {msg}")
    print(f"    - {len(figs)} figure(s) source-checked; "
          f"{len(research_data.get('key_figure_relations') or [])} relation(s); "
          f"{len(warns)} warn(s); 0 hard fail.")


def _verify_stock_reaction_drivers(research_data: dict) -> None:
    """Stock-reaction EXPLANATION gate (2026-06-15, Sid). The stock-reaction section must
    explain the REASON for each move, not just report the %. For any MATERIAL 1-day move the
    entry's `driver` must be a substantive explanation synthesized from beat/miss vs consensus
    + vs prior guidance + Q&A focus + forward guidance/margin commentary + post-earnings news
    — WARN if it is missing, a placeholder, or too thin.

    "Material" is defined RELATIVE TO THE STOCK'S OWN earnings-day volatility (Sid 2026-06-15,
    option b): a move > K_SIGMA × the stock's historical earnings-day 1-day-move stdev. The
    sigma is computed upstream (network) by stock_reaction.compute_earnings_move_sigma and
    stamped onto research_data / each reaction dict; this gate stays offline and reads it.
    Fallbacks: explicit full-history sigma → in-report estimate (≥4 prints) → fixed 5% cutoff
    (when no per-stock sigma is available, or the estimate is degenerate). A low-vol staple
    therefore flags a smaller surprise than a high-vol name — which is the point.

    The rule is drawn from UTZ: the stock fell -12.6% 1-day post Q3-2025 DESPITE an organic
    RAISE + an Adj-EBITDA REAFFIRMATION — so a bare "beat and raised" driver would be flatly
    wrong. The real reasons (2026 EBITDA-margin-expansion walk-back, gross-margin/potato-crop
    quality of the beat, the thin raise, the California/Insignia leverage+communication
    concern) had to be synthesized. When the move CONTRADICTS the headline (down on a raise,
    up on a miss), the driver must reconcile WHY.

    WARN-only (does not block the one-pass auto-gen); surfaced in the verification checklist
    the analyst must read before delivery."""
    import re as _re, statistics as _st
    reactions = research_data.get('stock_reaction') or []
    PLACEHOLDER = ('[todo', 'todo', '[analyst', 'synthesize', '[?]', '???', 'tbd', '[explain')
    K_SIGMA = 1.5        # move > 1.5x the stock's own earnings-day sigma => "material"
    MIN_SIGMA = 0.5      # below this the sigma estimate is degenerate -> use the fixed fallback
    FALLBACK_PCT = 5.0   # fixed cutoff when no usable per-stock sigma

    def _pct(r):
        v = r.get('one_day_pct')
        if isinstance(v, (int, float)):
            return float(v)
        m = _re.search(r'-?\d+(?:\.\d+)?', str(r.get('one_day', '')))
        return float(m.group(0)) if m else None

    # Per-stock earnings-day sigma: explicit full-history value first; else estimate from the
    # report's own moves (needs >=4).
    sigma = research_data.get('earnings_move_sigma')
    if not isinstance(sigma, (int, float)):
        sigma = next((r['earnings_move_sigma'] for r in reactions
                      if isinstance(r.get('earnings_move_sigma'), (int, float))), None)
    sigma_src = 'full-history sigma' if isinstance(sigma, (int, float)) else None
    if not isinstance(sigma, (int, float)):
        report_moves = [m for r in reactions if (m := _pct(r)) is not None]
        if len(report_moves) >= 4:
            sigma = round(_st.pstdev(report_moves), 3)
            sigma_src = 'in-report sigma est.'
    use_relative = isinstance(sigma, (int, float)) and sigma >= MIN_SIGMA
    if use_relative:
        thresh = K_SIGMA * sigma
        basis = f'>{K_SIGMA:g}x {sigma_src}({sigma:.1f}%)={thresh:.1f}%'
    else:
        thresh = FALLBACK_PCT
        basis = f'>={FALLBACK_PCT:g}% (fixed; per-stock sigma unavailable)'

    thin = []
    for r in reactions:
        pct = _pct(r)
        if pct is None or abs(pct) < thresh:
            continue   # not material relative to this stock's earnings-day vol
        driver = str(r.get('driver', '') or '').strip()
        dl = driver.lower()
        is_placeholder = (not driver) or driver.endswith('?') or any(p in dl for p in PLACEHOLDER)
        if is_placeholder or len(driver) < 80:
            thin.append((r.get('print_date', '?'), r.get('quarter', '?'), f'{pct:+.1f}%',
                         (driver[:60] + '…') if len(driver) > 60 else (driver or '(empty)')))
    if thin:
        print(f"  [deep_dive verify] WARN — material stock moves [{basis}] need an EXPLAINED "
              "reaction driver (the WHY: synthesize beat/miss vs cons + vs guide + Q&A focus + "
              "forward guidance/margin commentary + news), not just the %:")
        for d, q, mv, drv in thin:
            print(f"      - {d} ({q}) {mv}: driver too thin -> '{drv}'")
        print("    (cf. UTZ -12.6% 1-day post Q3-2025 DESPITE an organic raise + EBITDA reaffirm — "
              "the driver must reconcile WHY: 2026 margin walk-back / GM-quality / thin raise / leverage.)")


def refresh_live_valuation(ticker: str, research_data: dict) -> None:
    """Live-price refresh (Sid 2026-06-16) for the deep-dive HEADER (share price / market cap /
    EV) AND the price-dependent VALUATION multiples (P/E, EV/EBITDA, EV/Sales) — computed at
    GENERATION TIME from the latest close, so the report never ships a stale hand-typed price
    snapshot. Answers "does mkt cap/EV rely on the latest price?": with this wired, YES.

    Uses the SAME close as the 3-statement model (refresh_stock_prices.fetch_latest_close →
    Model!A2) so the deep dive and the model agree. The valuation multiples are refreshed too
    (not just the header) because the valuation section reads its OWN fields — a header-only
    refresh would leave P/E etc. stale.

    OPT-IN + non-fabricating + backward-compatible: only runs when research_data['live_valuation']
    supplies the price-INDEPENDENT numeric anchors. Absent → no-op (analyst strings untouched).
    Degrades gracefully (keeps authored strings, never crashes/​fabricates) if the fetch fails and
    no price_override is given.

    research_data['live_valuation'] keys ($mn / per-share, all price-independent):
        shares_diluted_m  (required)  -- as-converted share count → mkt cap / EV / P/E
        shares_basic_m    (optional)  -- e.g. Class A, for a second mkt-cap figure
        net_debt_m        (optional, default 0) -- EV = mkt cap + net debt
        fy_label          (optional)  -- labels the multiples (e.g. 'FY26E')
        eps / ebitda_m / sales_m (optional) -- → P/E, EV/EBITDA, EV/Sales
        price_override    (optional)  -- use instead of fetching (offline / intraday)
        basic_label / diluted_label (optional) -- default 'Class A' / 'as-converted'
    """
    lv = research_data.get('live_valuation')
    if not isinstance(lv, dict) or not lv.get('shares_diluted_m'):
        return  # opt-in; no anchors → leave authored strings

    price = lv.get('price_override')
    pdate = None
    if not isinstance(price, (int, float)):
        try:
            import sys as _sys
            _sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            from refresh_stock_prices import fetch_latest_close, YAHOO_TICKER_MAP
            yt = YAHOO_TICKER_MAP.get(ticker.upper(), ticker.upper())
            res = fetch_latest_close(yt)
        except Exception as e:  # noqa: BLE001
            print(f"  [deep_dive] live_valuation: price fetch unavailable ({e}); keeping authored strings.")
            return
        if not res:
            print(f"  [deep_dive] live_valuation: no live price for {ticker}; keeping authored strings.")
            return
        price, pdate = res
    price = float(price)

    def _bn(x: float) -> str:
        return f"${x/1000:.1f}bn" if abs(x) >= 1000 else f"${x:.0f}mn"

    dil = float(lv['shares_diluted_m'])
    nd = float(lv.get('net_debt_m') or 0.0)
    dlabel = lv.get('diluted_label', 'as-converted')
    blabel = lv.get('basic_label', 'Class A')
    mcap_dil = dil * price
    ev = mcap_dil + nd
    asof = f"{pdate} close" if pdate else "manual price"

    if lv.get('shares_basic_m'):
        bas = float(lv['shares_basic_m'])
        mcap_str = f"~{_bn(bas*price)} ({blabel}, {bas:.1f}mn sh); ~{_bn(mcap_dil)} incl. {dlabel} ({dil:.1f}mn)"
    else:
        mcap_str = f"~{_bn(mcap_dil)} ({dlabel}, {dil:.1f}mn sh)"

    hdr = research_data.setdefault('header', {})
    hdr['share_price'] = f"${price:.2f} ({asof})"
    hdr['market_cap'] = mcap_str
    hdr['ev'] = f"~{_bn(ev)} (mkt cap + net debt {_bn(nd)})"

    fy = lv.get('fy_label', '')
    cm = research_data.setdefault('valuation', {}).setdefault('current_multiples', {})
    if lv.get('eps'):
        cm['P/E'] = f"~{price/float(lv['eps']):.1f}x {fy} EPS".strip()
    if lv.get('ebitda_m'):
        cm['EV/EBITDA'] = f"~{ev/float(lv['ebitda_m']):.1f}x {fy} (EV {_bn(ev)} / EBITDA {_bn(float(lv['ebitda_m']))})".strip()
    if lv.get('sales_m'):
        cm['EV/Sales'] = f"~{ev/float(lv['sales_m']):.1f}x {fy} (EV {_bn(ev)} / sales {_bn(float(lv['sales_m']))})".strip()

    print(f"  [deep_dive] live_valuation refreshed: {ticker} ${price:.2f} ({asof}) "
          f"-> mkt cap {_bn(mcap_dil)}, EV {_bn(ev)}"
          + (f", P/E {cm.get('P/E','').strip()}" if lv.get('eps') else ''))


def generate_deep_dive(ticker: str, research_data: dict | None = None,
                      output_path: Path | None = None, phase: str = 'initial') -> Path:
    """Generate the Deep Dive / Initial Review .docx.

    Two-phase deliverable (2026-06-11):
      - phase='initial' (Stage 0b, default): the lean qualitative report produced BEFORE the
        model + alt-data exist. The Alt Data and Financial Data sections render forward-reference
        notes. Output: '<date>_<TICKER>_DeepDive.docx'.
      - phase='review' (post-Stage-7): the SAME report re-rendered once research_data carries the
        alt-data figures + the model Summary-tab image + live peer comps, which fill those
        sections. Output: '<date>_<TICKER>_Initial_Review.docx', titled 'Initial Review'.

    If research_data is None, produces a template skeleton .docx that Claude or the
    analyst fills in. If research_data is provided, produces the fully-populated report.

    Returns the output Path.
    """
    ticker = ticker.upper()
    today = datetime.now().strftime('%Y-%m-%d')
    phase = (phase or 'initial').lower()
    is_review = phase == 'review'
    doc_kind = 'Initial Review' if is_review else 'Deep Dive Report'

    if output_path is None:
        research_dir = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Research')
        research_dir.mkdir(parents=True, exist_ok=True)
        suffix = 'Initial_Review' if is_review else 'DeepDive'
        output_path = research_dir / f'{today}_{ticker}_{suffix}.docx'

    _is_template = research_data is None
    if research_data is None:
        research_data = _template_research_data(ticker)

    # Live-price refresh (2026-06-16): recompute header mkt cap/EV AND price-dependent valuation
    # multiples (P/E, EV/EBITDA, EV/Sales) from the latest close at generation time — opt-in via
    # research_data['live_valuation']. Runs for both phases so the rendered header + valuation are
    # never a stale hand-typed snapshot. No-op (graceful) if no anchors / fetch fails.
    if not _is_template:
        refresh_live_valuation(ticker, research_data)

    # Materials intake
    intake_folder = ensure_intake_folder(ticker)
    materials = discover_materials(ticker)

    # Build the document
    doc = Document()

    # Title page
    title = doc.add_paragraph()
    title_run = title.add_run(f'{ticker} -- {doc_kind}')
    title_run.font.name = sec.FONT_NAME
    title_run.font.size = sec.Pt(24)
    title_run.font.bold = True
    title_run.font.color.rgb = sec.HEADER_COLOR

    subtitle = doc.add_paragraph()
    sub_run = subtitle.add_run(research_data.get('header', {}).get('company_name', ticker))
    sub_run.font.size = sec.Pt(13)
    sub_run.font.italic = True
    sub_run.font.color.rgb = sec.GREY_COLOR

    # Reset per-report state: figure counter + glossary first-use tracking.
    sec.reset_figures()
    sec.set_glossary(research_data.get('glossary'))

    # Page 1 — Investment Update (snapshot + thesis-in-brief + key debate), then TOC.
    sec.section_investment_update(doc, research_data['header'], research_data.get('investment_update'))
    doc.add_page_break()
    sec.add_table_of_contents(doc)
    doc.add_page_break()

    # Section flow (2026-06-11, buyside 'Initial Review' standard — matches the analyst's own
    # MZTI note): the qualitative business description, then the analytical payload grouped
    # together (Key investor debate -> Alt Data -> Financial Data -> Valuation), then the
    # reference appendix (stock reaction, guidance track record) and finally future work.
    #   - Business description
    sec.section_products(doc, research_data['products'])
    sec.section_business_model(doc, research_data['business_model'])
    sec.section_industry(doc, research_data['industry'])
    sec.section_growth_strategy(doc, research_data['growth_strategy'])
    if research_data.get('long_term_targets'):
        sec.section_long_term_targets(doc, research_data['long_term_targets'])
    sec.section_operating_drivers(doc, research_data['operating_drivers'])
    #   - Analytical payload
    sec.section_key_debate(doc, research_data['scenarios'],
                           debate_overview=research_data.get('key_debate'),
                           sizing=research_data.get('scenario_sizing'))
    sec.section_alt_data(doc, research_data.get('alt_data'))
    sec.section_financial_data(doc, research_data.get('financial_data'))
    sec.section_valuation(doc, research_data['valuation'])
    #   - Reference appendix (demoted to the back: interpretation leads, raw history supports)
    sec.section_historical_financials(doc, research_data['historical_financials'])
    sec.section_stock_reaction(doc, research_data['stock_reaction'])
    sec.section_guidance_track_record(doc, research_data['guidance_track_record'])
    # Risk detail folds in here (Bear thesis + SWOT carry the headline risks up front).
    if research_data.get('risks'):
        sec.section_risks(doc, research_data['risks'])
    sec.section_future_work(doc, research_data['future_work'])

    # References / Sources LAST: real sources used (research_data['sources_meta']) + generated
    # date. The proprietary-file enumeration is no longer rendered (see section_sources).
    sec.section_sources(doc, today, materials, research_data.get('sources_meta'))

    # Footer page numbers on every page.
    sec.add_page_numbers(doc)

    doc.save(str(output_path))

    # Post-generation verification (2026-06-08): the gap that let formatting defects ship was
    # never opening the rendered doc. This pass re-reads the saved .docx and prints a checklist;
    # it RAISES on hard failures (placeholder leftovers) and WARNS on soft ones (residual
    # ALL-CAPS emphasis, un-normalized $M/$B) so the analyst reviews before delivering.
    # Skipped for the skeleton-template path (research_data=None), which is MEANT to contain
    # [TODO] placeholders for the analyst to fill.
    if not _is_template:
        _verify_rendered(output_path)
        # Numeric/source-quote gate (2026-06-15): headline figures in research_data['key_figures']
        # are checked against their quoted source AND arithmetic relations (e.g. share x category
        # size vs revenue). Catches a number attached to the wrong noun — the UTZ 14%-vs-3% miss.
        _verify_key_figures(research_data, output_path)
        # Stock-reaction explanation gate (2026-06-15): material moves must EXPLAIN the WHY,
        # not just report the %. Reconcile moves that contradict the headline (cf. UTZ -12.6%
        # post Q3-2025 on a raise). WARN-only — surfaced in the checklist for the analyst.
        _verify_stock_reaction_drivers(research_data)
    else:
        print("  [deep_dive] template skeleton written (verification skipped — fill placeholders).")

    # Persist research_data.json alongside the .docx for Stage 2 + Stage 5 helpers
    # to consume the synthesis without re-reading the .docx. Same 12-section schema.
    # Per [[project-phase4-locked-sequence-2026-05-26]] Step 1.
    json_path = output_path.parent / f'{today}_research_data.json'

    def _json_default(o):
        if isinstance(o, (date, datetime)):
            return o.isoformat()
        if hasattr(o, '__dict__'):
            return o.__dict__
        return str(o)

    json_path.write_text(
        json.dumps(research_data, indent=2, default=_json_default, ensure_ascii=False),
        encoding='utf-8',
    )

    return output_path


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python -m deep_dive.generator <TICKER> [--phase initial|review]")
        sys.exit(1)
    ticker = sys.argv[1].upper()
    phase = 'review' if '--phase' in sys.argv and 'review' in sys.argv else 'initial'
    out = generate_deep_dive(ticker, phase=phase)
    print(f"Generated template at: {out}")
    print(f"Open in Word and fill in TODO sections, or invoke /build_ticker {ticker} to "
          f"auto-populate from research.")
