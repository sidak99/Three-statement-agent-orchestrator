"""Stage 1b value-match — remediates the keyword-library shortcut.

Per spec `Alt-Data/skills/3statement_orchestrator_agent.md` §Stage 1b and
[[project-phase4-locked-sequence-2026-05-26]] Step 4:

  1. Agent provides reported {IS: {line: value}, BS: ..., CF: ...} dict
     (WebFetch press release + extract IS/BS/CF tables)
  2. Python opens Canalyst, reads latest-period numeric value for every row
     in IS/BS/CF sections
  3. Value-matches each Canalyst row to a reported line by numeric equality
     (within ε)
  4. Detects multi-row bundles (combinations of Canalyst rows summing to a
     reported line)
  5. Auto-detects sign-flip (IFRS reporters: abs(canalyst_value) == reported)
  6. Applies small semantic dictionary to map canonical accounting concepts
     → firm-template slots (r232..r336)
  7. Falls back to keyword-library when value-match has no candidate

CLI:
    python stage1b_value_match.py <TICKER> --reported <reported.json>
                                            [--canalyst-path <override>]
                                            [--last-reported "Q1 FY26"]
                                            [--epsilon 0.5]

Input JSON schema (agent produces via WebFetch + extract):
{
  "ticker": "HUBS",
  "period": "Q1 FY26",
  "reporting_basis": "GAAP",
  "currency": "USD",
  "scale_factor": 1.0,                         # multiplier to bring to $M (default 1.0)
  "IS": {
    "Total revenue": 880.995,
    "Cost of revenue": 145.694,
    "Sales and marketing": 386.431,
    "Research and development": 234.193,
    "General and administrative": 85.640,
    "Restructuring": 1.094,
    "Provision for income taxes": 6.740,
    "Net income": 32.554,
    ...
  },
  "BS": { ... },
  "CF": { ... }
}
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from project_paths import models_dir as ticker_models_dir
from typing import Optional

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage1_research import find_canalyst_path


# ---------------------------------------------------------------------------
# Semantic dictionary: canonical reported-line concepts → firm-template slots
# Much smaller than the Canalyst-label keyword library because it deals in
# accounting concepts, not ticker-specific phrasings.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Per-slot preferences (Option 1 — pushes precision from 92% toward 100%).
#
# Universal scoring (filter ratio rows, GAAP boost) gets to ~92%. The remaining
# 8% of mismatches are due to per-slot quirks where the firm template's preferred
# Canalyst block differs from what universal rules would pick:
#   - COGS/S&M/R&D/G&A: GAAP-compact ", mm" format in Operating Expense Summary
#   - Cash: exact-label-match row (not the rolled-up "Cash + restricted")
#   - Shares Diluted: prefer "Adjusted" label
#   - Total Revenue: Segment Summary block (NOT Consolidated Summary KPI block)
#   - Tax: GAAP-prefixed long-form row (handled by universal GAAP boost)
#
# Each entry maps reported-line keyword → list of (preference_kind, value, score_delta).
# Multiple preferences can apply; lower pick_score wins.
# ---------------------------------------------------------------------------

REPORTED_LINE_PREFERENCES = {
    # IS slots — KEY RULE: de-prioritize KPI/Build summary blocks, prefer IS data blocks
    # Universal pattern: prefer rows AFTER the top KPI summary (top 100 rows of any
    # Canalyst typically = forecast/summary block); prefer rows IN identifiable IS data
    # blocks (As Reported / Revised IS / Operating Expense Summary).
    'total revenue': [
        ('not_in_block', 'Consolidated Summary', -10),
        ('not_in_block', 'Revenue Build', -10),
        # When BOTH Segment Summary AND Revised IS exist (HUBS case), GT prefers
        # Segment Summary. When only Revised IS exists (ONON case), it wins by default.
        # Equal boost + earlier-row insertion-order tiebreak picks the right one.
        ('in_block', 'Segment Summary', -10),
        ('in_block', 'Revised Income Statement', -10),
        ('in_block', 'Income Statement - As Reported', -5),
    ],
    'net revenue': [
        ('not_in_block', 'Consolidated Summary', -10),
        ('not_in_block', 'Revenue Build', -10),
        ('in_block', 'Segment Summary', -10),
        ('in_block', 'Revised Income Statement', -10),
        ('in_block', 'Income Statement - As Reported', -5),
    ],
    'cost of revenue': [
        ('not_in_block', 'Revenue Build', -5),
        ('suffix', ', mm', -6), ('prefix', 'gaap', -2),
        ('in_block', 'Operating Expense Summary', -6),
        ('in_block', 'Revised Income Statement', -4),
    ],
    'cost of goods sold': [
        ('not_in_block', 'Revenue Build', -5),
        ('suffix', ', mm', -6), ('prefix', 'gaap', -2),
        ('in_block', 'Operating Expense Summary', -6),
        ('in_block', 'Revised Income Statement', -4),
    ],
    'cost of sales': [
        ('not_in_block', 'Revenue Build', -5),
        ('suffix', ', mm', -6), ('prefix', 'gaap', -2),
        ('in_block', 'Revised Income Statement', -4),
    ],
    'sales and marketing': [('suffix', ', mm', -6), ('prefix', 'gaap', -2),
                              ('in_block', 'Operating Expense Summary', -6)],
    'research and development': [('suffix', ', mm', -6), ('prefix', 'gaap', -2),
                                   ('in_block', 'Operating Expense Summary', -6)],
    'general and administrative': [('suffix', ', mm', -6), ('prefix', 'gaap', -2),
                                     ('in_block', 'Operating Expense Summary', -6)],
    'selling, general and administrative': [('suffix', ', mm', -6), ('prefix', 'gaap', -2)],
    'sg&a': [('not_in_block', 'Revenue Build', -5),
              ('in_block', 'Revised Income Statement', -6)],
    'restructuring': [('suffix', ', mm', -6), ('prefix', 'gaap', -2)],
    'basic weighted average shares': [('contains', 'wab', -8),
                                        ('in_block', 'Share Count Analysis', -4),
                                        ('in_block', 'Income Statement', -4)],
    'diluted weighted average shares': [('contains', 'adjusted', -8), ('contains', 'wad', -3),
                                          ('in_block', 'Share Count Analysis', -4)],
    # BS slots — exclude WC-forecasting subsections (Ending X EoP, mm style); prefer BS Summary block
    'cash and cash equivalents': [('exact_label', '', -15)],
    'restricted cash': [('exact_label', '', -10)],
    'short-term investments': [('exact_label', '', -8)],
    'accounts receivable': [('exact_label', '', -8), ('not_in_block', 'Working Capital', -6)],
    'trade receivables': [('exact_label', '', -8),
                            ('not_in_block', 'Ending Trade Receivable', -8),
                            ('in_block', 'Balance Sheet', -6)],
    'trade and other receivables': [('exact_label', '', -8),
                                       ('in_block', 'Balance Sheet', -6)],
    'inventories': [('exact_label', '', -8), ('in_block', 'Balance Sheet', -6)],
    'goodwill': [('exact_label', '', -8)],
    'accounts payable': [('exact_label', '', -8), ('in_block', 'Balance Sheet', -6)],
    'trade payables': [('exact_label', '', -8), ('in_block', 'Balance Sheet', -6)],
    'property and equipment': [('exact_label', '', -8),
                                  ('not_in_block', 'PP&E EoP', -8),
                                  ('in_block', 'Balance Sheet', -6)],
    'property, plant and equipment': [('exact_label', '', -8),
                                         ('not_in_block', 'PP&E EoP', -8),
                                         ('in_block', 'Balance Sheet', -6)],
    'right-of-use assets': [('exact_label', '', -8),
                               ('not_in_block', 'ROU Assets EoP', -8),
                               ('in_block', 'Balance Sheet', -6)],
    'intangible assets': [('exact_label', '', -8), ('in_block', 'Balance Sheet', -6)],
    'common stock': [('exact_label', '', -8)],
    'additional paid-in capital': [('exact_label', '', -8)],
    'accumulated deficit': [('exact_label', '', -8)],
    'treasury stock': [('exact_label', '', -8)],
    'accumulated other comprehensive': [('contains', 'accumulated', -8)],
}


REPORTED_LINE_TO_SLOT = {
    # ---- IS slots ----
    'total revenue':                  232,
    'net revenue':                    232,
    'revenue':                        232,
    'net sales':                      232,
    'total net sales':                232,
    'cost of revenue':                233,
    'cost of goods sold':             233,
    'cost of sales':                  233,
    'cogs':                           233,
    'sales and marketing':            235,
    's&m':                            235,
    'selling and marketing':          235,
    'marketing':                      236,
    'research and development':       237,
    'r&d':                            237,
    'product development':            237,
    'general and administrative':     238,
    'g&a':                            238,
    'selling, general and administrative': 238,
    'sg&a':                           238,
    'administrative expenses':        238,
    'restructuring':                  239,
    'restructuring charges':          239,
    'severance':                      239,
    'impairment':                     240,
    'goodwill impairment':            240,
    'asset impairment':               240,
    'interest expense':               243,
    'interest income':                244,
    'other income':                   244,
    'other (expense) income':         244,
    'financial income':               244,
    'net financial income':           244,
    'foreign exchange':               245,
    'fx gain':                        245,
    'fx loss':                        245,
    'other income (expense), net':    245,   # NVDA — equity-investment gains (separate from interest income)
    'other income, net':              245,
    'gain on equity securities':      245,
    'unrealized gain on investments': 245,
    'provision for income taxes':     247,
    'income tax expense':             247,
    'provision for taxes':            247,
    'tax provision':                  247,
    'shares basic':                   252,
    'basic weighted average shares':  252,
    'shares diluted':                 253,
    'diluted weighted average shares':253,
    'discontinued operations':        254,
    'equity method':                  254,
    'non-controlling interest':       254,
    'nci':                            254,

    # ---- BS slots ----
    'cash and cash equivalents':      259,
    'restricted cash':                260,
    'short-term investments':         261,
    'marketable securities':          261,
    'marketable debt securities':     261,   # NVDA semis
    'marketable equity securities':   261,   # NVDA semis (will conflict-and-bundle with debt)
    'accounts receivable':            262,
    'trade receivables':              262,
    'trade and other receivables':    262,
    'inventory':                      263,
    'inventories':                    263,
    'prepaid expenses':               264,
    'deferred commissions':           264,
    'prepaid expenses and other current assets': 265,
    'other current assets':           265,
    'property and equipment':         267,
    'property plant and equipment':   267,
    'capitalized software':           267,
    'right-of-use assets':            268,
    'operating lease right-of-use':   268,
    'operating lease assets':         268,   # NVDA — distinct from 'right-of-use'
    'goodwill':                       269,
    'intangible assets':              270,
    'other intangibles':              270,
    'long-term investments':          271,
    'non-marketable securities':      271,   # NVDA — strategic equity stakes (CoreWeave etc.)
    'other assets':                   272,
    'other non-current assets':       272,
    'deferred tax assets':            272,
    'deferred income tax assets':     272,   # NVDA
    'accounts payable':               275,
    'trade payables':                 275,
    'trade and other payables':       275,
    'accrued expenses':               276,
    'accrued compensation':           276,
    'accrued liabilities':            276,
    'accrued and other current liabilities': 276,   # NVDA
    'short-term debt':                277,
    'current portion of long-term debt':277,
    'revolving credit facility':      277,
    'current maturities of long-term debt':277,
    'convertible senior notes, current':278,
    'deferred revenue':               279,
    'contract liabilities':           279,
    'long-term debt':                 280,
    'convertible senior notes':       280,
    'long-term debt, less current maturities':280,
    'term loan':                      281,
    'operating lease liabilities':    282,
    'lease liabilities':              282,
    'lease liabilities, net of current portion':283,
    'deferred revenue, net of current portion':283,
    'other long-term liabilities':    283,
    'other non-current liabilities':  283,
    'deferred tax liabilities':       283,
    'employee benefit obligations':   283,
    'common stock':                   286,
    'share capital':                  286,
    'additional paid-in capital':     287,
    'apic':                           287,
    'capital reserves':               287,
    'share premium':                  287,
    'accumulated deficit':            288,
    'retained earnings':              288,
    'treasury stock':                 289,
    'treasury shares':                289,
    'accumulated other comprehensive':290,
    'other comprehensive income':     290,
    'aoci':                           290,
    'non-controlling interests':      292,
    # 2026-06-05 (ONON IFRS labels — generic Swiss/IFRS reporter conventions):
    'other reserves':                 290,
    'other current operating liabilities': 276,
    'other current operating assets': 264,
    'income tax liabilities':         283,
    'current provisions':             283,
    'non-current provisions':         283,
    # 2026-06-05 (PUIG FY25 — Spanish/European IFRS annual-accounts labels):
    'distribution expenses':          235,
    'advertising and promotion expenses': 236,
    'other operational income and expenses': 239,
    'income tax':                     247,   # bare form ('Income tax' line, Spanish IFRS)
    'property, plant and equipment':  267,
    'investments in associates and joint ventures': 271,
    'unrealized gains reserve':       290,
    'cumulative translation adjustment': 290,
    'non-current bank borrowings':    280,
    'current bank borrowings':        278,
    'provisions and other liabilities': 283,
    'reserves and retained earnings': 288,
    'other current liabilities':      276,
    'income tax payable':             276,

    # 2026-06-05 (SPOT IFRS labels — spelling/word-order variants of existing entries):
    'finance income':                 244,
    'finance costs':                  243,
    'long term investments':          271,
    'short term investments':         261,
    'other paid in capital':          287,

    # ---- CF slots ----
    'net income (cf)':                297,
    'net loss (cf)':                  297,
    'depreciation and amortization':  298,
    'stock-based compensation':       300,
    'share based compensation':       300,
    'sbc':                            300,
    'deferred income taxes':          302,
    'deferred taxes':                 302,
    'change in accounts receivable':  305,
    'change in trade receivables':    305,
    'change in inventory':            306,
    'change in prepaid expenses':     306,
    'change in accounts payable':     307,
    'change in trade payables':       307,
    'change in accrued expenses':     308,
    'change in deferred revenue':     309,
    'change in contract liabilities': 309,
    'capital expenditures':           311,
    'purchases of property and equipment':311,
    'acquisition of a business':      312,
    'business combinations':          312,
    'business combination':           312,
    'purchases of investments':       313,
    'maturities of investments':      313,
    'capitalization of software':     314,
    'acquisition of intangible assets':315,
    'purchases of intangible assets': 315,
    'proceeds from issuance of debt': 319,
    'proceeds from loans and borrowings':319,
    'repayment of debt':              321,
    'repayment of loans and borrowings':321,
    'proceeds from stock option exercises':325,
    'taxes paid related to sbc':      327,
    'share repurchases':              329,
    'repurchase of common stock':     329,
    'dividends paid':                 330,
    'distributions to shareholders':  330,
    # 2026-06-05 (SPOT CF label variants):
    'share-based compensation expense': 300,
    'purchases of short term investments': 313,
    'sales and maturities of short term investments': 313,
    'proceeds from exercise of stock options': 325,
    'repurchases of ordinary shares': 329,
    'repayment of exchangeable notes': 321,
    'payments for employee taxes withheld': 327,
    # 2026-06-05 (PUIG FY25 — European IFRS CF labels):
    'changes in working capital':     304,
    'issuance bank borrowings':       319,
    'repayment bank borrowings and interests': 321,
    'effect of exchange rate':        333,
    'fx effect':                      333,

    # 2026-06-06 (MZTI — US packaged-food/staples reporter label conventions):
    'other, net':                     244,   # non-operating income line (interest income on cash, misc)
    'taxes based on income':          247,
    'shares outstanding - basic':     252,
    'shares outstanding - diluted':   253,
    'cash and equivalents':           259,   # bare form (vs 'cash and cash equivalents')
    'receivables':                    262,   # bare form; CF change-lines use 'change in receivables' (longer key wins)
    'other noncurrent assets':        272,   # no-hyphen variant
    'other noncurrent liabilities':   283,   # no-hyphen variant
    'common stock in treasury':       289,   # longer than 'common stock' -> wins longest-match
    'change in receivables':          305,
    'change in inventories':          306,
    'payments for property additions': 311,
    'payment of dividends':           330,
    'principal payments for finance leases': 321,
    'tax withholdings for stock-based compensation': 327,  # longer than 'stock-based compensation' -> wins
}


# ---------------------------------------------------------------------------
# Canalyst row scanning
# ---------------------------------------------------------------------------

def find_check_rows(labels: list) -> dict:
    """Find IS/CF/BS Check anchors (same as keyword-library version)."""
    out = {}
    for i, v in enumerate(labels):
        if not isinstance(v, str):
            continue
        s = v.strip()
        if s == 'IS Check':
            out['is'] = i + 1
        elif s == 'CF Check':
            out['cf'] = i + 1
        elif s == 'BS Check':
            out['bs'] = i + 1
    return out


def scan_canalyst_values(canalyst_path: Path, last_reported: str) -> dict:
    """For each Canalyst row in IS/BS/CF sections, read the LATEST-period numeric
    value. Uses iter_rows for fast read_only-mode scanning (random cell access via
    ws.cell() is O(n) per call in read_only mode; iter_rows is O(n) total).

    Returns: dict[(section, canalyst_row)] = (numeric_value, canalyst_label).
    """
    import re
    wb = openpyxl.load_workbook(str(canalyst_path), data_only=True, read_only=True)
    # 2026-06-05 (PUIG): the Canalyst paste lives in 'Pasted_financials' when the supplied
    # path is the OUTPUT workbook (whose own 'Model' sheet is OUR model, not Canalyst).
    # Prefer it when present; print which sheet was scanned (loud probe — no silent
    # fallback per the GTLB probe lesson).
    _sheet = 'Pasted_financials' if 'Pasted_financials' in wb.sheetnames else 'Model'
    ws = wb[_sheet]
    print(f"[stage1b_vm] Scanning sheet '{_sheet}' of {Path(canalyst_path).name}")

    # Step 1: parse last_reported into the Canalyst r5 label format
    m = re.match(r'Q(\d)\s+FY(\d+)', last_reported)
    if m:
        q = m.group(1); fy = int(m.group(2))
        cal_year = 2000 + fy if fy < 50 else 1900 + fy
        target_label = f'Q{q}-{cal_year}'
    else:
        target_label = last_reported

    # Step 2: ONE pass — read col 1..300 of rows 5 + 1..1400 via iter_rows.
    # We need:
    #   - all of col A (labels) for every row up to ~1400
    #   - all of row 5 (period labels) for cols 1..300
    #   - the value at (every row, last_reported_period column)
    #
    # Strategy: read first ~1400 rows × cols 1..300. Use iter_rows once.
    MAX_ROW = 1500
    MAX_COL = 250
    rows_data: list[tuple] = []  # list of (row_idx, col_A_label, full_row_tuple)
    row_idx = 0
    for row_tup in ws.iter_rows(min_row=1, max_row=MAX_ROW, min_col=1, max_col=MAX_COL,
                                  values_only=True):
        row_idx += 1
        rows_data.append((row_idx, row_tup[0], row_tup))
    wb.close()

    # Step 3: locate last_reported_period column from row 5
    r5_row = next((r for r in rows_data if r[0] == 5), None)
    if r5_row is None:
        raise ValueError("Row 5 missing in Canalyst Model tab")
    r5_tup = r5_row[2]
    last_period_col = None
    for c_idx, v in enumerate(r5_tup, start=1):
        if v == target_label:
            last_period_col = c_idx
            break
    if last_period_col is None:
        raise ValueError(f"Could not find period column for {last_reported!r} "
                          f"(target label {target_label!r}) in Canalyst row 5")

    # Step 4: collect (row, label, value) triples; section-classify via Check anchors
    full_labels = [None] * len(rows_data)
    for r_idx, lbl, _ in rows_data:
        if isinstance(lbl, str):
            full_labels[r_idx - 1] = lbl

    check_rows = find_check_rows(full_labels)
    is_check = check_rows.get('is', 1000)
    cf_check = check_rows.get('cf', 2000)
    bs_check = check_rows.get('bs', 3000)

    # SECTION HEADER detection (Fix C 2026-05-26 — use real headers, not Check anchors).
    # IS Check at r391 is a VALIDATION row, NOT the bottom of the IS section. The
    # IS-As-Reported block extends past IS Check (e.g., HUBS r509 GAAP Tax). Use real
    # section headers from col A labels to bound:
    #   IS  section: from row 1 to row of 'Cash Flow Summary' (or 'Cumulative Cash Flow' / 'Cash Flow Statement')
    #   CF  section: quarterly subsection — between FIRST Ending Cash Balance + 1 and CF Check
    #   BS  section: from 'Balance Sheet Summary' header to BS Check
    def _find_header_row(needle: str, after: int = 0, before: int = 99999) -> Optional[int]:
        for i, v in enumerate(full_labels):
            r = i + 1
            if r <= after or r >= before:
                continue
            if isinstance(v, str) and needle.lower() in v.lower():
                return r
        return None

    # Find the FIRST Cash-Flow header — bounds end of IS section
    cf_header = (_find_header_row('Cumulative Cash Flow') or
                 _find_header_row('Cash Flow Summary') or
                 _find_header_row('Cash Flow Statement') or
                 cf_check)
    bs_header = _find_header_row('Balance Sheet Summary') or _find_header_row('Balance Sheet') or cf_check + 1
    # CF quarterly subsection
    ec_rows = [i + 1 for i, v in enumerate(full_labels)
                if isinstance(v, str) and 'Ending Cash Balance' in v and (i + 1) < cf_check]
    cf_qtr_start = ec_rows[0] + 1 if len(ec_rows) >= 2 else cf_header

    # Subtotal/Check rows to EXCLUDE entirely from value-match candidates (Fix D 2026-05-26).
    # BS Check evaluates to ~0; reported small values like -$0.003M Treasury match within
    # epsilon and produce false positives. Same for IS Check / CF Check / total subtotals.
    EXCLUDE_LABEL_PREFIXES = ('IS Check', 'BS Check', 'CF Check', 'Model Checks',
                                'Total Assets', 'Total Liabilities', 'Total Equity',
                                'Total Current Assets', 'Total Non-Current Assets',
                                'Total Current Liabilities', 'Total Non-Current liab',
                                'Net Change in Cash', 'Net CFO', 'Net CFI', 'Net CFF',
                                'CFO before WC', 'EBT', 'EBIT', 'EBITDA',
                                'Total stock-based compensation', 'Total D&A',
                                'Total GAAP Gross Profit')

    def _is_excluded_subtotal(label: str) -> bool:
        if not isinstance(label, str): return False
        l = label.strip()
        return any(l.startswith(p) for p in EXCLUDE_LABEL_PREFIXES)

    out: dict[tuple[str, int], tuple[float, str]] = {}
    for r_idx, label, row_tup in rows_data:
        if not isinstance(label, str):
            continue
        # last_period_col is 1-indexed; row_tup is 0-indexed
        if last_period_col - 1 >= len(row_tup):
            continue
        value = row_tup[last_period_col - 1]
        if not isinstance(value, (int, float)):
            continue
        # Skip subtotal/Check rows
        if _is_excluded_subtotal(label):
            continue
        # Section classification per real headers
        if r_idx < cf_header:
            section = 'IS'
        elif cf_qtr_start <= r_idx <= cf_check:
            section = 'CF'
        elif bs_header <= r_idx <= bs_check:
            section = 'BS'
        else:
            section = 'OTHER'
        out[(section, r_idx)] = (float(value), label.strip())

    # Precompute row→block map for per-slot preference rules
    row_blocks = precompute_row_blocks(full_labels)
    # Attach blocks to the return — caller passes both to value_match
    return out, row_blocks


# ---------------------------------------------------------------------------
# Value matching
# ---------------------------------------------------------------------------

RATIO_LABEL_PATTERNS = (
    '%', 'y/y', 'q/q', 'growth,', 'growth rate', ', days', 'mix, %',
    'per share', 'per customer', 'margin, %', 'rate, %',
)


def _is_ratio_label(label: str) -> bool:
    """True if the label looks like a derivative ratio / growth row, not a primary $.
    Examples that return True:
      'Accounts receivable, Y/Y Change, %'
      'Subscription revenue growth, %'
      'Inventory days'
      'Operating margin, %'
    """
    if not isinstance(label, str):
        return False
    l = label.lower()
    return any(p in l for p in RATIO_LABEL_PATTERNS)


def _has_gaap_marker(label: str) -> bool:
    """True if label starts with or contains 'GAAP' (not 'Non-GAAP')."""
    if not isinstance(label, str):
        return False
    l = label.lower()
    return 'gaap' in l and 'non-gaap' not in l and 'non gaap' not in l


def precompute_row_blocks(full_labels: list) -> dict:
    """For each row, identify the most-recent named section header above it.
    Returns dict[row_idx (1-indexed)] = block_name.

    Used by REPORTED_LINE_PREFERENCES 'in_block' / 'not_in_block' rules to
    disambiguate same-value Canalyst rows across different sheet blocks (e.g., HUBS
    r19 'Total revenue, mm' in Consolidated Summary vs r114 'Total revenue, mm' in
    Segment Summary).
    """
    HEADER_PATTERNS = (
        # Top KPI / forecasting blocks (de-prioritized by 'not_in_block' rules)
        'Consolidated Summary', 'Revenue Build', 'Segment Summary',
        # Operating expense + margin analysis blocks
        'Operating Expense Summary', 'Margin Analysis',
        # IS-data blocks (preferred by 'in_block' rules)
        'Segmented Results', 'Income Statement - As Reported', 'Revised Income Statement',
        'Adjusted Numbers - As Reported', 'Income Statement', 'Profit and Loss',
        # Other identifiable sub-blocks
        'Share Count Analysis', 'Guidance Analysis',
        # Cash flow blocks
        'Cumulative Cash Flow', 'Cash Flow Summary', 'Cash Flow Statement',
        # Balance sheet block
        'Balance Sheet Summary', 'Balance Sheet',
        # Working capital / forecasting sub-blocks
        'Working Capital Forecasting', 'Lease',
        # ONON-style forecasting subsections (frequently contain *_EoP, mm rows that
        # are different from the BS section's actual line items)
        'Ending Trade Receivable', 'PP&E EoP', 'ROU Assets EoP',
    )
    blocks: dict[int, str] = {}
    current = ''
    for i, v in enumerate(full_labels):
        r = i + 1
        if isinstance(v, str):
            for p in HEADER_PATTERNS:
                if p.lower() in v.lower():
                    current = p
                    break
        blocks[r] = current
    return blocks


def _apply_preferences(line_label: str, canalyst_label: str, canalyst_row: int,
                        row_blocks: dict) -> float:
    """Look up reported-line-keyword preferences and compute score delta to apply.
    Returns the SUM of score_delta for every preference rule that fires.
    Negative deltas BOOST the candidate (lower pick_score = better).
    """
    if not line_label:
        return 0.0
    ll_lower = line_label.lower().strip()
    cl_lower = canalyst_label.lower().strip() if isinstance(canalyst_label, str) else ''
    block = row_blocks.get(canalyst_row, '')
    total = 0.0

    # Find applicable preference set: longest substring match in REPORTED_LINE_PREFERENCES
    best_kw = None
    for kw in REPORTED_LINE_PREFERENCES:
        if kw in ll_lower and (best_kw is None or len(kw) > len(best_kw)):
            best_kw = kw
    if best_kw is None:
        return 0.0

    for rule in REPORTED_LINE_PREFERENCES[best_kw]:
        kind, value, delta = rule
        applied = False
        if kind == 'suffix' and cl_lower.endswith(value.lower()):
            applied = True
        elif kind == 'prefix' and cl_lower.startswith(value.lower()):
            applied = True
        elif kind == 'contains' and value.lower() in cl_lower:
            applied = True
        elif kind == 'exact_label':
            # Compare normalized labels for equality
            if cl_lower == ll_lower:
                applied = True
        elif kind == 'in_block' and value.lower() in (block or '').lower():
            applied = True
        elif kind == 'not_in_block' and value.lower() not in (block or '').lower():
            applied = True
        if applied:
            total += delta
    return total


def value_match(reported: dict, canalyst_rows: dict, epsilon: float = 0.5,
                 last_reported: str = '', row_blocks: Optional[dict] = None) -> dict:
    """For each reported line, find Canalyst row(s) whose latest-period value matches
    (within epsilon). Returns: dict[reported_line_label] = list of candidates,
    each {'canalyst_row', 'canalyst_label', 'canalyst_value', 'sign_flip', 'section',
          'diff', 'confidence', 'pick_score'}.

    Picker rules (Fixes A + B 2026-05-26 — push precision toward 100%):
      - Fix A: Drop ratio/% rows ('Y/Y Change, %', 'growth, %', 'days') from
        candidate set entirely. They coincidentally match $-values (e.g., HUBS
        r1193 'Accounts receivable, Y/Y Change, %' value 0.003 matched r289
        Treasury stock $-0.003M).
      - Fix B: Boost GAAP-prefixed labels in IS section (e.g., r509 'GAAP
        Provision for Taxes' wins over r386 'Income tax provision' when both
        match the same value).

    Auto-detects sign-flip: if abs(canalyst_value) ~= reported_value, sign_flip=True.
    """
    out: dict[str, list] = {}

    for section in ('IS', 'BS', 'CF'):
        section_lines = reported.get(section, {}) or {}
        section_rows = {k: v for k, v in canalyst_rows.items() if k[0] == section}

        for line_label, reported_value in section_lines.items():
            if not isinstance(reported_value, (int, float)):
                continue
            candidates = []
            for (sec, row), (canalyst_value, canalyst_label) in section_rows.items():
                # Fix A: skip ratio/% rows entirely — they shouldn't compete with $-valued slots
                if _is_ratio_label(canalyst_label):
                    continue

                confidence = None
                diff = None
                sign_flip = False

                # Exact match
                if abs(canalyst_value - reported_value) <= epsilon:
                    confidence = 'EXACT'
                    diff = canalyst_value - reported_value
                    sign_flip = False
                # Sign-flip match (abs equals)
                elif (abs(abs(canalyst_value) - abs(reported_value)) <= epsilon
                       and canalyst_value * reported_value < 0):
                    confidence = 'SIGN-FLIP'
                    diff = canalyst_value + reported_value
                    sign_flip = True

                if confidence is None:
                    continue

                # Fix B: pick_score boost for GAAP-prefixed labels (IS section only)
                # Lower pick_score = better (sorted ascending). Subtract from base so GAAP wins.
                pick_score = abs(diff) if diff is not None else 0
                if section == 'IS' and _has_gaap_marker(canalyst_label):
                    pick_score -= 10  # strong GAAP preference

                # Option-1 per-slot preferences (REPORTED_LINE_PREFERENCES)
                if row_blocks is not None:
                    pick_score += _apply_preferences(line_label, canalyst_label, row, row_blocks)

                candidates.append({
                    'canalyst_row':   row,
                    'canalyst_label': canalyst_label,
                    'canalyst_value': canalyst_value,
                    'sign_flip':      sign_flip,
                    'section':        section,
                    'diff':           diff,
                    'confidence':     confidence,
                    'pick_score':     pick_score,
                })

            # Sort: EXACT > SIGN-FLIP; within same confidence, lowest pick_score wins.
            # No row-order or label-content tiebreak — empirically tested both ("prefer
            # later row" + "prefer exact label match") and BOTH regressed because
            # different slots have inconsistent preferences:
            #   - COGS/S&M/R&D/G&A: GT prefers the GAAP-prefixed compact "X, mm" row in
            #     Operating Expense Summary block (~r140-200 in HUBS)
            #   - Tax: GT prefers the GAAP-prefixed IS-As-Reported block row (~r509)
            #   - Total Revenue: GT prefers Segment Summary block (~r114 in HUBS) — NOT
            #     the Consolidated Summary KPI block (~r19) which has identical label/value
            #   - Cash: GT prefers exact-label-match (e.g., r1201 'Cash and cash
            #     equivalents' over r1203 'Cash, cash equivalents, and restricted cash')
            #   - Shares Diluted: GT prefers 'Adjusted' label (r537) over plain (r536)
            # These preferences are per-slot, not universal. Stage 1b v1 picks via GAAP
            # boost + lowest diff; remaining ambiguities surface in trace.md for
            # analyst CP1 review (which the orchestrator workflow already requires).
            candidates.sort(key=lambda c: (
                0 if c['confidence'] == 'EXACT' else 1,
                c['pick_score'],
            ))
            out[f"{section}|{line_label}"] = candidates

    return out


# ---------------------------------------------------------------------------
# Map reported lines → firm-template slots via semantic dictionary
# ---------------------------------------------------------------------------

# Subtotal / derived lines: legitimately have NO template slot (computed by the model).
# Classified 'subtotal_skip' (informational) instead of polluting the divergence list —
# and crucially they no longer STEAL slots via substring (e.g. 'Earnings before income
# taxes' matching the 'income tax' keyword stole r247 from the real tax line — UNH 2026-06-11).
SUBTOTAL_SKIP_RE = re.compile(
    # '^total ' EXCEPT revenue/sales lines — 'Total revenues'/'Total net sales' IS the core
    # r232 top line, not a derived subtotal.
    r'^(total (?!revenue|net sales|sales)|net earnings|net income$|net (loss) income$'
    r'|earnings from operations|operating income$'
    r'|earnings before income taxes|income before income taxes'
    r'|cash flows? (from|used|provided)|(net )?(increase|decrease) in cash'
    r'|basic earnings per share|diluted earnings per share|earnings per share)',
    re.IGNORECASE,
)

# Sector-specific semantic-dictionary extensions: a sector module may define
# <SECTOR>_REPORTED_LINE_EXTENSIONS (e.g. sector_kpis/healthcare.py
# HEALTHCARE_REPORTED_LINE_EXTENSIONS). Keys may be section-scoped with an
# 'is|' / 'bs|' / 'cf|' prefix to disambiguate labels that collide across
# statements (e.g. 'medical costs payable' = BS r276 level vs CF r308 change).
# Merged AFTER the global dict so sector entries take precedence. (UNH 2026-06-11 —
# first consumer of the healthcare extensions, which existed but were never wired in.)
_SECTOR_EXTENSION_MODULES = {
    'healthcare': 'HEALTHCARE_REPORTED_LINE_EXTENSIONS',
}


def load_sector_extensions(ticker: str, out_dir: Path | None = None) -> dict:
    """Best-effort: read the ticker's sector from its draft/built config and merge the
    sector module's REPORTED_LINE_EXTENSIONS. Returns {} when unresolvable."""
    import importlib
    sector = None
    for mod_name in (f"config_examples.{ticker.lower()}_config",):
        try:
            m = importlib.import_module(mod_name)
            sector = getattr(getattr(m, 'CONFIG', None), 'identity', None)
            sector = getattr(sector, 'sector', None)
            break
        except Exception:
            pass
    if sector is None:
        # Fall back to the Stage-1 draft config file (regex — it may not be importable)
        draft = (out_dir or ticker_models_dir(ticker)) / f'{ticker.lower()}_stage1_draft_config.py'
        if draft.exists():
            m = re.search(r"sector\s*=\s*'([^']+)'", draft.read_text(encoding='utf-8'))
            if m:
                sector = m.group(1)
    if not sector:
        return {}
    attr = _SECTOR_EXTENSION_MODULES.get(sector.strip().lower())
    if not attr:
        return {}
    try:
        smod = importlib.import_module(f"sector_kpis.{sector.strip().lower()}")
        ext = getattr(smod, attr, {}) or {}
        print(f"[stage1b_vm] merged {len(ext)} {sector} sector dictionary extensions")
        return dict(ext)
    except Exception as e:
        print(f"[stage1b_vm] sector-extension load failed ({e}) — continuing with global dict")
        return {}


_ACTIVE_EXTENSIONS: dict = {}


def map_to_template_slot(line_label: str, section: str = '') -> Optional[int]:
    """Match reported line label (e.g. 'Cost of revenue') to firm-template slot
    via REPORTED_LINE_TO_SLOT semantic dictionary (+ sector extensions). Case-insensitive
    substring match. Section-scoped keys ('bs|medical costs payable') win over plain keys.
    Subtotal/derived lines return the sentinel -1 (skip — no slot expected)."""
    label_l = line_label.lower().strip()
    if SUBTOTAL_SKIP_RE.match(label_l):
        return -1
    sec_l = (section or '').lower().strip()
    merged = {**REPORTED_LINE_TO_SLOT, **_ACTIVE_EXTENSIONS}
    # Exact match: section-scoped first, then plain
    if sec_l and f"{sec_l}|{label_l}" in merged:
        return merged[f"{sec_l}|{label_l}"]
    if label_l in merged:
        return merged[label_l]
    # Substring: pick the LONGEST matching keyword (most specific); section-scoped
    # keys participate only in their own section (prefix stripped for the contains test).
    best_kw = None
    best_slot = None
    for kw, slot in merged.items():
        if '|' in kw:
            kw_sec, kw_body = kw.split('|', 1)
            if kw_sec != sec_l:
                continue
            kw_eff = kw_body
        else:
            kw_eff = kw
        if kw_eff in label_l and (best_kw is None or len(kw_eff) > len(best_kw)):
            best_kw = kw_eff
            best_slot = slot
    return best_slot


# ---------------------------------------------------------------------------
# Build CanalystRowMaps from value-match results
# ---------------------------------------------------------------------------

def detect_multi_row_bundle(target_value: float, canalyst_rows: dict, section: str,
                             epsilon: float = 0.5, max_combos: int = 5000) -> list:
    """For an unmatched reported value, search 2 and 3-row combinations of Canalyst
    rows in the same section that sum to within epsilon.

    Returns: list of bundle candidates, each {'rows': [(row, sign), ...], 'sum', 'diff'}.
    Sorted by smallest absolute diff. Cap at 3 candidates returned.

    Performance: BS section ~50 rows → C(50,2)=1225 pairs + C(50,3)=19600 triples. With
    candidate filtering to non-trivial values (>0.5M absolute), drops to ~100-300 rows
    typically, well under max_combos cap.
    """
    # Pull rows for this section with meaningful values
    section_rows = [(r, v, lbl) for (sec, r), (v, lbl) in canalyst_rows.items()
                     if sec == section and abs(v) > 0.1]
    bundles = []
    combo_count = 0

    # Try 2-row combinations (including sign variations)
    for i in range(len(section_rows)):
        for j in range(i + 1, len(section_rows)):
            if combo_count >= max_combos:
                break
            combo_count += 1
            r1, v1, _ = section_rows[i]
            r2, v2, _ = section_rows[j]
            # Try both sign-flip combinations
            for s1 in (False, True):
                for s2 in (False, True):
                    val1 = -v1 if s1 else v1
                    val2 = -v2 if s2 else v2
                    total = val1 + val2
                    if abs(total - target_value) <= epsilon:
                        bundles.append({
                            'rows': [(r1, s1), (r2, s2)],
                            'sum': total, 'diff': total - target_value,
                        })

    # Try 3-row combinations if no 2-row found
    if not bundles:
        for i in range(len(section_rows)):
            for j in range(i + 1, len(section_rows)):
                for k in range(j + 1, len(section_rows)):
                    if combo_count >= max_combos:
                        break
                    combo_count += 1
                    r1, v1, _ = section_rows[i]
                    r2, v2, _ = section_rows[j]
                    r3, v3, _ = section_rows[k]
                    # 3-row: only test no-sign-flip + all-sign-flip (skip mixed for perf)
                    for signs in [(False, False, False), (True, True, True)]:
                        total = sum((-vv if s else vv) for vv, s in zip([v1, v2, v3], signs))
                        if abs(total - target_value) <= epsilon:
                            bundles.append({
                                'rows': list(zip([r1, r2, r3], signs)),
                                'sum': total, 'diff': total - target_value,
                            })

    bundles.sort(key=lambda b: abs(b['diff']))
    return bundles[:3]


def build_canalyst_row_maps(matches: dict, reported: dict,
                              canalyst_rows: Optional[dict] = None,
                              epsilon: float = 0.5) -> dict:
    """Combine: reported line → template slot (semantic dict) + reported line →
    Canalyst row (value match) → template slot → (canalyst_row, sign_flip).

    For lines with no single-row match, attempts multi-row bundle detection
    (search combinations of 2-3 Canalyst rows in same section summing to
    reported value within epsilon).
    """
    is_rows: dict[int, tuple] = {}
    bs_rows: dict[int, tuple] = {}
    cf_rows: dict[int, tuple] = {}
    unmatched: list[dict] = []

    for key, candidates in matches.items():
        section, line_label = key.split('|', 1)
        slot = map_to_template_slot(line_label, section)
        if slot == -1:
            unmatched.append({'section': section, 'line': line_label, 'reason': 'subtotal_skip'})
            continue
        if slot is None:
            unmatched.append({'section': section, 'line': line_label, 'reason': 'no_slot_match'})
            continue
        # Zero-value guard: a reported 0 "matching" a Canalyst 0 is meaningless and can
        # bind a slot to an unrelated row (UNH 2026-06-11: 'Common share repurchases' $0
        # matched 'Gains on dispositions' $0 and stole the r329 buyback slot).
        rep_val = reported.get(section, {}).get(line_label)
        if isinstance(rep_val, (int, float)) and abs(rep_val) <= epsilon:
            unmatched.append({'section': section, 'line': line_label, 'reason': 'zero_value_skip'})
            continue
        if not candidates:
            # No single-row match — try multi-row bundle detection.
            # Guard: NEVER bundle share-count lines — a share count is a single row by nature,
            # and small integers match random row combinations (UNH 2026-06-11: Basic shares 906
            # "bundled" from two unrelated rows). Surface as no_value_match for CP1 instead.
            if 'share' in line_label.lower():
                unmatched.append({'section': section, 'line': line_label, 'reason': 'no_value_match',
                                  'reported_value': reported.get(section, {}).get(line_label)})
                continue
            reported_value = reported.get(section, {}).get(line_label)
            bundle = None
            if canalyst_rows is not None and isinstance(reported_value, (int, float)):
                bundles = detect_multi_row_bundle(reported_value, canalyst_rows, section, epsilon)
                if bundles:
                    bundle = bundles[0]  # pick best (smallest diff)
            if bundle:
                target = is_rows if section == 'IS' else bs_rows if section == 'BS' else cf_rows
                if slot not in target:
                    target[slot] = list(bundle['rows'])  # store as list of (row, sign_flip) tuples
                else:
                    unmatched.append({
                        'section': section, 'line': line_label,
                        'reason': f'slot_conflict (bundle would overwrite r{slot}; conflict with existing mapping)',
                    })
                continue
            unmatched.append({'section': section, 'line': line_label, 'reason': 'no_value_match',
                              'reported_value': reported_value})
            continue
        # Pick best candidate (sorted EXACT first by value_match)
        best = candidates[0]
        target = is_rows if section == 'IS' else bs_rows if section == 'BS' else cf_rows
        # Conflict: slot already mapped to a different row?
        existing = target.get(slot)
        existing_row = existing[0] if isinstance(existing, tuple) else None
        if existing is not None and existing_row != best['canalyst_row']:
            unmatched.append({
                'section': section, 'line': line_label,
                'reason': f'slot_conflict (slot r{slot} already mapped to canalyst r{existing_row}; '
                            f'this line wants canalyst r{best["canalyst_row"]})',
            })
            continue
        target[slot] = (best['canalyst_row'], best['sign_flip'])

    return {
        'is_rows': is_rows,
        'bs_rows': bs_rows,
        'cf_rows': cf_rows,
        'unmatched': unmatched,
    }


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def render_maps_py(ticker: str, row_maps: dict, reported_meta: dict) -> str:
    """Render paste-ready CanalystRowMaps Python snippet."""
    today = datetime.now().strftime('%Y-%m-%d')
    period = reported_meta.get('period', '')
    out = []
    out.append(f'# Stage 1b VALUE-MATCH CanalystRowMaps — {today}')
    out.append(f'# Period: {period}')
    out.append(f'# Method: value-matched against reported {{line: value}} from {reported_meta.get("source", "press release")}')
    out.append(f'#')
    out.append(f'# Per spec §Stage 1b — uses reported financials as canonical structure,')
    out.append(f'# auto-detects sign-flip for IFRS reporters.')
    out.append('')
    out.append('from ticker_config import CanalystRowMaps')
    out.append('')
    out.append(f'{ticker}_ROW_MAPS = CanalystRowMaps(')

    for section, key in [('IS', 'is_rows'), ('BS', 'bs_rows'), ('CF', 'cf_rows')]:
        out.append(f'    {key}={{')
        rows = row_maps[key]
        for slot in sorted(rows):
            val = rows[slot]
            if isinstance(val, list):
                # Multi-row bundle: emit as [(row, sign), (row, sign), ...]
                bundle_str = '[' + ', '.join(f'({r}, {s})' for r, s in val) + ']'
                out.append(f'        {slot}: {bundle_str},  # AUTO-DETECTED BUNDLE — analyst CP1 verifies')
            else:
                can_row, sign_flip = val
                out.append(f'        {slot}: ({can_row}, {sign_flip}),')
        out.append('    },')
    out.append('    validation_rows={},  # Populated by analyst at CP1 or via Stage 1b keyword fallback')
    out.append(')')
    return '\n'.join(out) + '\n'


def render_trace_md(ticker: str, reported: dict, row_maps: dict,
                     matches: dict, epsilon: float, last_reported: str) -> str:
    today = datetime.now().strftime('%Y-%m-%d')
    out = []
    out.append(f"# Stage 1b VALUE-MATCH trace — {ticker}\n\n")
    out.append(f"**Generated**: {today}  (`stage1b_value_match.py`)\n\n")
    out.append(f"**Latest reported period**: {last_reported}\n\n")
    out.append(f"**Match epsilon**: ±${epsilon}M\n\n")
    out.append("---\n\n")

    # Summary
    total_reported = sum(len(reported.get(s, {}) or {}) for s in ('IS', 'BS', 'CF'))
    total_matched = sum(len(row_maps[k]) for k in ('is_rows', 'bs_rows', 'cf_rows'))
    out.append("## Summary\n\n")
    out.append(f"- Reported lines processed: **{total_reported}** "
                f"(IS: {len(reported.get('IS', {}))}, BS: {len(reported.get('BS', {}))}, "
                f"CF: {len(reported.get('CF', {}))})\n")
    out.append(f"- Successfully matched to template slots: **{total_matched}** "
                f"(IS: {len(row_maps['is_rows'])}, BS: {len(row_maps['bs_rows'])}, "
                f"CF: {len(row_maps['cf_rows'])})\n")
    out.append(f"- Unmatched: **{len(row_maps['unmatched'])}** — see below for analyst review\n\n")

    # Per-section matched rows
    for section, key in [('IS', 'is_rows'), ('BS', 'bs_rows'), ('CF', 'cf_rows')]:
        rows = row_maps[key]
        if not rows:
            continue
        out.append(f"## {section} — matched (slot → Canalyst row)\n\n")
        out.append("| Slot | Canalyst row | Sign-flip | Reported line | Canalyst label | Reported value | Canalyst value |\n")
        out.append("|---|---|---|---|---|---|---|\n")
        for slot in sorted(rows):
            val = rows[slot]
            if isinstance(val, list):
                # bundle row — show summary
                bundle_rows = ', '.join(f"r{r}({'-' if s else '+'})" for r, s in val)
                out.append(f"| r{slot} | BUNDLE: {bundle_rows} | — | (multi-row) | — | — | — |\n")
                continue
            can_row, sign_flip = val
            # Find the reported line that drove this match (by reverse lookup)
            reported_line = '?'
            reported_value = '?'
            canalyst_label = '?'
            canalyst_value = '?'
            for k, cands in matches.items():
                sec, line = k.split('|', 1)
                if sec != section: continue
                for c in cands:
                    if c['canalyst_row'] == can_row:
                        reported_line = line
                        reported_value = f"${reported.get(section, {}).get(line, 0):,.2f}M"
                        canalyst_label = c['canalyst_label'][:50]
                        canalyst_value = f"${c['canalyst_value']:,.2f}M"
                        break
            out.append(f"| r{slot} | r{can_row} | {'Y' if sign_flip else ''} | {reported_line} | `{canalyst_label}` | {reported_value} | {canalyst_value} |\n")
        out.append("\n")

    # Unmatched
    if row_maps['unmatched']:
        out.append("## Unmatched lines (analyst CP1 review required)\n\n")
        out.append("| Section | Reported line | Reason | Notes |\n|---|---|---|---|\n")
        for um in row_maps['unmatched']:
            notes = ''
            if um['reason'] == 'no_value_match':
                notes = f"reported ${um.get('reported_value', 0):,.2f}M — try multi-row bundle (combinations summing to this value) OR fall back to keyword library `stage1b_canalyst_maps.py`"
            elif um['reason'] == 'no_slot_match':
                notes = 'extend `REPORTED_LINE_TO_SLOT` semantic dictionary OR map manually'
            elif um['reason'] in ('subtotal_skip', 'zero_value_skip'):
                notes = 'informational — subtotal/derived or zero-value line; no slot expected'
            elif um['reason'].startswith('slot_conflict'):
                notes = 'two reported lines competing for same slot — pick the more authoritative one'
            out.append(f"| {um['section']} | {um['line']} | {um['reason']} | {notes} |\n")
        out.append("\n")

    out.append("---\n\n")
    out.append("## CP1 review checklist for analyst\n\n")
    out.append(f"- [ ] Verify all matched rows in the table above — confirm each slot/Canalyst-row pairing\n")
    out.append(f"- [ ] Review unmatched lines — usually because:\n")
    out.append(f"      - Reported line is a SUBTOTAL (e.g. 'Total opex') — these don't map to slots; skip\n")
    out.append(f"      - Reported line is BUNDLED in Canalyst (e.g. multiple Canalyst rows sum to it); manually configure multi-row bundle\n")
    out.append(f"      - Reported line uses uncommon phrasing — extend `REPORTED_LINE_TO_SLOT` semantic dictionary\n")
    out.append(f"- [ ] For IFRS reporters (ONON / PUIG / BIRK / SPOT), spot-check SIGN-FLIP detections — "
                f"COGS / opex / tax should be sign_flip=True (Canalyst stores as negative)\n")
    out.append(f"- [ ] Re-run with adjusted epsilon if value matching missed lines due to scale (e.g. $-thousands vs $M)\n")
    out.append(f"- [ ] Fall back to `stage1b_canalyst_maps.py` for any slot the value-match couldn't fill — "
                f"the keyword library is the SAFETY NET, not primary path\n")
    return ''.join(out)


# ---------------------------------------------------------------------------
# M1 — reported_structure.json (verification + divergence-audit artifact)
# Per ARCHITECTURE.md Principle 2: the FIXED firm template is the comparability
# backbone. This artifact records what mapped cleanly to template slots vs what
# diverged (no honest slot), so CP1 review can audit the mapping deterministically
# instead of inspecting render_trace_md by eye. Never replaces the template as
# primary structure — only records the mapping outcome.
# ---------------------------------------------------------------------------

def render_reported_structure_json(ticker: str, reported: dict, row_maps: dict,
                                     matches: dict, last_reported: str) -> dict:
    """Emit the M1 verification artifact as a dict (caller json.dumps).

    Schema:
      {
        ticker, period, generated_at, source, purpose,
        summary: { total_reported_lines, mapped_value_match, mapped_bundle,
                   unmapped_no_value_match, unmapped_no_slot, slot_conflicts,
                   divergence_flagged },
        mappings: [ { section, reported_line, reported_value, template_slot,
                      match_method, canalyst_rows: [{row, sign_flip, label,
                      value}], diff, confidence, divergence_flag, notes } ],
        divergences: [ { section, reported_line, reported_value, reason,
                          divergence_flag, guidance } ]
      }

    `divergence_flag` is True when a reported line has no honest template slot
    OR when value-match required a bundle (since bundles are heuristic).
    """
    now_iso = datetime.now().strftime('%Y-%m-%dT%H:%M:%S')

    # Build a reverse-index: (section, canalyst_row) -> (line_label, candidate)
    # so we can recover the reported line that drove each (slot -> can_row) entry.
    by_can_row: dict[tuple, tuple] = {}
    for key, cands in matches.items():
        sec, line = key.split('|', 1)
        for c in cands:
            by_can_row[(sec, c['canalyst_row'])] = (line, c)

    mappings: list[dict] = []
    for section, sec_key in [('IS', 'is_rows'), ('BS', 'bs_rows'), ('CF', 'cf_rows')]:
        rows = row_maps.get(sec_key, {})
        for slot in sorted(rows):
            val = rows[slot]
            if isinstance(val, list):
                # Multi-row bundle
                can_rows_payload = []
                for r, s in val:
                    entry = by_can_row.get((section, r))
                    if entry:
                        _line, c = entry
                        can_rows_payload.append({
                            'row': r, 'sign_flip': s,
                            'label': c.get('canalyst_label', ''),
                            'value': c.get('canalyst_value', None),
                        })
                    else:
                        can_rows_payload.append({'row': r, 'sign_flip': s,
                                                  'label': '', 'value': None})
                # Reported line: take the section's reported lines that have
                # this slot as semantic target (best-effort — bundles always
                # come from one reported line that triggered detect_multi_row_bundle).
                reported_line = ''
                reported_value: Optional[float] = None
                for line_lbl, rv in (reported.get(section, {}) or {}).items():
                    if map_to_template_slot(line_lbl) == slot:
                        reported_line = line_lbl
                        reported_value = rv if isinstance(rv, (int, float)) else None
                        break
                mappings.append({
                    'section': section,
                    'reported_line': reported_line,
                    'reported_value': reported_value,
                    'template_slot': slot,
                    'match_method': 'bundle',
                    'canalyst_rows': can_rows_payload,
                    'diff': None,
                    'confidence': 'BUNDLE',
                    # Bundles are heuristic — flag for CP1 attention even though
                    # the value sums match within epsilon.
                    'divergence_flag': True,
                    'notes': 'auto-detected multi-row bundle; verify the Canalyst rows actually compose this reported line',
                })
                continue

            can_row, sign_flip = val
            entry = by_can_row.get((section, can_row))
            reported_line = entry[0] if entry else ''
            cand = entry[1] if entry else None
            reported_value = (reported.get(section, {}) or {}).get(reported_line)
            mappings.append({
                'section': section,
                'reported_line': reported_line,
                'reported_value': reported_value if isinstance(reported_value, (int, float)) else None,
                'template_slot': slot,
                'match_method': 'value_match',
                'canalyst_rows': [{
                    'row': can_row, 'sign_flip': sign_flip,
                    'label': (cand.get('canalyst_label', '') if cand else ''),
                    'value': (cand.get('canalyst_value', None) if cand else None),
                }],
                'diff': (cand.get('diff') if cand else None),
                'confidence': (cand.get('confidence') if cand else None),
                'divergence_flag': False,
                'notes': '',
            })

    # Divergences = unmatched lines that have no honest template home (or had
    # a slot conflict — also a divergence by definition).
    divergences: list[dict] = []
    for um in row_maps.get('unmatched', []):
        reason = um.get('reason', '')
        if reason == 'no_value_match':
            guidance = ('Try multi-row bundle (combinations of Canalyst rows summing '
                        'to this value), OR fall back to keyword library `stage1b_canalyst_maps.py`, '
                        'OR map to nearest template slot at CP1 and record the divergence here.')
        elif reason == 'no_slot_match':
            guidance = ('No semantic-dictionary match — extend `REPORTED_LINE_TO_SLOT` '
                        'OR map to nearest template slot at CP1 (e.g. "Other current assets" → r266) '
                        'and flag the mapping; never silently drop the line.')
        elif reason.startswith('slot_conflict'):
            guidance = ('Two reported lines competing for the same template slot — pick the more '
                        'authoritative one; the other should be mapped to a divergent slot or rolled '
                        'into a comparable line. Flag the chosen treatment.')
        elif reason in ('subtotal_skip', 'zero_value_skip'):
            guidance = ('Informational only — subtotal/derived line (computed by the model) or a '
                        'zero-value period; no template slot expected. NOT a divergence.')
        else:
            guidance = 'Review at CP1 and decide treatment.'
        divergences.append({
            'section': um.get('section'),
            'reported_line': um.get('line'),
            'reported_value': um.get('reported_value'),
            'reason': reason,
            'divergence_flag': reason not in ('subtotal_skip', 'zero_value_skip'),
            'guidance': guidance,
        })

    # Summary counts
    n_value_match = sum(1 for m in mappings if m['match_method'] == 'value_match')
    n_bundle = sum(1 for m in mappings if m['match_method'] == 'bundle')
    n_no_value = sum(1 for d in divergences if d['reason'] == 'no_value_match')
    n_no_slot = sum(1 for d in divergences if d['reason'] == 'no_slot_match')
    n_conflict = sum(1 for d in divergences if str(d['reason']).startswith('slot_conflict'))
    total_reported = sum(len(reported.get(s, {}) or {}) for s in ('IS', 'BS', 'CF'))

    return {
        'ticker': ticker,
        'period': last_reported,
        'generated_at': now_iso,
        'source': 'stage1b_value_match.py',
        'purpose': ('M1 verification artifact per ARCHITECTURE.md §3 Principle 2. '
                     'Records what mapped cleanly to fixed firm-template slots (comparability '
                     'backbone) vs what diverged. Template stays primary; divergences are '
                     'mapped to nearest slot at CP1 + flagged here, never silently dropped.'),
        'summary': {
            'total_reported_lines': total_reported,
            'mapped_value_match': n_value_match,
            'mapped_bundle': n_bundle,
            'unmapped_no_value_match': n_no_value,
            'unmapped_no_slot': n_no_slot,
            'slot_conflicts': n_conflict,
            'subtotal_or_zero_skips': sum(1 for d in divergences if not d['divergence_flag']),
            'divergence_flagged': sum(1 for m in mappings if m['divergence_flag'])
                                   + sum(1 for d in divergences if d['divergence_flag']),
        },
        'mappings': mappings,
        'divergences': divergences,
    }


# ---------------------------------------------------------------------------
# C.5.2 M4a — Stage 1b inline check gate
# Per ARCHITECTURE.md Principle 3 + ROADMAP §C.5.2. Catches mapping defects at the
# stage that introduces them (not at terminal Stage 7 critique). Builder refuses to
# advance to Stage 2 if pass_status != PASS.
# ---------------------------------------------------------------------------

# Recall thresholds. Below threshold = WARN (mapping has gaps, but build can still
# proceed); below hard_floor = FAIL (mapping coverage too thin to trust the build).
_BS_RECALL_WARN_BELOW = 0.70
_BS_RECALL_HARD_FLOOR = 0.40
_IS_RECALL_WARN_BELOW = 0.70
_IS_RECALL_HARD_FLOOR = 0.40
_DIVERGENCE_WARN_AT = 10   # >= this many unmapped / conflict lines => WARN
_DIVERGENCE_HARD_AT = 30   # >= this many => FAIL


def compute_stage1b_check(ticker: str, reported: dict, row_maps: dict, matches: dict,
                            structure_doc: dict, epsilon: float, last_reported: str) -> dict:
    """Build the Stage 1b inline check artifact.

    Checks (all must PASS for pass_status='PASS'):
      1. value_match_within_epsilon — every mapped (slot, canalyst_row) pair has
         abs(canalyst_value - reported_value) <= epsilon. Bundles excluded
         (the sum is matched, not individual rows).
      2. IS_recall — fraction of reported IS lines that got a slot mapping.
      3. BS_recall — fraction of reported BS lines that got a slot mapping.
      4. divergence_count_under_floor — number of unmapped + slot-conflict lines.

    Returns a dict ready to JSON-dump.
    """
    now_iso = datetime.now().strftime('%Y-%m-%dT%H:%M:%S')

    # --- Check 1: value_match_within_epsilon -----------------------------------------
    n_checked = 0
    off_rows: list[dict] = []
    for sec_key in ('is_rows', 'bs_rows', 'cf_rows'):
        rows = row_maps.get(sec_key, {})
        section = {'is_rows': 'IS', 'bs_rows': 'BS', 'cf_rows': 'CF'}[sec_key]
        for slot, val in rows.items():
            if isinstance(val, list):
                continue  # bundles: sum is matched, individual rows skipped
            n_checked += 1
            can_row, sign_flip = val
            # 2026-06-04 CROSS-PAIRING FIX (MNDY): candidate lists are value-proximity-based, so
            # SEVERAL reported lines can list the same canalyst_row as a candidate (D&A $3.848
            # listed AR-change r894 |-3.818| as a near-value candidate). The old loop paired the
            # mapped row with the FIRST such line (dict order) — crossing lines and producing
            # phantom epsilon failures while the true owner (diff≈0) sat further down. Fix:
            # among all lines whose candidates include can_row, pair the MIN-|diff| line (the
            # one the mapping was actually built from).
            best = None  # (abs_diff, line, rep_val, can_val, effective_can, diff)
            for k, cands in matches.items():
                if not k.startswith(f"{section}|"):
                    continue
                _line = k.split('|', 1)[1]
                for c in cands:
                    if c['canalyst_row'] != can_row:
                        continue
                    rep_val = (reported.get(section, {}) or {}).get(_line)
                    if rep_val is None:
                        continue
                    can_val = c['canalyst_value']
                    effective_can = -can_val if sign_flip else can_val
                    diff = effective_can - rep_val
                    if best is None or abs(diff) < best[0]:
                        best = (abs(diff), _line, rep_val, can_val, effective_can, diff)
                    break  # one candidate entry per line for this can_row
            if best is not None and best[0] > epsilon:
                _, _line, rep_val, can_val, effective_can, diff = best
                off_rows.append({
                    'section': section, 'slot': slot, 'canalyst_row': can_row,
                    'reported_line': _line, 'reported_value': rep_val,
                    'canalyst_value': can_val, 'sign_flip': sign_flip,
                    'effective_value': effective_can, 'diff': diff,
                })
    check_vm = {
        'name': 'value_match_within_epsilon',
        'description': f'Every mapped (slot, canalyst_row) pair has |canalyst − reported| ≤ ${epsilon}M.',
        'n_checked': n_checked, 'n_off': len(off_rows),
        'epsilon': epsilon,
        'pass': len(off_rows) == 0,
        'off_rows': off_rows[:20],
    }

    # --- Checks 2 + 3: IS / BS recall ------------------------------------------------
    # Denominator excludes subtotal/derived + zero-value lines (no slot EXPECTED for those —
    # counting them deflated recall and made the floor meaningless for statement formats with
    # many subtotal rows, e.g. UNH payer IS. 2026-06-11).
    _skips = {(u.get('section'), u.get('line')) for u in row_maps.get('unmatched', [])
              if u.get('reason') in ('subtotal_skip', 'zero_value_skip')}

    def _recall(section: str, mapped_count: int) -> float:
        total = len(reported.get(section, {}) or {})
        total -= sum(1 for (s, _l) in _skips if s == section)
        return (mapped_count / total) if total > 0 else 1.0
    n_is_mapped = len(row_maps.get('is_rows', {}))
    n_bs_mapped = len(row_maps.get('bs_rows', {}))
    is_recall = _recall('IS', n_is_mapped)
    bs_recall = _recall('BS', n_bs_mapped)
    check_is_recall = {
        'name': 'IS_recall_above_floor',
        'description': f'≥{_IS_RECALL_HARD_FLOOR:.0%} of reported IS lines mapped to a template slot.',
        'recall': round(is_recall, 3),
        'warn_below': _IS_RECALL_WARN_BELOW,
        'hard_floor': _IS_RECALL_HARD_FLOOR,
        'mapped': n_is_mapped,
        'total_reported': len(reported.get('IS', {}) or {}),
        'pass': is_recall >= _IS_RECALL_HARD_FLOOR,
        'warn': is_recall < _IS_RECALL_WARN_BELOW,
    }
    check_bs_recall = {
        'name': 'BS_recall_above_floor',
        'description': f'≥{_BS_RECALL_HARD_FLOOR:.0%} of reported BS lines mapped to a template slot.',
        'recall': round(bs_recall, 3),
        'warn_below': _BS_RECALL_WARN_BELOW,
        'hard_floor': _BS_RECALL_HARD_FLOOR,
        'mapped': n_bs_mapped,
        'total_reported': len(reported.get('BS', {}) or {}),
        'pass': bs_recall >= _BS_RECALL_HARD_FLOOR,
        'warn': bs_recall < _BS_RECALL_WARN_BELOW,
    }

    # --- Check 4: divergence count under floor ---------------------------------------
    n_div = sum(1 for u in row_maps.get('unmatched', [])
                if u.get('reason') not in ('subtotal_skip', 'zero_value_skip'))
    check_div = {
        'name': 'divergence_count_under_floor',
        'description': (f'< {_DIVERGENCE_HARD_AT} unmapped + slot-conflict reported lines. '
                         f'Each divergence is a reported line with no honest template slot.'),
        'n_divergences': n_div,
        'warn_at': _DIVERGENCE_WARN_AT,
        'hard_at': _DIVERGENCE_HARD_AT,
        'pass': n_div < _DIVERGENCE_HARD_AT,
        'warn': n_div >= _DIVERGENCE_WARN_AT,
    }

    # --- Check 5: core P&L lines mapped (requirement-driven; agent flaw #1) -----------
    # Revenue (template r232) + COGS (r233) are the lines everything keys off — margins, the
    # whole forecast, the DCF. A high overall IS-recall % can still hide a missing top line, so
    # require these core rows to have a Canalyst mapping EXPLICITLY. Verified 2026-06-02: all
    # fleet configs map revenue->is_rows[232], COGS->is_rows[233] (positive control).
    _is = row_maps.get('is_rows', {})
    _core = {232: 'revenue', 233: 'COGS'}
    _core_missing = sorted(f"r{r}({nm})" for r, nm in _core.items() if r not in _is)
    check_core = {
        'name': 'core_pnl_lines_mapped',
        'description': 'Core P&L rows revenue(r232) + COGS(r233) have a Canalyst mapping.',
        'core_missing': _core_missing,
        'pass': not _core_missing,
    }

    checks = [check_vm, check_is_recall, check_bs_recall, check_div, check_core]
    all_pass = all(c['pass'] for c in checks)
    any_warn = any(c.get('warn', False) for c in checks)
    pass_status = 'PASS' if all_pass else 'FAIL'

    return {
        'ticker': ticker,
        'stage': '1b',
        'gate_type': 'inline_per_stage',
        'generated_at': now_iso,
        'period': last_reported,
        'epsilon': epsilon,
        'checks': checks,
        'pass_status': pass_status,
        'any_warn': any_warn,
        'guidance': (
            'PASS — builder may proceed to Stage 2 BuildTabPlan.'
            if all_pass else
            'FAIL — fix mapping issues before Stage 2. Common remediations: '
            '(a) extend REPORTED_LINE_TO_SLOT semantic dictionary for unmapped lines; '
            '(b) increase --epsilon for value-match if scale differences (e.g. thousands vs millions); '
            '(c) review off_rows for bad sign-flip detection on IFRS reporters; '
            '(d) fall back to stage1b_canalyst_maps.py keyword library for unmapped slots.'
        ),
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description='Stage 1b value-match — remediates keyword-library shortcut')
    ap.add_argument('ticker')
    ap.add_argument('--reported', type=Path, required=True,
                    help='JSON file with reported {IS, BS, CF} line items (agent-provided)')
    ap.add_argument('--canalyst-path', type=Path, default=None)
    ap.add_argument('--last-reported', default=None,
                    help='Override last_reported_period (default: read from Canalyst)')
    ap.add_argument('--epsilon', type=float, default=0.5,
                    help='Value-match tolerance in $M (default: 0.5)')
    ap.add_argument('--out-dir', type=Path, default=None)
    args = ap.parse_args()

    ticker = args.ticker.upper()

    if not args.reported.exists():
        print(f"ERROR: reported JSON not found: {args.reported}")
        sys.exit(1)
    reported = json.loads(args.reported.read_text(encoding='utf-8'))
    print(f"[stage1b_vm] Loaded reported: IS({len(reported.get('IS', {}))}) "
          f"BS({len(reported.get('BS', {}))}) CF({len(reported.get('CF', {}))})")

    # Determine last_reported_period
    last_reported = args.last_reported or reported.get('period')
    if not last_reported:
        from stage1_research import extract_canalyst_metadata
        canalyst_path = find_canalyst_path(ticker, args.canalyst_path)
        meta = extract_canalyst_metadata(canalyst_path)
        last_reported = meta.last_reported_period
    print(f"[stage1b_vm] last_reported: {last_reported}")

    canalyst_path = find_canalyst_path(ticker, args.canalyst_path)
    print(f"[stage1b_vm] Canalyst: {canalyst_path}")

    print(f"[stage1b_vm] Scanning Canalyst values at period column...")
    canalyst_rows, row_blocks = scan_canalyst_values(canalyst_path, last_reported)
    print(f"[stage1b_vm]   {len(canalyst_rows)} (section, row) values loaded; "
          f"{len(set(row_blocks.values()))} distinct blocks")

    print(f"[stage1b_vm] Value-matching reported lines to Canalyst rows (eps=${args.epsilon}M)...")
    matches = value_match(reported, canalyst_rows, epsilon=args.epsilon,
                          last_reported=last_reported, row_blocks=row_blocks)
    matched_count = sum(1 for cands in matches.values() if cands)
    print(f"[stage1b_vm]   {matched_count}/{len(matches)} reported lines have >=1 Canalyst candidate")

    print(f"[stage1b_vm] Mapping to template slots via semantic dictionary + bundle detection...")
    global _ACTIVE_EXTENSIONS
    _ACTIVE_EXTENSIONS = load_sector_extensions(ticker, args.out_dir)
    row_maps = build_canalyst_row_maps(matches, reported, canalyst_rows=canalyst_rows,
                                        epsilon=args.epsilon)
    total = sum(len(row_maps[k]) for k in ('is_rows', 'bs_rows', 'cf_rows'))
    print(f"[stage1b_vm]   {total} slots populated ({len(row_maps['is_rows'])} IS / "
          f"{len(row_maps['bs_rows'])} BS / {len(row_maps['cf_rows'])} CF); "
          f"{len(row_maps['unmatched'])} unmatched")

    # Write artefacts
    out_dir = args.out_dir or ticker_models_dir(ticker)
    out_dir.mkdir(parents=True, exist_ok=True)
    maps_path = out_dir / f'{ticker.lower()}_stage1b_value_match_maps.py'
    trace_path = out_dir / f'{ticker}_stage1b_value_match_trace.md'

    maps_path.write_text(
        render_maps_py(ticker, row_maps, reported), encoding='utf-8',
    )
    print(f"[stage1b_vm] Wrote {maps_path}")

    trace_path.write_text(
        render_trace_md(ticker, reported, row_maps, matches, args.epsilon, last_reported),
        encoding='utf-8',
    )
    print(f"[stage1b_vm] Wrote {trace_path}")

    # M1 — reported_structure.json verification artifact
    structure_path = out_dir / f'{ticker}_reported_structure.json'
    structure_doc = render_reported_structure_json(
        ticker, reported, row_maps, matches, last_reported,
    )
    structure_path.write_text(
        json.dumps(structure_doc, indent=2, default=str), encoding='utf-8',
    )
    s = structure_doc['summary']
    print(f"[stage1b_vm] Wrote {structure_path}")
    print(f"[stage1b_vm]   {s['mapped_value_match']} value-match + {s['mapped_bundle']} bundle / "
          f"{s['unmapped_no_value_match']} no-value-match / {s['unmapped_no_slot']} no-slot / "
          f"{s['slot_conflicts']} conflict; {s['divergence_flagged']} divergence-flagged")

    # C.5.2 M4a — Stage 1b inline check gate
    check_doc = compute_stage1b_check(
        ticker, reported, row_maps, matches, structure_doc, args.epsilon, last_reported,
    )
    check_path = out_dir / f'{ticker}_stage1b_check.json'
    check_path.write_text(
        json.dumps(check_doc, indent=2, default=str), encoding='utf-8',
    )
    print(f"[stage1b_vm] Wrote {check_path}")
    banner = '[stage1b_check] ' + check_doc['pass_status']
    if check_doc['any_warn']:
        banner += ' (with WARN — see check artifact)'
    print(f"\n{banner}")
    for c in check_doc['checks']:
        flag = 'PASS' if c['pass'] else 'FAIL'
        warn = ' (warn)' if c.get('warn', False) else ''
        # Summary line per check
        if c['name'] == 'value_match_within_epsilon':
            print(f"  {flag}{warn} {c['name']}: {c['n_off']} off of {c['n_checked']} checked (eps=${c['epsilon']}M)")
        elif c['name'] in ('IS_recall_above_floor', 'BS_recall_above_floor'):
            print(f"  {flag}{warn} {c['name']}: {c['recall']:.0%} ({c['mapped']}/{c['total_reported']}) "
                  f"warn<{c['warn_below']:.0%} hard<{c['hard_floor']:.0%}")
        elif c['name'] == 'divergence_count_under_floor':
            print(f"  {flag}{warn} {c['name']}: {c['n_divergences']} divergences "
                  f"(warn>={c['warn_at']} hard>={c['hard_at']})")

    print(f"\n[stage1b_vm] Stage 1b done. Analyst CP1 next — review trace + paste maps "
          f"into draft_config.py. Fall back to keyword-library `stage1b_canalyst_maps.py` for "
          f"unmatched slots. {check_doc['guidance']}")

    if check_doc['pass_status'] != 'PASS':
        sys.exit(1)


if __name__ == '__main__':
    main()
