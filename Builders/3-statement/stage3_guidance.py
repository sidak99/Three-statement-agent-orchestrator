"""Stage 3 — Guidance extraction helper for the 3-statement Orchestrator Agent.

Per Alt-Data/skills/3statement_orchestrator_agent.md §Stage 3, this script parses
press-release / shareholder-letter text and extracts management guidance into a
structured `GuidanceData.values` dict.

Two modes of operation:

  MODE A (agent-driven fetch + helper-driven extraction):
    1. Agent uses WebFetch to pull PR text
    2. Agent saves text to Alt-Data/Finance/<TICKER>/Models/raw_pr_<period>.txt
    3. Agent invokes `python stage3_guidance.py <TICKER> <period_label>`
    4. Helper reads the text file, regex-extracts guidance, emits draft GuidanceData

  MODE B (standalone — txt file passed via stdin):
    cat press_release.txt | python stage3_guidance.py <TICKER> <period_label> --stdin

What this script extracts (heuristic regex patterns):

  - "Total revenue between $X.X billion and $X.X billion" → (revenue, low, high)
  - "Non-GAAP operating income of $X-X million" → (adj_op_income, low, high)
  - "Adjusted EBITDA margin of X-X%" → (adj_ebitda_margin, low, high)
  - "Free cash flow of approximately $X.X billion" → (adj_fcf, mid)
  - "EPS of $X.XX-X.XX" → (eps, low, high)

Limitations (analyst handles at CP1):
  - Shareholder letters often bury guidance in prose; regex misses some
  - Multi-segment guidance (segments × geographies) needs manual splitting
  - Non-headline line items (marketing %, tax %, capex) typically in transcript only
  - This helper produces a STARTING POINT; analyst confirms + extends

CLI:
    python stage3_guidance.py <TICKER> <period_label> [--input <txt_file>] [--stdin]

Example:
    python stage3_guidance.py HUBS "Q2 FY26" --input raw_pr_q1_fy26.txt
"""
from __future__ import annotations
import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

from project_paths import models_dir as ticker_models_dir
from typing import Optional


# ---------------------------------------------------------------------------
# Guidance extraction patterns
# ---------------------------------------------------------------------------

# Common phrasings of guidance in earnings releases:
#   "Total revenue in the range of $X.XX billion to $X.XX billion"
#   "We expect Q2 FY26 revenue to be in the range of $X-X million"
#   "Total revenue between $X.X billion and $X.X billion"
#   "FY 2026 revenue of $X.XX billion to $X.XX billion"
#   "Non-GAAP operating income of $X-X million"
#   "EBITDA margin of X-X%"
#   "Capital expenditures of approximately $X million" (single-point)

NUM = r'((?:[\$€£]|CHF|EUR|USD)?\s*[\d,\.]+\s*(?:billion|million|thousand|bn|mn|b|m|k)?)'
NUM_PCT = r'([\d\.]+\s*%)'

# Allow up to ~60 chars of qualifier text between the metric name and the range
# (e.g., "Total revenue is expected to be in the range of ..." — "is expected to be"
# is filler between "Total revenue" and "in the range of"). Non-greedy match.
QUALIFIER = r'(?:[^\.\n]{0,60}?)'
RANGE_INTRO = r'(?:in\s+the\s+range\s+of|between|(?:to\s+be\s+)?(?:of\s+)?approximately|of)'  # 2026-06-05 (WWW): +'to be approximately' (range form)
PT_INTRO = r'(?:(?:to\s+be\s+)?(?:of\s+)?approximately|of)'  # 2026-06-05 (WWW): +'to be approximately'

PATTERNS = {
    'revenue': [
        re.compile(rf"(?:Total\s+revenue|Revenue){QUALIFIER}{RANGE_INTRO}\s+{NUM}\s+(?:to|and|-)\s*{NUM}", re.IGNORECASE),
        re.compile(rf"(?:Total\s+revenue|Revenue){QUALIFIER}{PT_INTRO}\s+{NUM}", re.IGNORECASE),
        re.compile(rf"Total\s+Revenue\s+{NUM}", re.IGNORECASE),
    ],
    'adj_op_income': [
        re.compile(rf"Non-?GAAP\s+(?:operating\s+income|operating\s+profit){QUALIFIER}{RANGE_INTRO}\s+{NUM}\s+(?:to|and|-)\s*{NUM}", re.IGNORECASE),
        re.compile(rf"(?:Adjusted|Non-?GAAP)\s+(?:operating\s+income|EBIT(?!DA)){QUALIFIER}{PT_INTRO}\s+{NUM}", re.IGNORECASE),
    ],
    'adj_ebitda': [
        # Negative lookahead (?!\s+margin) prevents matching "EBITDA margin of X%" here
        # (that goes to adj_ebitda_margin slot instead).
        re.compile(rf"(?:Adjusted\s+)?EBITDA(?!\s+margin){QUALIFIER}{RANGE_INTRO}\s+{NUM}\s+(?:to|and|-)\s*{NUM}", re.IGNORECASE),
        re.compile(rf"Adjusted\s+EBITDA(?!\s+margin){QUALIFIER}{PT_INTRO}\s+{NUM}", re.IGNORECASE),
    ],
    'adj_ebitda_margin': [
        re.compile(rf"(?:Adjusted\s+)?EBITDA\s+margin{QUALIFIER}{RANGE_INTRO}\s+{NUM_PCT}\s+(?:to|and|-)\s*{NUM_PCT}", re.IGNORECASE),
        re.compile(rf"(?:Adjusted\s+)?EBITDA\s+margin{QUALIFIER}{PT_INTRO}\s+{NUM_PCT}", re.IGNORECASE),
        # 2026-06-05 (PUIG FY26): qualitative "stable margin" guide anchored to the cited
        # prior-year actual — "...margin improvement ... to 20.7%, well ahead of its
        # initial outlook. As a result, [Co] expects FY 20XX margins to remain stable."
        # Captures the nearest preceding % figure (NUM_PCT requires the % sign, so
        # 'X.X percentage points' phrases in between do not mis-anchor).
        re.compile(rf"{NUM_PCT}[^%]{{0,260}}?margins?\s+(?:are\s+expected\s+)?to\s+remain\s+(?:broadly\s+)?stable", re.IGNORECASE),
    ],
    'gross_margin': [
        re.compile(rf"Gross\s+margin{QUALIFIER}{RANGE_INTRO}\s+{NUM_PCT}\s+(?:to|and|-)\s*{NUM_PCT}", re.IGNORECASE),
        re.compile(rf"Gross\s+margin{QUALIFIER}{PT_INTRO}\s+{NUM_PCT}", re.IGNORECASE),
        # 2026-06-05 (SPOT outlook-table style): bare "Gross Margin 33.1%" cell. Section
        # pre-pass runs this inside the Outlook section FIRST; in the full-text fallback
        # the cue guard applies.
        re.compile(rf"Gross\s+Margin\s+{NUM_PCT}", re.IGNORECASE),
    ],
    'op_income': [
        # 2026-06-05 (SPOT outlook-table style): "Operating Income €630 million" — bare
        # label+amount table cells (no 'of'/'expected to be'). The fwd-cue proximity guard
        # keeps this from matching past-tense prose.
        re.compile(rf"Operating\s+Income\s+{NUM}", re.IGNORECASE),
    ],
    'adj_fcf': [
        re.compile(rf"(?:Adjusted\s+)?Free\s+cash\s+flow{QUALIFIER}{RANGE_INTRO}\s+{NUM}\s+(?:to|and|-)\s*{NUM}", re.IGNORECASE),
        re.compile(rf"(?:Adjusted\s+)?Free\s+cash\s+flow{QUALIFIER}{PT_INTRO}\s+{NUM}", re.IGNORECASE),
    ],
    'capex': [
        re.compile(rf"Capital\s+expenditures{QUALIFIER}{RANGE_INTRO}\s+{NUM}\s+(?:to|and|-)\s*{NUM}", re.IGNORECASE),
        re.compile(rf"(?:Capital\s+expenditures|Capex){QUALIFIER}{PT_INTRO}\s+{NUM}", re.IGNORECASE),
    ],
    'eps': [
        re.compile(rf"(?:Non-?GAAP\s+|Adjusted\s+)?(?:Diluted\s+)?(?:earnings\s+per\s+share|EPS){QUALIFIER}{RANGE_INTRO}\s+{NUM}\s+(?:to|and|-)\s*{NUM}", re.IGNORECASE),
        re.compile(rf"(?:Non-?GAAP\s+|Adjusted\s+)?(?:Diluted\s+)?EPS{QUALIFIER}{PT_INTRO}\s+{NUM}", re.IGNORECASE),
        # 2026-06-11 (UNH, first FLOOR-guider): "Earnings Outlook (Raised to) Greater Than $17.35
        # Per Share" / "net earnings of at least $X per share". Floor-form ('>X') guides are the
        # whole-guide for post-reset/conservative guiders; the floor value is stored (treated as
        # the low anchor; Stage 5 sets Base at/above it per archetype).
        re.compile(rf"(?<!Adjusted\s)Earnings\s+Outlook\s+(?:Raised\s+to\s+)?Greater\s+Than\s+{NUM}\s+Per\s+Share", re.IGNORECASE),
        re.compile(rf"(?<!adjusted\s)net\s+earnings\s+(?:per\s+share\s+)?(?:of\s+)?(?:greater\s+than|more\s+than|at\s+least)\s+{NUM}", re.IGNORECASE),
    ],
    # 2026-06-11 (UNH): adjusted-EPS floor guides, distinct metric from GAAP eps.
    'adj_eps': [
        re.compile(rf"Adjusted\s+Earnings\s+(?:Outlook\s+)?(?:of\s+)?(?:Raised\s+to\s+)?(?:Greater\s+Than|more\s+than|at\s+least)\s+{NUM}(?:\s+Per\s+Share)?", re.IGNORECASE),
    ],
    # 2026-06-11 (UNH, healthcare/payer): the medical care ratio IS the margin guide for an
    # insurer (1 - MCR = underwriting gross margin). Numeric MCR guidance satisfies the Q+1
    # margin anchor (added to MARGIN_METRICS) — same precedent as the RBLX FCF-guider tier.
    'mcr': [
        # 'expected to be' form ONLY — a bare 'medical care ratio of X%' is a PAST-tense
        # actuals trap ("The medical care ratio of 83.9% included...").
        re.compile(rf"medical\s+care\s+ratio\s+(?:is\s+)?expected\s+to\s+be\s+{NUM_PCT}", re.IGNORECASE),
    ],
    # 2026-06-11 (UNH): operating cash flow floor guide ("cash flows from operations greater
    # than $18.0 billion") — feeds the existing CASHFLOW_METRICS anchor.
    'ocf': [
        re.compile(rf"cash\s+flows?\s+from\s+operations\s+(?:of\s+)?(?:greater|more)\s+than\s+{NUM}", re.IGNORECASE),
        re.compile(rf"cash\s+flows?\s+from\s+operations{QUALIFIER}{PT_INTRO}\s+{NUM}", re.IGNORECASE),
    ],
}

# 2026-06-11 (UNH): floor-form additions to existing metrics — appended here so the block
# above stays readable. Revenue floors are PREPENDED: the specific 'Outlook Greater Than'
# forms must out-rank the generic 'revenues of $X' pattern, which otherwise matches the
# same headline's PAST actual ("First Quarter 2026 Revenues of $111.7 Billion Grew...")
# now that 'outlook raised/greater' is a forward cue.
PATTERNS['revenue'] = [
    re.compile(rf"Revenue\s+Outlook\s+(?:Raised\s+to\s+)?Greater\s+Than\s+{NUM}", re.IGNORECASE),
    re.compile(rf"(?:greater|more)\s+than\s+{NUM}\s+in\s+revenues?", re.IGNORECASE),
    re.compile(rf"revenues?\s+(?:outlook\s+)?(?:of\s+|was\s+set\s+for\s+)(?:greater|more)\s+than\s+{NUM}", re.IGNORECASE),
] + PATTERNS['revenue']
PATTERNS['op_income'].append(
    re.compile(rf"earnings\s+from\s+operations\s+(?:of\s+)?(?:greater|more)\s+than\s+{NUM}", re.IGNORECASE)
)


def _parse_number(s: str) -> Optional[float]:
    """'$1.23 billion' / '$45.6 million' / '12.5%' / '$3.14' -> float in $M (or % as decimal).
    Returns None if unparseable.
    """
    if not s:
        return None
    s = re.sub(r'^(?:[\$€£]|CHF|EUR|USD)\s*', '', s.strip()).replace('$', '').replace(',', '').strip()
    # Strip trailing punctuation that got captured by the digit class (e.g. "$3.02.")
    s = s.rstrip('.,;:')
    # Detect unit
    unit_mult = 1.0
    s_l = s.lower()
    if s_l.endswith('billion') or s_l.endswith('bn') or s_l.endswith('b'):
        unit_mult = 1000.0  # convert to $M
        s = re.sub(r'\s*(billion|bn|b)\s*$', '', s, flags=re.IGNORECASE).strip()
    elif s_l.endswith('thousand') or s_l.endswith('k'):
        unit_mult = 0.001
        s = re.sub(r'\s*(thousand|k)\s*$', '', s, flags=re.IGNORECASE).strip()
    elif s_l.endswith('million') or s_l.endswith('mn') or s_l.endswith('m'):
        unit_mult = 1.0
        s = re.sub(r'\s*(million|mn|m)\s*$', '', s, flags=re.IGNORECASE).strip()
    elif s_l.endswith('%'):
        # Percentage → return as decimal
        s = s.rstrip('%').strip()
        try:
            return float(s) / 100.0
        except ValueError:
            return None
    try:
        return float(s) * unit_mult
    except ValueError:
        return None


def extract_guidance(text: str) -> dict:
    """Scan raw text; return dict[metric_name] = (low, high, mid).

    For range-based patterns: returns (low, high, None).
    For approximately-X patterns: returns (None, None, mid).
    """
    out: dict[str, tuple] = {}

    # 2026-06-04 (NVDA Q1-FY27): semis/large-cap dual-form convention — "GAAP and non-GAAP
    # gross margins are expected to be 74.9% and 75.0%, respectively, plus or minus 50 basis
    # points." Take the SECOND (non-GAAP) value; expand the ±bps into a low/high range.
    # Same dual-form for operating expenses ("approximately $8.5 billion and $8.3 billion").
    _dual_gm = re.search(
        r"GAAP\s+and\s+non-?GAAP\s+gross\s+margins?\s+(?:are\s+)?expected\s+to\s+be\s+"
        r"([\d.]+)\s*%\s+and\s+([\d.]+)\s*%(?:\s*,?\s*respectively)?"
        r"(?:\s*,?\s*plus\s+or\s+minus\s+([\d.]+)\s+basis\s+points?)?",
        text, re.IGNORECASE)
    if _dual_gm:
        _ng = float(_dual_gm.group(2)) / 100.0
        _bps = float(_dual_gm.group(3)) / 10000.0 if _dual_gm.group(3) else None
        out['gross_margin'] = ((_ng - _bps, _ng + _bps, None) if _bps else (None, None, _ng))
    _dual_opex = re.search(
        r"GAAP\s+and\s+non-?GAAP\s+operating\s+expenses\s+(?:are\s+)?expected\s+to\s+be\s+"
        r"(?:approximately\s+)?\$?([\d.,]+)\s*(billion|million)\s+and\s+\$?([\d.,]+)\s*(billion|million)",
        text, re.IGNORECASE)
    if _dual_opex:
        _v = float(_dual_opex.group(3).replace(',', ''))
        _opex_m = _v * (1000.0 if _dual_opex.group(4).lower() == 'billion' else 1.0)
        out['adj_opex'] = (None, None, _opex_m)

    # 2026-06-05 (ONON): 'at least X' FLOOR guidance (IFRS reporters often guide floors).
    # Stored as (low=X, high=None -> mid=X) so downstream consumers get an anchored point.
    _floor_rev = re.search(
        r"net\s+sales\s+of\s+at\s+least\s+(?:CHF|EUR|USD|\$|€)?\s*([\d.,]+)\s*(billion|million)",
        text, re.IGNORECASE)
    if _floor_rev and 'revenue' not in out:
        _v = float(_floor_rev.group(1).replace(',', '')) * (1000.0 if _floor_rev.group(2).lower() == 'billion' else 1.0)
        out['revenue'] = (_v, None, _v)
    _floor_gm = re.search(
        r"gross\s+profit\s+margin[^.]{0,80}?at\s+least\s+([\d.]+)\s*%", text, re.IGNORECASE)
    if _floor_gm and 'gross_margin' not in out:
        _g = float(_floor_gm.group(1)) / 100.0
        out['gross_margin'] = (_g, None, _g)

    # 2026-06-05 (PUIG FY26): FORWARD-LOOKING-CUE proximity guard. The keyword-first
    # patterns ('revenue ... of NUM') happily match PAST-TENSE ACTUALS reported in the
    # same PR ("revenue of €854 million, with LFL growth of 9.2" → revenue=9.2;
    # "Free Cash Flow of €664 million, with conversion of 64" → adj_fcf=64). A match
    # only counts as GUIDANCE if a forward-looking cue appears within ±220 chars.
    # All previously-passing extractions carry cues ("expects", "is expected to be",
    # "outlook", "to remain stable") — verified ONON/NVDA/PUIG fixtures.
    # NOTE 'guidance'/'guid*' is deliberately NOT a cue — PRs describe ACTUALS with it
    # retrospectively ("ahead of guidance"), which would re-admit past-tense matches
    # (PUIG FY25 FCF bullet sat 200 chars from "ahead of guidance" → adj_fcf=64 junk).
    # (?<!as ) excludes RETROSPECTIVE uses — 'as expected'/'as anticipated' describe
    # actuals vs prior guidance, not forward guidance. Bare 'outlook' removed too — 
    # retrospective references ('the high end of the 2025 outlook range') admitted actuals;
    # Outlook SECTIONS are handled by the section pre-pass above. (PUIG: 'achieving net revenue of
    # €5,042 million... As anticipated, growth moderated' admitted an actual).
    # 2026-06-11 (UNH floor-guider): + 'outlook raised/greater/of greater' — a headline of the
    # form "Earnings Outlook (Raised to) Greater Than $X" is forward BY CONSTRUCTION; these
    # narrow forms can't re-admit retrospective uses ('the high end of the 2025 outlook range'
    # contains neither 'outlook raised' nor 'outlook greater').
    _FWD_CUE = re.compile(
        r"(?<!as )expect\w*|(?<!as )anticipat\w*|project\w*|forecast\w*|"
        r"to\s+remain|will\s+be|sees?\s|outlook\s+(?:raised|(?:of\s+)?greater)", re.IGNORECASE)

    def _has_fwd_cue(t: str, start: int, end: int) -> bool:
        return bool(_FWD_CUE.search(t[max(0, start - 220):min(len(t), end + 220)]))

    # 2026-06-05 (SPOT): SECTION-SCOPED pre-pass. An explicit outlook/guidance SECTION
    # ("Outlook for Q2'26 ...") is its own forward-looking cue — table-style items inside
    # it ("Total Revenue €4.8 billion") sit too far from the section's expectation
    # sentence for the ±220 proximity guard, while widening the window re-admits
    # actuals-tables elsewhere (verified on PUIG/SPOT). So: extract within the section
    # WITHOUT the cue requirement first; the cue-guarded full-text scan remains the
    # fallback for prose-style guidance (ONON/NVDA).
    # 2026-06-05 (WWW): + heading-style "FULL-YEAR 2026 OUTLOOK" (year BEFORE the word).
    _sec = re.search(r"(?:Outlook\s+for\s+|Guidance\s+for\s+|(?<![a-z])Outlook(?:\s*[:’'])?\s+(?:Q\d|FY)|(?:FULL[- ]YEAR|FISCAL(?:\s+YEAR)?|FY)?\s*20\d\d\s+OUTLOOK)", text)
    if _sec:
        _sec_start = _sec.start()
        _sec_end_m = re.search(r"Webcast|Financial\s+Statements|Forward[- ]Looking\s+Statements|Earnings\s+(?:Call|Q&A)",
                               text[_sec_start:_sec_start + 2500])
        _sec_end = _sec_start + (_sec_end_m.start() if _sec_end_m else 2500)
        _sec_text = text[_sec_start:_sec_end]
        for metric, patterns in PATTERNS.items():
            if metric in out:
                continue
            for pat in patterns:
                m = pat.search(_sec_text)
                if not m:
                    continue
                groups = m.groups()
                if len(groups) >= 2:
                    lo = _parse_number(groups[0]); hi = _parse_number(groups[1])
                    if lo is not None and hi is not None:
                        out[metric] = (lo, hi, None); break
                elif len(groups) == 1:
                    mid = _parse_number(groups[0])
                    if mid is not None:
                        out[metric] = (None, None, mid); break

    for metric, patterns in PATTERNS.items():
        if metric in out:
            continue
        for pat in patterns:
            m = None
            for cand in pat.finditer(text):
                if _has_fwd_cue(text, cand.start(), cand.end()):
                    m = cand
                    break  # first match WITH guidance context
            if not m:
                continue
            groups = m.groups()
            if len(groups) >= 2:
                lo = _parse_number(groups[0])
                hi = _parse_number(groups[1])
                if lo is not None and hi is not None:
                    out[metric] = (lo, hi, None)
                    break  # take first match per metric
            elif len(groups) == 1:
                mid = _parse_number(groups[0])
                if mid is not None:
                    out[metric] = (None, None, mid)
                    break
    return out


# ---------------------------------------------------------------------------
# Period-label → Excel col letter
# ---------------------------------------------------------------------------

def period_to_col_letter(period_label: str, last_reported: str = 'Q1 FY26',
                         hist_periods_kept: int = 21) -> str:
    """Map a forecast period label ('Q2 FY26') to its template col letter.

    Default firm template: hist starts at col K (11), so for Q1 FY26 hist last col =
    K + 20 = AE. Q2 FY26 (1 forward) = AF, etc.
    """
    # Parse period label
    import re
    last_q = re.match(r'Q(\d)\s+FY(\d+)', last_reported)
    target_q = re.match(r'Q(\d)\s+FY(\d+)', period_label)
    target_h = re.match(r'H(\d)\s+FY(\d+)', period_label)
    target_fy = re.match(r'FY(\d+)', period_label)

    if target_fy and not (target_q or target_h):
        # Annual col — these come AFTER all quarterly cols (~BL+ in firm template)
        fy_num = int(target_fy.group(1))
        # 2026-06-05: normalize 4-digit FY labels ('FY2026' -> 26). Without this the
        # arithmetic below produced col 65+(2026-26) = 'CAK' (PUIG Stage 3).
        if fy_num > 100:
            fy_num %= 100
        # Hist annual cols start at BG (59); next is BH/BI/etc.
        # Forecast annual starts after hist (default 6 hist annuals)
        # This is approximate — analyst confirms at CP1.
        # FY25 -> BL, FY26 -> BM, FY27 -> BN
        # Anchor: assume FY of last_reported = FY26 → col BL (hist year)
        if last_q:
            last_fy = int(last_q.group(2))
            offset = fy_num - last_fy + 1  # FY of last_reported -> 'BL'
            col_idx = ord('B') * 26 + ord('L') - ord('A') + offset - 1  # uggh
            # Use simpler: col 64 = BL → start at 64 for last_fy + 1 (current FY)
            # Actually firm template hist annual range BG..BL (59-64) → FY24-FY25;
            # FY26 = BM (65), FY27 = BN (66), etc.
            # Approx: FY26 → 65, FY27 → 66
            col_idx = 65 + (fy_num - 26)
        else:
            col_idx = 65 + (fy_num - 26)
        return _excel_col(col_idx)

    if not (target_q or target_h):
        return ''
    if not last_q:
        return ''

    last_qnum = int(last_q.group(1))
    last_fynum = int(last_q.group(2))

    if target_q:
        tq = int(target_q.group(1))
        tfy = int(target_q.group(2))
        # Offset in quarters from last_reported
        q_offset = (tfy - last_fynum) * 4 + (tq - last_qnum)
        # Last hist col = K + (hist_periods_kept - 1) = K + 20 = AE (col 31)
        last_hist_col = 11 + hist_periods_kept - 1  # = 31 for hist=21
        col_idx = last_hist_col + q_offset
        return _excel_col(col_idx)
    return ''


def _excel_col(n: int) -> str:
    """1→A, 27→AA, 53→BA, 65→BM, ..."""
    s = ''
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(ord('A') + r) + s
    return s


# ---------------------------------------------------------------------------
# Output rendering
# ---------------------------------------------------------------------------

def render_guidance_trace(ticker: str, period_label: str, raw_text_path: Optional[Path],
                          guidance: dict, col_letter: str) -> str:
    today = datetime.now().strftime('%Y-%m-%d')
    out = []
    out.append(f"# Stage 3 Guidance Extraction — {ticker} ({period_label})\n\n")
    out.append(f"**Generated**: {today}  (`stage3_guidance.py`)\n\n")
    if raw_text_path:
        out.append(f"**Source text**: `{raw_text_path}`\n\n")
    out.append(f"**Period column**: `{col_letter}`\n\n")
    out.append("---\n\n")

    out.append("## Extracted guidance (regex; analyst confirms at CP1)\n\n")
    if not guidance:
        out.append("_No guidance patterns matched. The press release may use unusual phrasings, "
                    "be a PDF (text extraction needed), or contain only qualitative outlook. "
                    "Analyst supplies values manually._\n\n")
    else:
        out.append("| Metric | Low | High | Mid (single-point) |\n|---|---|---|---|\n")
        for metric, (lo, hi, mid) in guidance.items():
            lo_s = f"{lo:,.1f}" if lo is not None else "—"
            hi_s = f"{hi:,.1f}" if hi is not None else "—"
            mid_s = f"{mid:,.1f}" if mid is not None else "—"
            out.append(f"| `{metric}` | {lo_s} | {hi_s} | {mid_s} |\n")
    out.append("\n")
    out.append("**Notes**:\n")
    out.append("- Currency-free / scale-aware values: $-amounts converted to $M; percentages stored as decimals (0.25 = 25%).\n")
    out.append("- For FX-reporter tickers (ONON CHF, PUIG EUR, SPOT EUR), confirm currency matches reporting basis.\n")
    out.append("- Empty rows = no regex match. Check raw text manually; extend `PATTERNS` if a common phrasing was missed.\n\n")

    out.append("## Paste-ready GuidanceData snippet\n\n")
    out.append("```python\n")
    for metric, (lo, hi, mid) in guidance.items():
        if lo is not None:
            out.append(f"    ({metric!r}, {col_letter!r}, 'low'):  {lo:.4f},\n")
        if hi is not None:
            out.append(f"    ({metric!r}, {col_letter!r}, 'high'): {hi:.4f},\n")
        if mid is not None:
            out.append(f"    ({metric!r}, {col_letter!r}, 'mid'):  {mid:.4f},\n")
    out.append("```\n\n")

    out.append("## Next steps\n\n")
    out.append("- [ ] Review extracted values against the raw press release\n")
    out.append("- [ ] Add manually any metrics regex missed\n")
    out.append("- [ ] Repeat for prior 4 quarters (build the historical guide-vs-actual track record)\n")
    out.append("- [ ] Determine `archetype` (serial_beat_raiser / modest / in-line / aggressive) from track record\n")
    out.append("- [ ] Compute `empirical_half_beat` (2-yr avg beat / 2)\n")
    out.append("- [ ] Paste the GuidanceData snippet into the draft config\n")
    return ''.join(out)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description='Stage 3 — Guidance extraction from press-release text')
    ap.add_argument('ticker')
    ap.add_argument('period', help="Period label, e.g. 'Q2 FY26' or 'FY26'")
    ap.add_argument('--input', type=Path, help='Path to a press-release / shareholder-letter .txt file')
    ap.add_argument('--stdin', action='store_true', help='Read text from stdin instead of --input')
    ap.add_argument('--out-dir', type=Path, default=None,
                    help='Override output dir (default: Alt-Data/Finance/<TICKER>/Models)')
    ap.add_argument('--qualitative-revenue', default=None,
                    help="VERBATIM mgmt quote when revenue guidance is qualitative-only (no numeric "
                         "range to extract; e.g. PUIG FY26: 'continue to outperform the premium "
                         "beauty market'). Recorded in the artifact as evidence + satisfies the "
                         "required-revenue check with type='qualitative'. The quote MUST appear in "
                         "the input text (verified) — this is an evidence channel, not a bypass.")
    ap.add_argument('--qualitative-margin', default=None,
                    help="VERBATIM mgmt quote when margin guidance is qualitative-only (e.g. MZTI: "
                         "'offset through contractual pricing and our cost savings programs'). Same "
                         "verified-evidence semantics as --qualitative-revenue.")
    ap.add_argument('--config', type=Path, help='Reviewed ticker draft for exact workbook period mapping')
    ap.add_argument('--last-reported', default='Q1 FY26',
                    help="Last reported period of the ticker (for col-letter mapping); default 'Q1 FY26'")
    args = ap.parse_args()

    ticker = args.ticker.upper()

    # Get the source text
    if args.stdin:
        text = sys.stdin.read()
        src_path = None
    elif args.input:
        if not args.input.exists():
            print(f"ERROR: input file not found: {args.input}")
            sys.exit(1)
        text = args.input.read_text(encoding='utf-8', errors='replace')
        src_path = args.input
    else:
        print(f"ERROR: must provide --input <file> or --stdin")
        sys.exit(1)

    # 2026-06-05 (ONON PDF): normalize typographic ligatures + unicode dashes from PDF
    # extraction ('profit' with the fi-ligature != 'profit' broke every margin regex), then
    # collapse whitespace runs — PDF extractors emit newline-per-word, and QUALIFIER excludes
    # newlines so in-prose guidance never matches otherwise. Generic PDF artifacts.
    # 2026-06-05 (SPOT 6-K): decode HTML entities first — '&#8364;' (€) between a metric
    # label and its amount broke every table-style pattern ("Total Revenue &#8364;4.8 billion").
    import html as _html
    text = _html.unescape(text)
    for _a, _b in (('ﬁ', 'fi'), ('ﬂ', 'fl'), ('ﬀ', 'ff'), ('ﬃ', 'ffi'),
                   ('ﬄ', 'ffl'), ('–', '-'), ('—', '-'), ('’', "'")):
        text = text.replace(_a, _b)
    text = re.sub(r'\s+', ' ', text)

    print(f"[stage3] Extracting guidance from {len(text):,} chars of text...")

    # Extract
    guidance = extract_guidance(text)
    print(f"[stage3] Matched {len(guidance)} metrics: {sorted(guidance.keys())}")

    # Map period label → col letter
    default_dir = ticker_models_dir(ticker)
    if args.config is None:
        col_letter = period_to_col_letter(args.period, last_reported=args.last_reported)
    else:
        import runpy
        from model_period_layout import canonical_period, consensus_period_columns

        try:
            config = runpy.run_path(str(args.config))['CONFIG']
            if config.identity.ticker.upper() != ticker:
                raise ValueError('The reviewed config ticker must match the selected ticker')
            col_letter = consensus_period_columns(config).get(canonical_period(args.period), '')
            if not col_letter:
                raise ValueError(f'Period {args.period!r} is outside the configured model layout')
            if config.identity.output_path:
                default_dir = Path(config.identity.output_path).parent
        except (OSError, ValueError, KeyError) as exc:
            ap.exit(1, f'Could not map guidance to the model period: {exc}\n')
    print(f"[stage3] Period '{args.period}' -> col '{col_letter}'")

    # Write trace
    out_dir = args.out_dir or default_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_period = args.period.replace(' ', '_').replace('/', '_')
    trace_path = out_dir / f'{ticker}_stage3_guidance_{safe_period}.md'
    trace_md = render_guidance_trace(ticker, args.period, src_path, guidance, col_letter)
    trace_path.write_text(trace_md, encoding='utf-8')
    print(f"[stage3] Wrote {trace_path}")

    # C.5.2 M4f - emit Stage 3 inline check artifact
    # Per ARCHITECTURE.md Principle 3 + ROADMAP C.5.2. Verifies Q+1 mgmt guidance
    # has the minimum required metrics (revenue + gross_margin) per Stage 4 data-
    # coverage spec. Catches the failure mode where guidance text was processed
    # but no metrics were range-extracted (regex misses).
    import json as _json
    from datetime import datetime as _dt
    # 2026-06-01: archetype-aware required metrics. Q+1 guidance must have revenue AND at least one
    # MARGIN/PROFIT metric — but NOT necessarily gross_margin. Marketplaces / op-margin guiders (e.g.
    # EBAY) guide operating margin + revenue + EPS and never issue gross-margin guidance; SaaS guide
    # gross margin. Either satisfies the data-coverage minimum. (Prior hardcode `{revenue, gross_margin}`
    # false-FAILed every op-margin guider.) Only loosens gross_margin→any-margin; gross-margin guiders
    # still pass via gross_margin.
    # 2026-06-11 (UNH): + 'mcr' — a payer's numeric medical-care-ratio guide IS its margin guide.
    MARGIN_METRICS = {'gross_margin', 'op_income', 'adj_op_income', 'adj_ebitda', 'adj_ebitda_margin', 'op_margin', 'mcr'}
    # 2026-06-11 (RBLX, first FCF-primary guider): a profitability ANCHOR need not be a margin —
    # some companies guide CASH FLOW (OCF/FCF) quantitatively as their headline profitability metric
    # and issue NO numeric margin (RBLX Q2-26: revenue +29-34%, bookings +8-12%, OCF $260-275M,
    # FCF $230-245M — no margin line). A quantitative FCF guide is a STRONGER calibration anchor than
    # a margin, so it satisfies the Q+1 profitability requirement. Generic (any FCF-guider); symmetric
    # to the 2026-06-01 gross_margin→any-margin broadening for op-margin guiders (EBAY). NOT a
    # target-defect exemption — RBLX genuinely guides FCF quantitatively.
    CASHFLOW_METRICS = {'fcf', 'adj_fcf', 'ocf', 'operating_cash_flow'}
    OPTIONAL_METRICS = {'capex', 'eps'}
    found = set(guidance.keys())
    have_revenue = 'revenue' in found
    # 2026-06-05 (PUIG FY26): qualitative-revenue evidence channel. Some reporters guide
    # revenue qualitatively only ("outperform the premium beauty market") — no numeric
    # range exists to extract. --qualitative-revenue supplies the VERBATIM quote; it must
    # actually appear in the input text (substring check on whitespace-normalized text)
    # or it is REJECTED — an evidence channel, not a bypass.
    _qual_rev = getattr(args, 'qualitative_revenue', None)
    qual_rev_verified = False
    if _qual_rev and not have_revenue:
        _q_norm = re.sub(r'\s+', ' ', _qual_rev).strip().lower()
        if _q_norm and _q_norm in text.lower():
            qual_rev_verified = True
            have_revenue = True
            print(f"[stage3] Qualitative revenue guidance VERIFIED in text: \"{_qual_rev[:80]}\"")
        else:
            print(f"[stage3] REJECTED --qualitative-revenue: quote not found in input text.")
    # profitability anchor = a numeric margin OR a numeric cash-flow guide (FCF-guider archetype)
    have_margin = bool(found & MARGIN_METRICS) or bool(found & CASHFLOW_METRICS)
    # 2026-06-06 (MZTI Q4 FY26): qualitative-MARGIN evidence channel — symmetric to
    # --qualitative-revenue above. Qualitative-only guiders (MZTI: "offset through contractual
    # pricing and our cost savings programs ... continued margin improvement") guide margin
    # direction without a numeric range. Verbatim quote must appear in the input text or REJECTED.
    _qual_mgn = getattr(args, 'qualitative_margin', None)
    qual_mgn_verified = False
    if _qual_mgn and not have_margin:
        _m_norm = re.sub(r'\s+', ' ', _qual_mgn).strip().lower()
        if _m_norm and _m_norm in text.lower():
            qual_mgn_verified = True
            have_margin = True
            print(f"[stage3] Qualitative margin guidance VERIFIED in text: \"{_qual_mgn[:80]}\"")
        else:
            print(f"[stage3] REJECTED --qualitative-margin: quote not found in input text.")
    missing_required = []
    if not have_revenue:
        missing_required.append('revenue')
    if not have_margin:
        missing_required.append('margin (gross_margin OR op_income/adj_op_income/adj_ebitda_margin)')
    have_optional = found & OPTIONAL_METRICS

    checks = [
        {'name': 'q1_required_metrics_present',
         'description': 'Q+1 revenue + a margin metric (gross_margin for SaaS / op-income for op-margin guiders) range-extracted.',
         'required': ['revenue', 'a margin metric (gross_margin OR op_income/adj_op_income/adj_ebitda_margin)'],
         'found': sorted(found & ({'revenue'} | MARGIN_METRICS | CASHFLOW_METRICS))
                  + (['revenue (qualitative, quote verified in text)'] if qual_rev_verified else [])
                  + (['margin (qualitative, quote verified in text)'] if qual_mgn_verified else []),
         'qualitative_revenue_quote': (_qual_rev if qual_rev_verified else None),
         'qualitative_margin_quote': (_qual_mgn if qual_mgn_verified else None),
         'missing': missing_required,
         'pass': len(missing_required) == 0},
        {'name': 'optional_metrics_count',
         'description': 'Optional metrics extracted - higher coverage = better.',
         'found': sorted(have_optional),
         'count': len(have_optional),
         'pass': True,
         'warn': len(have_optional) == 0},
        {'name': 'period_col_mapped',
         'description': 'Period label resolved to a Model-tab col letter.',
         'period': args.period,
         'col_letter': col_letter,
         'pass': col_letter is not None},
    ]
    pass_status = 'PASS' if all(c['pass'] for c in checks) else 'FAIL'
    any_warn = any(c.get('warn', False) for c in checks)
    check_doc = {
        'ticker': ticker,
        'stage': '3',
        'gate_type': 'inline_per_stage',
        'generated_at': _dt.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'period': args.period,
        'col_letter': col_letter,
        'pass_status': pass_status,
        'any_warn': any_warn,
        'counts': {'fail': sum(1 for c in checks if not c['pass']),
                   'pass': sum(1 for c in checks if c['pass'])},
        'checks': checks,
        'guidance': (
            f'PASS - Q+1 required metrics present; optional={sorted(have_optional)}. '
            f'Stage 4 cons load next.'
            if pass_status == 'PASS' else
            f'FAIL - Q+1 missing required metrics {sorted(missing_required)}. '
            'Common remediations: (a) extract from PDF press release (text quality varies); '
            '(b) widen the regex in extract_guidance for non-standard mgmt phrasing; '
            '(c) verify mgmt actually guided on these metrics this period.'
        ),
    }
    check_path = out_dir / f'{ticker}_stage3_check_{safe_period}.json'
    pointer_path = out_dir / f'{ticker}_stage3_check.json'
    payload = _json.dumps(check_doc, indent=2, default=str)
    check_path.write_text(payload, encoding='utf-8')
    pointer_path.write_text(payload, encoding='utf-8')
    print(f"[stage3] Wrote {check_path} - pass_status={check_doc['pass_status']}")

    if pass_status != 'PASS':
        sys.exit(1)


if __name__ == '__main__':
    main()
