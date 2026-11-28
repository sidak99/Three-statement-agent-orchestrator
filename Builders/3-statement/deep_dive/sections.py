"""Deep Dive Report section renderers.

Each function builds a section of the .docx, matching the user's reference style
(MDB / FIGMA / JFROG at Alt-Data/Initiation Report/References/).

Style conventions:
- Data-dense: every quantitative claim cited with source
- ~5-7 pages dense (13-15K chars total)
- Calibri 11pt body, Calibri 14pt section headers
- Tables for historical financials
- No investment summary section (per user direction 2026-05-16)
"""
from __future__ import annotations
import re
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from typing import Any
from datetime import datetime


# ---- Style helpers ----

# House font (2026-06-08: Times New Roman to match the institutional initiation references
# at Alt-Data/Initiation Report/References/; the initiating-coverage skill default).
FONT_NAME = 'Times New Roman'

HEADER_COLOR = RGBColor(0x1F, 0x4E, 0x79)  # Dark blue
ORANGE_COLOR = RGBColor(0xFF, 0xC0, 0x00)  # Mgmt guidance
GREEN_COLOR = RGBColor(0x00, 0x80, 0x00)   # Consensus
RED_COLOR = RGBColor(0xC0, 0x00, 0x00)     # Risk / warning
GREY_COLOR = RGBColor(0x80, 0x80, 0x80)


# =====================================================================================
# PROFESSIONAL-FORMATTING NORMALIZERS (2026-06-08, generic — applied to ALL deep dives)
# -------------------------------------------------------------------------------------
# Expert equity-research style: no ALL-CAPS shouting for emphasis, magnitudes as
# $Xbn/$Xmn/$Xk, real em-dashes. These run at RENDER time on every body/bullet/cell
# string so a report is consistently presentable regardless of how the source
# research_data was phrased. See build_ticker_skill.md "Deep Dive formatting standard".
# =====================================================================================

# Curated PRESERVE set — acronyms / tickers / units that are legitimately upper-case and
# must NOT be de-shouted. EXTENSIBLE: when the post-generation verification prints a
# de-shouted token that is actually an acronym/proper-noun (e.g. ALDI), add it here.
PRESERVE_ACRONYMS = {
    # Financial / accounting
    'GM', 'GP', 'EBIT', 'EBITDA', 'NI', 'EPS', 'FCF', 'FCFF', 'DCF', 'WACC', 'ETR', 'SBC',
    'EV', 'NOPAT', 'TTM', 'YTD', 'YoY', 'QoQ', 'CAGR', 'PF', 'LT', 'ST', 'WC', 'PNOC',
    'NPV', 'IRR', 'ROIC', 'ROE', 'ROA', 'DSO', 'DIO', 'DPO', 'COGS', 'OPEX', 'CAPEX', 'NOL',
    'AR', 'AP', 'DTL', 'DTA', 'AOCI', 'NCI', 'PPA', 'PP&E', 'SG&A', 'R&D', 'D&A', 'P&L',
    # Statements / audit / model
    'BS', 'CF', 'IS', 'KPI', 'VA', 'SCH', 'KV', 'NMV', 'REC', 'SG',
    # Reporting / guidance
    'FY', 'FX', 'M&A', 'IPO', 'LTO', 'LSD', 'MSD', 'HSD', 'ARR', 'NRR', 'DBNR', 'RPO',
    'TAM', 'SAM', 'TDP', 'ACV', 'MULO', 'NPS', 'DPS', 'TSA', 'GAAP', 'IFRS',
    # Roles / orgs / regulators
    'CEO', 'CFO', 'COO', 'CIO', 'CTO', 'CMO', 'EXL', 'PDF', 'IC', 'IR', 'IT', 'HR', 'ERG', 'FDA', 'EPA', 'SEC',
    'ESG', 'DEI', 'SWOT', 'AOP', 'IBP', 'ERP', 'SAP', 'TMS', 'MRP', 'OEE', 'OET', '3PL',
    # Sector / macro
    'CPG', 'QSR', 'DTC', 'GLP', 'MAHA', 'GDP', 'SOFR', 'UST', 'PL', 'US', 'USA', 'UK',
    'EU', 'EMEA', 'APAC', 'USD', 'EUR', 'GBP', 'JPY', 'CHF', 'CDSOA', 'RBO', 'RDI',
    'FS', 'PY', 'PR', 'TBD', 'ROI', 'VP', 'CSCO', 'EDGAR', 'CIK', 'SKU', 'SKUs',
    'BBQ', 'CFI', 'CFO', 'CFF', 'ND', 'OCF', 'OI', 'TSR', 'PNOC',
    # Tech / mobility
    'GPS', 'IP', 'NYC', 'SUV', 'LTV', 'IoT', 'ADA', 'ASC', 'MAAU', 'TVD', 'EBike', 'EV',
    # Consumer electronics / semiconductors
    'NAND', 'DRAM', 'DDR', 'DDR4', 'DDR5', 'HBM', 'AV', 'ASP', 'BOM', 'SoC', 'OEM', 'ODM',
    'RF', 'CES', 'GPU', 'CPU', 'TV', 'WiFi',
    # Media / brand proper nouns
    'CNBC', 'JUMP', 'LIME',
    # Brand / proper-noun all-caps that recur
    'ALDI', 'IFF', 'HEB', 'BJ', 'CFA', 'OG', 'BWW', 'TR', 'NY', 'SS', 'HH',
    # Sell-side broker shorthand (recurs in sizing-table 'basis' + scenario prose; all-caps forms
    # must not be de-shouted, e.g. 'MS/JPM/GS' -> 'Ms/jpm/gs'). 2026-06-11.
    'MS', 'JPM', 'GS', 'UBS', 'RBC', 'BMO', 'KBW', 'BTIG', 'TD', 'BNP', 'HSBC', 'JEF', 'WFC',
    'BAML', 'CITI', 'DA', 'RJ', 'WB', 'CS', 'DB', 'BARC',
    # Tickers (extend per ticker)
    'MZTI', 'LANC', 'KTB', 'ETSY', 'ONON', 'BIRK', 'PUIG', 'SPOT', 'WWW', 'NVDA', 'HUBS',
    'MNDY', 'GTLB', 'EBAY', 'RBLX', 'SNOW', 'MKC', 'HRL', 'CPB', 'GIS', 'SJM', 'FLO',
    'LW', 'BGS', 'NKE', 'LULU', 'DECK', 'CROX', 'LEVI', 'VFC', 'PVH', 'HBI', 'GIL',
    'UTZ', 'CAG', 'CALM', 'HSY', 'KHC', 'JJSF', 'SMPL',
    # Healthcare / managed-care (UNH build 2026-06-11)
    'UNH', 'UHC', 'UHG', 'ELV', 'HUM', 'CVS', 'CI', 'CNC', 'MOH',
    'CMS', 'CMS-HCC', 'DOJ', 'IRS', 'OIG', 'FTC', 'HHS', 'WSJ',
    'MA', 'MLR', 'MCR', 'RAF', 'VBC', 'PMPM', 'AEP', 'PDR', 'IRA', 'RADV', 'CIA',
    'PBM', 'IBNR', 'DCP', 'FCA', 'RCM', 'ACA', 'HMO', 'PPO', 'SNF', 'EMR', 'EHR',
    'LTSS', 'PYD', 'BCBS', 'NHE', 'AUM', 'ASC', 'ASCs', 'OTC', 'CMMI', 'AI', 'DNA',
    # Orgs / conferences / structure / brands / geos that recur (UTZ + peers)
    'NYSE', 'LLC', 'SPAC', 'ICR', 'CAGNY', 'RMT', 'TGI', 'TORTIYAHS', 'SNAP', 'TRA',
    'MD', 'DC', 'CA', 'FL', 'IO', 'DSD', 'DTW', 'BFY',
    # Industrial / power (GEV build 2026-06-16): tickers + domain acronyms
    'GEV', 'GE', 'ETN', 'RTX', 'HON', 'PH', 'CAT', 'LMT', 'ABB', 'SE',
    'HVDC', 'LM', 'SMR', 'BWRX', 'OEM', 'HA', 'GW', 'TWh', 'ROU',
}

_TOKEN_RE = re.compile(r'[A-Za-z][A-Za-z&/.\-0-9]*')

# Every token the de-shout changes is logged here so the post-generation verification can
# surface it for review (catches a real acronym wrongly lowercased -> add it to PRESERVE).
DESHOUT_LOG: set[tuple[str, str]] = set()


def _deshout(text: str) -> str:
    """Lowercase ALL-CAPS emphasis words (TOTAL, AND, NEGATIVE, KEY, VOLUME-LED) to professional
    case while preserving real acronyms/tickers. Compound tokens are sub-tokenized on
    hyphens/slashes/dots so each part is judged independently — 'LSD-MSD' and 'D.A.' and
    'MKC/HRL/CPB' survive, 'VOLUME-LED' lowercases. Any token containing a digit or '&' is
    acronym-shaped (GLP-1, S/4HANA, SG&A, 3PL) and kept whole. Tokens with a lowercase letter
    are not shouting and left untouched. Every change is logged to DESHOUT_LOG for review."""
    if not text:
        return text

    def _word(seg: str, capitalize: bool) -> str:
        if len(seg) < 2 or seg in PRESERVE_ACRONYMS:
            return seg
        low = seg.lower()
        return (low[:1].upper() + low[1:]) if capitalize else low

    def repl(m: re.Match) -> str:
        w = m.group(0)
        if re.search(r'[0-9&]', w):
            return w                                   # acronym-shaped (digit/&) -> keep whole
        if any(c.islower() for c in w):
            return w                                   # has lowercase -> not shouting
        if w in PRESERVE_ACRONYMS:
            return w
        prefix = text[:m.start()].rstrip()
        sentence_initial = (prefix == '' or prefix[-1] in '.!?:\n••')
        parts = re.split(r'([^A-Za-z]+)', w)           # keep separators
        out, first_alpha = [], True
        for seg in parts:
            if seg and seg[0].isalpha():
                out.append(_word(seg, sentence_initial and first_alpha))
                first_alpha = False
            else:
                out.append(seg)
        result = ''.join(out)
        if result != w:
            DESHOUT_LOG.add((w, result))
        return result

    return _TOKEN_RE.sub(repl, text)


def _normalize_currency(text: str) -> str:
    """$2.94B -> $2.94bn, $400M -> $400mn, $5K -> $5k (currency magnitudes only; a digit must
    precede the suffix so bare 'M shares' / 'B units' style counts are left alone)."""
    if not text:
        return text
    text = re.sub(r'(\$\s?\d[\d,\.]*)\s?B\b', r'\1bn', text)
    text = re.sub(r'(\$\s?\d[\d,\.]*)\s?M\b', r'\1mn', text)
    text = re.sub(r'(\$\s?\d[\d,\.]*)\s?K\b', r'\1k', text)
    return text


def _emdash(text: str) -> str:
    """Literal ' -- ' / '--' -> em-dash; ' - ' between words left as-is (ranges/hyphens)."""
    if not text:
        return text
    return text.replace(' -- ', ' — ').replace('--', '—')


# Define-on-first-use glossary (2026-06-08). research_data['glossary'] = {ACRONYM: full term}.
# The FIRST time an acronym appears in the rendered report it is expanded to
# 'full term (ACRONYM)'; later uses keep the bare acronym. This enforces the rule that a
# reader never meets an undefined acronym. Standard finance acronyms an equity investor knows
# (EBITDA, FCF, EPS, SG&A, M&A, DCF, WACC) should NOT be put in the glossary. Keys are
# auto-added to PRESERVE_ACRONYMS so de-shout never lowercases them.
GLOSSARY: dict[str, str] = {}
_GLOSSARY_SEEN: set[str] = set()


def set_glossary(g: dict | None):
    GLOSSARY.clear()
    _GLOSSARY_SEEN.clear()
    if g:
        GLOSSARY.update(g)
        PRESERVE_ACRONYMS.update(g.keys())


def _expand_glossary(text: str) -> str:
    if not GLOSSARY or not text:
        return text
    for acro, full in GLOSSARY.items():
        if acro in _GLOSSARY_SEEN:
            continue
        # word-boundary, not already followed by '(' (already expanded), case-sensitive
        pat = re.compile(rf'(?<![A-Za-z]){re.escape(acro)}(?![A-Za-z])(?!\s*\()')
        m = pat.search(text)
        if m:
            text = text[:m.start()] + f'{full} ({acro})' + text[m.end():]
            _GLOSSARY_SEEN.add(acro)
    return text


def _clean(text: str) -> str:
    """Master presentation normalizer applied to every rendered string (in reading order, so
    glossary first-use expansion is correct)."""
    return _expand_glossary(_emdash(_normalize_currency(_deshout(str(text)))))


def add_section_header(doc: Document, text: str, level: int = 1):
    """Add a styled section header using a real Word Heading style (so the TOC field can
    auto-populate), then override the run font to the house style (Calibri, dark blue)."""
    try:
        p = doc.add_paragraph(style=f'Heading {1 if level == 1 else 2}')
    except KeyError:
        p = doc.add_paragraph()
    run = p.add_run(_clean(text))
    run.font.name = FONT_NAME
    run.font.size = Pt(14 if level == 1 else 12)
    run.font.bold = True
    run.font.color.rgb = HEADER_COLOR


def add_body(doc: Document, text: str, italic: bool = False, bold: bool = False, size: int = 11):
    """Add a body paragraph with consistent style."""
    p = doc.add_paragraph()
    run = p.add_run(_clean(text))
    run.font.name = FONT_NAME
    run.font.size = Pt(size)
    run.font.italic = italic
    run.font.bold = bold


_LEAD_RE = re.compile(r'^(.{2,75}?):\s+(.*)', re.DOTALL)


def add_body_with_bold_lead(doc: Document, text: str, size: int = 11):
    """Render a 'Label: rest-of-sentence' paragraph with the label (through the colon) BOLD.
    Falls back to a plain body paragraph when there is no short leading label. Generic — used
    for Products, growth pillars, competition, risks, and any 'Term: detail' body line."""
    cleaned = _clean(text)
    m = _LEAD_RE.match(cleaned)
    # Only treat as a label if the lead-in has no sentence-ending punctuation (a real label,
    # not the first clause of a long sentence that happens to contain a colon).
    if not m or any(ch in m.group(1) for ch in '.!?'):
        return add_body(doc, text, size=size)
    p = doc.add_paragraph()
    lead = p.add_run(m.group(1) + ':')
    lead.font.name = FONT_NAME; lead.font.size = Pt(size); lead.font.bold = True
    rest = p.add_run(' ' + m.group(2))
    rest.font.name = FONT_NAME; rest.font.size = Pt(size)
    return p


def add_bullet(doc: Document, text: str, level: int = 0, bold_lead: bool = False):
    """Add a bulleted list item. bold_lead=True bolds a leading 'Label:' segment."""
    cleaned = _clean(text)
    p = doc.add_paragraph(style='List Bullet')
    if level > 0:
        p.paragraph_format.left_indent = Inches(0.25 * level)
    m = _LEAD_RE.match(cleaned) if bold_lead else None
    if m and not any(ch in m.group(1) for ch in '.!?'):
        lead = p.add_run(m.group(1) + ':')
        lead.font.name = FONT_NAME; lead.font.size = Pt(11); lead.font.bold = True
        rest = p.add_run(' ' + m.group(2))
        rest.font.name = FONT_NAME; rest.font.size = Pt(11)
    else:
        run = p.add_run(cleaned)
        run.font.name = FONT_NAME; run.font.size = Pt(11)
    return p


def add_citation(doc: Document, text: str):
    """Add a small grey citation/source line."""
    p = doc.add_paragraph()
    run = p.add_run(_clean(text))
    run.font.name = FONT_NAME
    run.font.size = Pt(9)
    run.font.italic = True
    run.font.color.rgb = GREY_COLOR


# ---- Section builders (filled by generator using research data) ----

def section_investment_update(doc: Document, header: dict, iu: dict | None):
    """Page 1 — 'Investment Update': the snapshot box + thesis-in-brief + the one key debate.
    Institutional initiation convention (the most important page). iu (research_data
    ['investment_update']) carries {'thesis_in_brief': [bullets], 'key_debate': str}. Falls back
    gracefully to just the snapshot when iu is absent."""
    add_section_header(doc, 'Investment update')
    # Snapshot table from the header fields
    section_header_block(doc, header)
    iu = iu or {}
    if iu.get('thesis_in_brief'):
        add_section_header(doc, 'Thesis in brief', level=2)
        tib = iu['thesis_in_brief']
        if isinstance(tib, str):
            add_body(doc, tib)
        else:
            for b in tib:
                add_bullet(doc, b, bold_lead=True)
    if iu.get('key_debate'):
        add_section_header(doc, 'The key debate', level=2)
        _body_or_bullets(doc, iu['key_debate'])


def section_header_block(doc: Document, ctx: dict):
    """Top header table -- ticker, date, mkt cap, sector, framework etc.

    ctx keys: ticker, company_name, date, share_price, market_cap, ev, framework,
              sector_geo, idea_source, next_earnings.
    """
    table = doc.add_table(rows=6, cols=4)
    table.style = 'Light Grid Accent 1'
    rows_data = [
        ('Company Name', ctx.get('company_name', '?'), 'Date', ctx.get('date', '?')),
        ('Ticker', ctx.get('ticker', '?'), 'Long/Short?', ctx.get('long_short', 'Long')),
        ('Share Price', ctx.get('share_price', '?'), 'Liquidity (90d ADV)', ctx.get('adv', '?')),
        ('Market Cap', ctx.get('market_cap', '?'), 'EV', ctx.get('ev', '?')),
        ('Framework', ctx.get('framework', '?'), 'Sector & Geo', ctx.get('sector_geo', '?')),
        ('Idea Source', ctx.get('idea_source', '?'), 'Next Earnings', ctx.get('next_earnings', '?')),
    ]
    for i, (k1, v1, k2, v2) in enumerate(rows_data):
        cells = table.rows[i].cells
        cells[0].text = k1
        cells[1].text = str(v1)
        cells[2].text = k2
        cells[3].text = str(v2)
    doc.add_paragraph()


def section_products(doc: Document, products: list[dict]):
    """Section 1: Products / revenue lines. Each entry: name (+ optional revenue_pct) +
    description. Renders 'Name (X% of revenue): description' with the label bolded. Order the
    products list largest-revenue-contribution first in the research_data (renderer preserves
    order). revenue_pct is a string like '53% of FY25 sales'."""
    add_section_header(doc, 'Products')
    for p in products:
        name = p.get('name', '?')
        pct = p.get('revenue_pct')
        label = f"{name} ({pct})" if pct else name
        add_body_with_bold_lead(doc, f"{label}: {p.get('description', '?')}")
        # Optional structured breakdown: list of groups, each {'label': str, 'items': [str,...]}.
        # Renders a bold sub-label followed by bullets (e.g. 'Owned brands' / 'Licensed platforms'
        # under a segment). Activates only when present, so products without it are unchanged.
        for group in p.get('breakdown', []):
            if group.get('label'):
                add_body(doc, group['label'], bold=True)
            for item in group.get('items', []):
                add_bullet(doc, item, bold_lead=True)
    doc.add_paragraph()


def _body_or_bullets(doc: Document, value, bold_lead: bool = True):
    """Render a field that may be:
      - str  -> one paragraph
      - list -> bulleted key points (legibility lever, 2026-06-08)
      - dict -> labeled groups: each key is a bold sub-label (e.g. a business SEGMENT) with its
                own bullets underneath. Use the dict form whenever content splits cleanly by
                segment so the reader always knows which segment a point refers to."""
    if value is None:
        return
    if isinstance(value, str):
        add_body(doc, value)
        return
    if isinstance(value, dict):
        for label, items in value.items():
            add_body(doc, f'{label} segment', bold=True)
            if isinstance(items, str):
                add_body(doc, items)
            else:
                for item in items:
                    add_bullet(doc, item, bold_lead=bold_lead)
        return
    for item in value:
        add_bullet(doc, item, bold_lead=bold_lead)


def section_business_model(doc: Document, biz: dict):
    """Section 2: Business model (rev composition, unit economics). overview / revenue_composition
    accept str OR list[str] (list -> bullets for legibility)."""
    add_section_header(doc, 'Business model')
    _body_or_bullets(doc, biz.get('overview', ''))
    if biz.get('revenue_composition'):
        add_section_header(doc, 'Revenue composition', level=2)
        _body_or_bullets(doc, biz['revenue_composition'])
        # Revenue-mix pie (product class / segment). Spec: {'title', 'labels', 'values'}.
        rc = biz.get('revenue_composition_chart')
        if rc:
            add_pie_chart(doc, rc.get('title', 'Revenue mix'), rc.get('labels', []),
                          rc.get('values', []), source=rc.get('source'))
    if biz.get('unit_economics'):
        add_section_header(doc, 'Unit economics', level=2)
        _body_or_bullets(doc, biz['unit_economics'])
        ue = biz.get('unit_economics_chart')
        if ue:
            add_bar_chart(doc, ue.get('title', 'Segment margin'), ue.get('labels', []),
                          ue.get('values', []), ylabel=ue.get('ylabel', ''), source=ue.get('source'))
    # Optional ad-hoc charts for the business-model section (e.g. customer concentration,
    # retail brand platform sizing). Generic, additive — no-ops when absent.
    render_chart_specs(doc, biz.get('charts'))
    doc.add_paragraph()


def section_industry(doc: Document, industry: dict):
    """Section 3: Industry dynamics + competitive landscape + SWOT."""
    add_section_header(doc, 'Industry dynamics')
    _body_or_bullets(doc, industry.get('overview', ''))
    if industry.get('market_size'):
        add_body(doc, f"Market size: {industry['market_size']}", bold=True)
    if industry.get('competition'):
        add_section_header(doc, 'Competition', level=2)
        for comp in industry['competition']:
            add_body_with_bold_lead(doc, f"{comp.get('category', '?')}: {comp.get('analysis', '?')}")
    if industry.get('swot'):
        add_section_header(doc, 'SWOT', level=2)
        for key in ['strengths', 'weaknesses', 'opportunities', 'threats']:
            items = industry['swot'].get(key, [])
            if items:
                add_body(doc, f"{key.title()}:", bold=True)
                for item in items:
                    add_bullet(doc, item, bold_lead=True)
    doc.add_paragraph()


def section_growth_strategy(doc: Document, growth: dict):
    """Section 4: Growth strategy (mgmt-stated path forward)."""
    add_section_header(doc, 'Growth strategy')
    add_body(doc, growth.get('overview', ''))
    for pillar in growth.get('pillars', []):
        add_body_with_bold_lead(doc, f"{pillar.get('name', '?')}: {pillar.get('description', '?')}")
    doc.add_paragraph()


def section_long_term_targets(doc: Document, lt: dict):
    """Section 4b: Mgmt-stated multi-year targets (Investor Day / analyst day numbers)."""
    add_section_header(doc, 'Long-term targets (management-stated)')
    if lt.get('overview'):
        add_body(doc, lt['overview'])
    if lt.get('source_note'):
        add_citation(doc, lt['source_note'])
    if lt.get('targets'):
        for t in lt['targets']:
            label = t.get('metric', '?')
            target = t.get('target', '?')
            timeframe = t.get('timeframe', '')
            source = t.get('source', '')
            line = f"{label}: {target}"
            if timeframe:
                # "by <date>" only for date-like horizons (4-digit year, or starts with a digit);
                # otherwise a plain parenthetical so cadence/aspiration phrasing reads naturally
                # ("(ongoing)", "(through-cycle)") rather than "(by ongoing)".
                dated = bool(re.search(r'\b\d{4}\b', timeframe)) or timeframe.strip()[:1].isdigit()
                line += f"  (by {timeframe})" if dated else f"  ({timeframe})"
            if source: line += f"  [src: {source}]"
            add_bullet(doc, line)
    doc.add_paragraph()


def section_operating_drivers(doc: Document, drivers: dict):
    """Section 5: Operating drivers (narrative -- what mathematically drives rev + margin)."""
    add_section_header(doc, 'Operating drivers')
    _body_or_bullets(doc, drivers.get('revenue_formula', ''))
    if drivers.get('revenue_drivers'):
        add_section_header(doc, 'Revenue drivers', level=2)
        for d in drivers['revenue_drivers']:
            add_bullet(doc, d, bold_lead=True)
    if drivers.get('margin_drivers'):
        add_section_header(doc, 'Margin drivers', level=2)
        for d in drivers['margin_drivers']:
            add_bullet(doc, d, bold_lead=True)
    doc.add_paragraph()


def section_historical_financials(doc: Document, fins: dict):
    """Section 6: Historical financials table (IS + FCF; BS only if material)."""
    add_section_header(doc, 'Historical financials')
    add_body(doc, fins.get('commentary', ''))
    # Revenue + margin trend chart (canonical historical visual). Parsed leniently from the
    # table's 'Revenue' and 'GM%' columns (first numeric in each cell); skips if unparseable.
    if fins.get('table'):
        rows = fins['table']
        try:
            yrs = [str(r.get('Year', '')) for r in rows]
            def _num(s):
                m = re.search(r'-?\d[\d,]*\.?\d*', str(s).replace(',', ''))
                return float(m.group(0)) if m else None
            rev = [_num(r.get('Revenue')) for r in rows]
            gm = [_num(r.get('GM%')) for r in rows]
            if all(v is not None for v in rev) and len(yrs) == len(rev):
                add_rev_margin_chart(doc, 'Revenue and gross margin trend', yrs, rev,
                                     gm if all(v is not None for v in gm) else [])
        except Exception:
            pass
    # Table: rows = years, cols = key metrics
    if fins.get('table'):
        rows = fins['table']
        if rows:
            add_figure_caption(doc, 'Historical income statement and free cash flow summary')
            headers = list(rows[0].keys())
            table = doc.add_table(rows=len(rows) + 1, cols=len(headers))
            table.style = 'Light Grid Accent 1'
            for i, h in enumerate(headers):
                table.rows[0].cells[i].text = h
            for r_idx, row in enumerate(rows, 1):
                for c_idx, h in enumerate(headers):
                    table.rows[r_idx].cells[c_idx].text = _clean(str(row.get(h, '')))
            add_figure_source(doc, fins.get('table_source'))
    doc.add_paragraph()


def section_stock_reaction(doc: Document, reactions: list[dict]):
    """Section 7: Stock price reaction last 4Q (HARDEST -- requires deep synthesis)."""
    add_section_header(doc, 'Stock reaction -- last 4 quarters')
    add_body(doc,
             'For each print: 1-day + 5-day stock reaction, beat/miss vs consensus + vs prior guidance, '
             'transcript Q&A focus, post-earnings news synthesis.', italic=True)
    for r in reactions:
        add_section_header(doc, f"{r.get('print_date', '?')} -- {r.get('quarter', '?')}", level=2)
        # Lead with the interpretive layer (reaction driver + the move), then the detail —
        # a professional note states WHY first, the raw beat/miss reads as support (2026-06-11).
        add_body(doc, f"Reaction driver: Stock 1-day {r.get('one_day', '?')}, 5-day "
                      f"{r.get('five_day', '?')}. {r.get('driver', '?')}", bold=True)
        add_body(doc, f"vs Consensus: {r.get('vs_consensus', '?')}")
        add_body(doc, f"vs Prior guidance: {r.get('vs_guidance', '?')}")
        add_body(doc, f"Call focus: {r.get('call_focus', '?')}")
        if r.get('sources'):
            add_citation(doc, f"Sources: {'; '.join(r['sources'])}")
    doc.add_paragraph()


def section_guidance_track_record(doc: Document, track: dict):
    """Section 8: Guidance track record (initial -> raises/cuts -> final actual)."""
    add_section_header(doc, 'Guidance track record')
    add_body(doc, track.get('commentary', ''))
    # Table: rows = quarterly prints, cols = guide vs actual
    if track.get('table'):
        rows = track['table']
        if rows:
            add_figure_caption(doc, 'Guidance versus actual track record')
            headers = list(rows[0].keys())
            table = doc.add_table(rows=len(rows) + 1, cols=len(headers))
            table.style = 'Light Grid Accent 1'
            for i, h in enumerate(headers):
                table.rows[0].cells[i].text = h
            for r_idx, row in enumerate(rows, 1):
                for c_idx, h in enumerate(headers):
                    table.rows[r_idx].cells[c_idx].text = _clean(str(row.get(h, '')))
            add_figure_source(doc, track.get('table_source'))
    if track.get('archetype'):
        add_body(doc, f"Archetype: {track['archetype']}", bold=True)
    doc.add_paragraph()


def section_scenarios(doc: Document, scenarios: dict):
    """Section 9: Bull / Base / Bear thesis WITH SPECIFIC NUMBERS feeding DCF."""
    add_section_header(doc, 'Bull / Base / Bear thesis')
    for case in ['bull', 'base', 'bear']:
        sc = scenarios.get(case, {})
        if not sc: continue
        case_label = case.title()
        add_section_header(doc, case_label, level=2)
        add_body(doc, sc.get('thesis', ''), bold=True)
        # Drivers
        for d in sc.get('drivers', []):
            add_bullet(doc, d)
        # Numbers
        if sc.get('numbers'):
            add_body(doc, 'Implied:', italic=True)
            for k, v in sc['numbers'].items():
                add_body(doc, f"  {k}: {v}", italic=False)
        # Target
        if sc.get('target_price'):
            add_body(doc, f"Target price: {sc['target_price']}", bold=True)
    doc.add_paragraph()


def section_key_debate(doc: Document, scenarios: dict, debate_overview=None, sizing: dict | None = None):
    """Section: 'Key investor debate: bull / bear' (2026-06-11, replaces the Bull/Base/Bear
    block in the report flow). Leads with the debate paragraph — what the call actually hinges
    on — then an optional quantified driver-sizing table, then the Bull and Bear cases. The Base
    case is intentionally DROPPED from the report: Base lives in the model (the Financial Data
    section), and the deep-dive frames the *debate*, not three symmetric scenarios. Accepts the
    same `scenarios` dict shape ({bull,base,bear} each {thesis,drivers,numbers,target_price}) so
    pre-existing research_data renders unchanged (it just skips 'base')."""
    add_section_header(doc, 'Key investor debate: bull / bear')
    if debate_overview:
        _body_or_bullets(doc, debate_overview, bold_lead=False)
    if sizing:
        add_sizing_table(doc, sizing)
    for case in ['bull', 'bear']:
        sc = scenarios.get(case, {})
        if not sc:
            continue
        add_section_header(doc, case.title(), level=2)
        add_body(doc, sc.get('thesis', ''), bold=True)
        for d in sc.get('drivers', []):
            add_bullet(doc, d)
        if sc.get('numbers'):
            add_body(doc, 'Implied:', italic=True)
            for k, v in sc['numbers'].items():
                add_body(doc, f"  {k}: {v}")
        if sc.get('target_price'):
            add_body(doc, f"Target price: {sc['target_price']}", bold=True)
    doc.add_paragraph()


_NEG_RE = re.compile(r'^[~≈]?\s*[-–−]\s*\d')
_POS_RE = re.compile(r'^[~≈]?\s*\+\s*\d')


def add_sizing_table(doc: Document, sizing: dict):
    """Generic quantified driver-sizing table (the analyst DOES the math, e.g. a GLP-1 /
    private-label volume bridge). sizing = {title, columns:[str,...], rows:[[cell,...],...],
    source}. Header row shaded/bold; delta cells that start with a signed number render red
    (negative) / green (positive) so the bridge reads at a glance. No-ops on empty data."""
    cols = sizing.get('columns', [])
    rows = sizing.get('rows', [])
    if not cols or not rows:
        return
    add_figure_caption(doc, sizing.get('title', 'Driver sizing'))
    table = doc.add_table(rows=len(rows) + 1, cols=len(cols))
    table.style = 'Light Grid Accent 1'
    for i, h in enumerate(cols):
        cell = table.rows[0].cells[i]
        cell.text = ''
        run = cell.paragraphs[0].add_run(_clean(str(h)))
        run.font.name = FONT_NAME; run.font.size = Pt(10); run.font.bold = True
        run.font.color.rgb = HEADER_COLOR
    for r_idx, row in enumerate(rows, 1):
        for c_idx in range(len(cols)):
            val = row[c_idx] if c_idx < len(row) else ''
            cell = table.rows[r_idx].cells[c_idx]
            cell.text = ''
            run = cell.paragraphs[0].add_run(_clean(str(val)))
            run.font.name = FONT_NAME; run.font.size = Pt(9.5)
            s = str(val).strip()
            if _NEG_RE.match(s):
                run.font.color.rgb = RED_COLOR
            elif _POS_RE.match(s) or s.startswith('+'):
                run.font.color.rgb = GREEN_COLOR
    add_figure_source(doc, sizing.get('source'))
    doc.add_paragraph()


def _fig_placeholder(doc: Document, path: str, caption: str):
    """Captioned placeholder for a figure whose image isn't present yet (the two-phase pattern:
    Stage-0b 'initial' render leaves these; the post-build 'review' pass fills them). Rendered
    red-italic, with the RAW path (never _clean'd — a path must not be de-shouted)."""
    p = doc.add_paragraph()
    run = p.add_run(f'[Figure to be embedded in the post-build Initial Review pass — {caption}. '
                    f'Drop image at: {path}]')
    run.font.name = FONT_NAME; run.font.size = Pt(10); run.font.italic = True
    run.font.color.rgb = RED_COLOR


def _render_figure_list(doc: Document, figures):
    """Embed a list of {path, caption, source} figures in order. If an image exists at `path`,
    it is embedded (centered, figure-numbered + sourced); if not, a captioned placeholder is
    written instead. Shared by the Alt Data and Financial Data sections."""
    import os
    for f in (figures or []):
        cap = f.get('caption', '')
        add_figure_caption(doc, cap)
        path = f.get('path')
        if path and os.path.exists(str(path)):
            try:
                doc.add_picture(str(path), width=Inches(f.get('width_in', 6.4)))
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                add_figure_source(doc, f.get('source'))
                continue
            except Exception:
                pass
        _fig_placeholder(doc, path or '(path TBD)', cap)
        add_figure_source(doc, f.get('source'))


def section_alt_data(doc: Document, alt: dict | None):
    """Section: 'Alt Data'. Ties the proprietary alt-data read (e.g. YipitData US Brands panel
    nowcast + private-label share) explicitly to the bull/bear debate. alt = {prose: str|list,
    figures: [{path, caption, source}]}. When absent (the Stage-0b 'initial' phase, before the
    alt-data analysis is run) it renders a forward-reference note so the reader knows it's coming."""
    add_section_header(doc, 'Alt Data')
    if not alt:
        add_body(doc, 'Alt-data analysis added in the post-build Initial Review pass: '
                      'YipitData US Brands panel nowcast (panel-vs-reported revenue correlation, '
                      'channel coverage) and private-label share trend, tied to the bull/bear read.',
                 italic=True)
        doc.add_paragraph()
        return
    _body_or_bullets(doc, alt.get('prose'), bold_lead=False)
    _render_figure_list(doc, alt.get('figures'))
    doc.add_paragraph()


def section_financial_data(doc: Document, fin: dict | None):
    """Section: 'Financial Data'. Embeds the built model's Summary-tab output (the forward link
    from the deep dive to the model) and a one-line note on which scenario it reflects.
    fin = {scenario_note, summary_image | figures:[{path,caption,source}], caption, source}.
    When absent (Stage-0b 'initial' phase, before the model exists) it renders a forward note."""
    add_section_header(doc, 'Financial Data')
    if not fin:
        add_body(doc, 'Model output embedded in the post-build Initial Review pass: the '
                      'valuation summary (sales / gross profit / Adj EBITDA / NOPAT / NI / FCFF '
                      'with consensus and multiples) from the in-house 3-statement model.',
                 italic=True)
        doc.add_paragraph()
        return
    if fin.get('scenario_note'):
        add_body(doc, fin['scenario_note'], bold=True)
    figs = fin.get('figures')
    if not figs and fin.get('summary_image'):
        figs = [{'path': fin['summary_image'], 'caption': fin.get('caption', 'Model valuation summary'),
                 'source': fin.get('source', 'In-house 3-statement model.')}]
    _render_figure_list(doc, figs)
    doc.add_paragraph()


def section_risks(doc: Document, risks: list[dict]):
    """Section 10: Risks (competitive, regulatory, secular, execution)."""
    add_section_header(doc, 'Risks')
    for r in risks:
        add_body(doc, f"{r.get('category', '?')} — {r.get('risk', '?')}", bold=True)
        if r.get('description'):
            add_body(doc, r['description'])
    doc.add_paragraph()


def render_chart_specs(doc: Document, specs):
    """Render an optional list of ad-hoc chart specs (generic, additive). Each spec:
    {'type': 'bar'|'pie', 'title', 'labels', 'values', optional 'ylabel', 'source'}. Used by
    any section carrying a 'charts' list in research_data; no-ops on empty/missing."""
    for c in (specs or []):
        t = (c.get('type') or 'bar').lower()
        if t == 'pie':
            add_pie_chart(doc, c.get('title', ''), c.get('labels', []), c.get('values', []),
                          source=c.get('source'))
        else:
            add_bar_chart(doc, c.get('title', ''), c.get('labels', []), c.get('values', []),
                          ylabel=c.get('ylabel', ''), source=c.get('source'))


def section_valuation(doc: Document, val: dict):
    """Section 11: Valuation (current multiple, peer comps, historical band)."""
    add_section_header(doc, 'Valuation')
    add_body(doc, val.get('summary', ''))
    render_chart_specs(doc, val.get('charts'))
    if val.get('current_multiples'):
        for k, v in val['current_multiples'].items():
            add_body(doc, f"{k}: {v}")
    if val.get('peer_comp_commentary'):
        add_section_header(doc, 'Peer comparison', level=2)
        add_body(doc, val['peer_comp_commentary'])
    if val.get('historical_band'):
        add_body(doc, f"Historical multiple range: {val['historical_band']}")
    doc.add_paragraph()


def section_future_work(doc: Document, work: list[str]):
    """Section 12: Future work (open questions for analyst)."""
    add_section_header(doc, 'Future work / open questions')
    for item in work:
        add_bullet(doc, item)
    doc.add_paragraph()


def add_table_of_contents(doc: Document):
    """Insert a Word TOC field (auto-populates from Heading styles on open / Ctrl+A,F9).
    The section headers use Heading 1/2 styles so the TOC builds cleanly."""
    add_section_header(doc, 'Contents')
    p = doc.add_paragraph()
    run = p.add_run()
    fld_begin = OxmlElement('w:fldChar'); fld_begin.set(qn('w:fldCharType'), 'begin')
    instr = OxmlElement('w:instrText'); instr.set(qn('xml:space'), 'preserve')
    instr.text = r'TOC \o "1-2" \h \z \u'
    fld_sep = OxmlElement('w:fldChar'); fld_sep.set(qn('w:fldCharType'), 'separate')
    placeholder = OxmlElement('w:t'); placeholder.text = 'Right-click → Update Field to populate.'
    fld_end = OxmlElement('w:fldChar'); fld_end.set(qn('w:fldCharType'), 'end')
    for el in (fld_begin, instr, fld_sep, placeholder, fld_end):
        run._r.append(el)


def add_page_numbers(doc: Document):
    """Footer 'Page X of Y' on every page."""
    for section in doc.sections:
        footer = section.footer
        p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        def _field(instr_text):
            r = p.add_run()
            b = OxmlElement('w:fldChar'); b.set(qn('w:fldCharType'), 'begin')
            i = OxmlElement('w:instrText'); i.set(qn('xml:space'), 'preserve'); i.text = instr_text
            e = OxmlElement('w:fldChar'); e.set(qn('w:fldCharType'), 'end')
            r._r.append(b); r._r.append(i); r._r.append(e)
            r.font.size = Pt(9); r.font.color.rgb = GREY_COLOR
        run = p.add_run('Page '); run.font.size = Pt(9); run.font.color.rgb = GREY_COLOR
        _field('PAGE')
        run2 = p.add_run(' of '); run2.font.size = Pt(9); run2.font.color.rgb = GREY_COLOR
        _field('NUMPAGES')


# =====================================================================================
# CHARTS (2026-06-08, generic) — a professional equities research report uses visuals where
# they communicate faster than prose: revenue-mix pie, historical revenue/margin trend,
# scenario PT range, stock-reaction bars. Charts are matplotlib PNGs embedded via
# doc.add_picture. All chart builders are GRACEFUL: if matplotlib is unavailable or the data
# is absent, they no-op so the report still renders. House palette = dark-blue family.
# Authoring: any section can carry a '<field>_chart' spec in research_data; see
# build_ticker_skill.md "Deep Dive formatting standard > Visuals".
# =====================================================================================

_CHART_PALETTE = ['#1F4E79', '#2E75B6', '#9DC3E6', '#C55A11', '#FFC000', '#70AD47', '#808080']

# Sequential figure numbering across the whole report (institutional convention, 2026-06-08).
# Every chart AND every data table gets 'Figure N — <caption>' above and a 'Source:' line below.
_FIG = [0]
DEFAULT_SOURCE = 'Company filings, earnings-call transcripts, expert calls, Visible Alpha consensus.'


def reset_figures():
    _FIG[0] = 0


def _next_fig() -> int:
    _FIG[0] += 1
    return _FIG[0]


def add_figure_caption(doc: Document, title: str) -> int:
    """Bold 'Figure N — <title>' caption (placed ABOVE the figure/table). Returns N."""
    n = _next_fig()
    p = doc.add_paragraph()
    run = p.add_run(_clean(f'Figure {n} — {title}'))
    run.font.name = FONT_NAME; run.font.size = Pt(10.5); run.font.bold = True
    run.font.color.rgb = HEADER_COLOR
    return n


def add_figure_source(doc: Document, source: str | None = None):
    """Grey italic 'Source: …' line (placed BELOW the figure/table)."""
    p = doc.add_paragraph()
    run = p.add_run(_clean(f'Source: {source or DEFAULT_SOURCE}'))
    run.font.name = FONT_NAME; run.font.size = Pt(8.5); run.font.italic = True
    run.font.color.rgb = GREY_COLOR


def _save_fig(fig) -> str | None:
    import tempfile, os
    try:
        path = os.path.join(tempfile.gettempdir(), f'_dd_chart_{abs(hash(fig)) % 10**8}.png')
        fig.savefig(path, dpi=150, bbox_inches='tight', facecolor='white')
        return path
    except Exception:
        return None


def add_pie_chart(doc: Document, title: str, labels: list, values: list, width_in: float = 5.0,
                  source: str | None = None):
    """Embed a donut/pie of a composition (e.g. revenue by product class) with a figure
    caption + source line. Slice labels show the % share. No-ops on missing/mismatched data."""
    if not labels or not values or len(labels) != len(values):
        return
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except Exception:
        return
    add_figure_caption(doc, title)
    total = sum(values) or 1
    fig, ax = plt.subplots(figsize=(6.2, 4.2))
    wedges, _ = ax.pie(values, startangle=90, counterclock=False,
                       colors=_CHART_PALETTE[:len(values)],
                       wedgeprops=dict(width=0.42, edgecolor='white'))
    ax.legend(wedges, [f'{l} — {v/total*100:.0f}%' for l, v in zip(labels, values)],
              loc='center left', bbox_to_anchor=(1.0, 0.5), fontsize=9, frameon=False)
    ax.axis('equal')
    path = _save_fig(fig); plt.close(fig)
    if path:
        doc.add_picture(path, width=Inches(width_in))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_figure_source(doc, source)


def add_rev_margin_chart(doc: Document, title: str, years: list, revenue: list,
                         margin_pct: list, margin_label: str = 'Gross margin %',
                         width_in: float = 6.2, source: str | None = None):
    """Combo chart: revenue bars ($) + a margin % line on a secondary axis, with a figure
    caption + source line. The canonical historical-financials visual. No-ops on missing data."""
    if not years or not revenue or len(years) != len(revenue):
        return
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except Exception:
        return
    add_figure_caption(doc, title)
    fig, ax1 = plt.subplots(figsize=(7.0, 3.6))
    ax1.bar(years, revenue, color='#2E75B6', width=0.6, label='Revenue')
    ax1.set_ylabel('Revenue ($mn)', fontsize=9, color='#1F4E79')
    ax1.tick_params(labelsize=9)
    if margin_pct and len(margin_pct) == len(years):
        ax2 = ax1.twinx()
        ax2.plot(years, margin_pct, color='#C55A11', marker='o', linewidth=2, label=margin_label)
        ax2.set_ylabel(margin_label, fontsize=9, color='#C55A11')
        ax2.tick_params(labelsize=9)
        # Data labels on the margin line + a combined legend so the two series are unambiguous.
        for x, y in zip(years, margin_pct):
            ax2.annotate(f'{y:.1f}', (x, y), textcoords='offset points', xytext=(0, 7),
                         ha='center', fontsize=8, color='#C55A11')
        h1, l1 = ax1.get_legend_handles_labels()
        h2, l2 = ax2.get_legend_handles_labels()
        ax1.legend(h1 + h2, l1 + l2, loc='upper left', fontsize=8, frameon=False)
    fig.tight_layout()
    path = _save_fig(fig); plt.close(fig)
    if path:
        doc.add_picture(path, width=Inches(width_in))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_figure_source(doc, source)


def add_bar_chart(doc: Document, title: str, labels: list, values: list,
                  ylabel: str = '', width_in: float = 6.0, source: str | None = None):
    """Labeled bar chart (e.g. segment margin, scenario upside, 1-day stock reactions) with a
    figure caption + source line. Bars below zero render warning-red. No-ops on missing data."""
    if not labels or not values or len(labels) != len(values):
        return
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except Exception:
        return
    add_figure_caption(doc, title)
    # Crowded/long category labels (many bars, or any long label) overlap when drawn flat at the
    # embedded width — rotate them and shrink the tick font so they stay legible (2026-06-09).
    n = len(labels)
    longest = max((len(str(l)) for l in labels), default=0)
    crowded = n > 5 or longest > 10
    fig, ax = plt.subplots(figsize=(7.2 if crowded else 6.4, 3.7 if crowded else 3.4))
    colors = ['#C00000' if v < 0 else '#2E75B6' for v in values]
    bars = ax.bar(range(n), values, color=colors, width=0.6)
    ax.bar_label(bars, fmt='%.1f', fontsize=9, padding=2)
    ax.axhline(0, color='#808080', linewidth=0.8)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=9, color='#1F4E79')
    ax.set_xticks(range(n))
    if crowded:
        ax.set_xticklabels(labels, rotation=30, ha='right', fontsize=8)
    else:
        ax.set_xticklabels(labels, fontsize=9)
    ax.tick_params(axis='y', labelsize=9)
    fig.tight_layout()
    path = _save_fig(fig); plt.close(fig)
    if path:
        doc.add_picture(path, width=Inches(width_in))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_figure_source(doc, source)


def section_sources(doc: Document, generated_date: str, materials: list,
                    sources_meta: dict | None = None):
    """Final section: References / Sources. Holds (a) the real sources used in the synthesis
    (filings, transcripts, VA snapshot — from research_data['sources_meta']) and (b) the
    dropped-in proprietary materials enumeration + the report generated-date. Moved here from
    the title page (2026-06-08) so the report opens on substance, not provenance."""
    add_section_header(doc, 'References / Sources')
    sm = sources_meta or {}
    if sm.get('primary'):
        add_body(doc, 'Primary sources', bold=True)
        for s in sm['primary']:
            add_bullet(doc, s)
    if sm.get('consensus'):
        add_body(doc, 'Consensus / market data', bold=True)
        for s in sm['consensus']:
            add_bullet(doc, s)
    # The machine enumeration of every dropped proprietary file (T_CP / T_E / ExpertCall (1)..(n)
    # / .txt duplicates) is INTENTIONALLY NOT rendered (2026-06-11): it is internal plumbing, not
    # investor-facing, and reads as code-speak in a delivered note. Provenance lives in the
    # inline 'Source:' figure captions + the primary-source list above. `materials` is accepted
    # for signature stability but no longer enumerated.
    add_citation(doc, f'Report generated: {generated_date}.')
