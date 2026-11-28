"""Stage 1b — Canalyst Row Maps tracer for the 3-statement Orchestrator Agent.

Per Alt-Data/skills/3statement_orchestrator_agent.md §Stage 1b, this script walks
the Canalyst Model tab and proposes a `CanalystRowMaps` mapping from FIRM-TEMPLATE
slots (r232-r336) to Canalyst's company-specific row numbers, by matching Canalyst
row labels against a keyword library.

What this script does:
  1. Find IS Check / CF Check / BS Check rows (anchors for section bounds)
  2. Identify QUARTERLY CF section (vs YTD cumulative — different row ranges)
  3. Scan each section, keyword-match labels to firm template slots
  4. Emit a proposed CanalystRowMaps draft + tracing report markdown

What it does NOT do (deferred):
  - WebFetch press release for IS/BS/CF line items (analyst-LLM step)
  - Verify subtotal ties (Σ mapped rows = Total Assets etc.) — Stage 2 audit
  - Resolve multi-row bundles (e.g. r283 = ROU LT + DefRev LT + Other LT liab) —
    surfaces all candidate rows; analyst decides bundle composition

CLI:
    python stage1b_canalyst_maps.py <TICKER> [--canalyst-path <override>]
"""
from __future__ import annotations
import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import openpyxl


# ---------------------------------------------------------------------------
# Keyword library — maps firm-template slot to Canalyst row label patterns.
#
# Each entry: { slot_row: (slot_label, [keyword1, keyword2, ...], section_hint) }
# - slot_row is the firm-template Model tab row (r232..r336)
# - section_hint is 'IS' / 'BS' / 'CF_QTR' — used to pick the right row when
#   the same keyword matches in multiple sections (esp. CF YTD vs CF quarterly)
# - Keywords are case-insensitive substrings; longer/more-specific keywords first
# ---------------------------------------------------------------------------

IS_SLOTS = {
    # NOTE: GAAP-prefixed keywords appear FIRST in each list — earlier keywords get
    # higher specificity scores. Combined with the +20 GAAP-label boost in _label_matches,
    # this disambiguates GAAP vs Non-GAAP row variants in SaaS Canalyst layouts.
    # COMPACT format ("GAAP X, mm") is common in pre-NMV/IS Segment Summary blocks — MNDY,
    # KTB, WWW. Keywords now include both compact and long variants.
    232: ('Total revenue', ['Total revenue, mm', 'Net Revenue', 'Net revenue', 'Total revenue', 'Total net sales', 'Revenue, mm']),
    233: ('Cost of revenue (COGS)', ['GAAP Cost of revenue, mm', 'GAAP COGS', 'GAAP Cost of revenue', 'Cost of revenue', 'Cost of goods sold', 'Cost of sales', 'COGS']),
    235: ('Sales & Marketing', ['GAAP S&M, mm', 'GAAP S&M expense', 'GAAP Sales and marketing', 'Sales and marketing expense', 'S&M expense', 'Selling and marketing', 'Sales and marketing']),
    236: ('Marketing (separate)', ['Marketing expense', 'Advertising', 'Promotion expense']),
    237: ('R&D', ['GAAP R&D, mm', 'GAAP R&D expense', 'GAAP Research and development', 'Research and development expense', 'R&D expense', 'Product development', 'Engineering expense', 'Research and development']),
    238: ('G&A', ['GAAP G&A, mm', 'GAAP G&A expense', 'GAAP SG&A', 'GAAP General and administrative', 'General and administrative expense', 'G&A expense', 'Selling, general and administrative', 'Selling, general', 'SG&A', 'Administrative expense', 'General and administrative']),
    239: ('Restructuring', ['GAAP Restructuring, mm', 'GAAP Restructuring', 'Restructuring expense', 'Restructuring charges', 'Restructuring', 'Severance', 'Reorganization charges']),
    240: ('Other opex', ['GAAP other operating items', 'Other operating items', 'Goodwill impairment', 'Asset impairment charges', 'Asset impairment', 'Impairment', 'Loss on disposal']),
    243: ('Interest expense', ['Interest expense, net', 'Interest expense and amortization', 'Interest expense']),
    244: ('Other income / Interest income', ['Interest and other income', 'Financial income (expense), net', 'Financial income', 'Interest income', 'Other (expense) income', 'Other items', 'Other income', 'Net financial income']),
    245: ('FX / Derivatives', ['Foreign exchange gain', 'Foreign exchange loss', 'Foreign exchange', 'FX gain', 'FX loss', 'Foreign currency translation', 'Derivative gain', 'Derivative loss']),
    247: ('Tax', ['GAAP Provision for Taxes', 'GAAP Provision for taxes', 'Provision for income taxes', 'Income tax expense', 'Current tax', 'Provision for taxes', 'Tax provision']),
    252: ('Shares - Basic (WAB)', ['Shares Outstanding - WAB', 'Basic weighted average shares', 'Basic shares outstanding']),
    # r253: keep "Shares Outstanding - WAD" PRIMARY (preferred GT pick); 'Adjusted'
    # variant SECOND — fixes MNDY/ETSY/WWW picking the wrong WAD row.
    253: ('Shares - Diluted (WAD)', ['Shares Outstanding - WAD', 'Diluted weighted average shares', 'Adjusted Shares Outstanding - WAD', 'Adjusted Shares Outstanding']),
    254: ('Post-tax adjustments', ['Net Income to NCI', 'Net loss from discontinued operations', 'Net income from discontinued', 'Discontinued operations', 'Non-controlling interests', 'Equity method', 'NCI']),
}

# Validation rows (sit on validation_rows dict, not is_rows). Covers IS / BS / CF
# subtotal anchors used by Step 6d statement-tie audits.
IS_VALIDATION_SLOTS = {
    'gaap_op_income': ('GAAP Op Income', ['GAAP EBIT', 'GAAP Operating income', 'Operating profit', 'GAAP Op Income']),
    'gaap_ebt':       ('GAAP EBT',      ['EBT', 'Pre-tax income', 'Earnings before tax', 'Income before income tax']),
    'gaap_ni':        ('GAAP NI',       ['GAAP Net Income', 'GAAP Net loss', 'Net income (GAAP)']),
    'gaap_gp':        ('GAAP Gross Profit', ['Total GAAP Gross Profit', 'GAAP Gross Profit', 'Gross profit, mm']),
    'total_sbc':      ('Total SBC',     ['Total stock-based compensation', 'Total SBC']),
    'total_da':       ('Total D&A',     ['Total D&A', 'Total depreciation and amortization']),
    'canalyst_is_check': ('IS Check', ['IS Check']),
    'canalyst_cf_check': ('CF Check', ['CF Check']),
    'canalyst_bs_check': ('BS Check', ['BS Check']),
    'total_liab_equity': ('Total Liabilities + SE', ['Total Liabilities & SE', 'Total liabilities and stockholders equity', 'Total equity and liabilities']),
    'total_liab':        ('Total Liabilities', ['Total Liabilities']),
    'cfo':               ('CFO', ['Net cash from operating activities', 'Cash flows from operating activities', 'Net CFO', 'Total CFO']),
    'cfi':               ('CFI', ['Net cash used in investing', 'Cash flows from investing activities', 'Net CFI', 'Total CFI']),
    'cff':               ('CFF', ['Net cash from financing', 'Net cash used in financing', 'Cash flows from financing activities', 'Net CFF', 'Total CFF']),
    'net_cash_change':   ('Net change in cash', ['Net Change in Cash Balance', 'Net increase (decrease) in cash', 'Net change in cash']),
    'end_cash':          ('Ending cash', ['Ending Cash Balance', 'Cash at end of period']),
}

BS_SLOTS = {
    # IFRS variants live alongside US-GAAP keywords. Examples:
    #   Trade receivables / Trade and other receivables  → r262 AR
    #   Trade payables / Trade and other payables        → r275 AP
    #   Share capital                                     → r286 Common stock
    #   Capital reserves / Share premium                  → r287 APIC
    #   Other reserves                                    → r290 AOCI
    #   Treasury shares / Cost of shares in treasury     → r289 Treasury
    #   Other comprehensive income (no 'Accumulated')    → r290 AOCI
    #   Revolving credit facility / Current maturities of long-term debt → r278 ST debt
    259: ('Cash and equivalents', ['Cash and cash equivalents']),
    260: ('Restricted cash', ['Restricted cash']),
    261: ('Short-term investments', ['Short-term investments', 'Short term investments', 'Marketable securities, current', 'Marketable securities', 'Current financial assets']),
    262: ('Accounts receivable', ['Accounts receivable', 'Trade and other receivables', 'Trade receivables']),
    263: ('Inventory', ['Inventories, net', 'Funds receivable and seller accounts', 'Inventory', 'Inventories']),
    264: ('Prepaid + Deferred commissions (current)', ['Prepaid expenses and other current assets', 'Prepaid and other current assets', 'Prepaid expenses', 'Deferred commission expense', 'Deferred commissions, current']),
    265: ('Other current assets', ['Other current assets', 'Other current operating assets', 'Other current financial assets', 'Current assets of discontinued operations']),
    267: ('PP&E + Capitalized software', ['Property, plant and equipment', 'Property plant and equipment', 'Property and equipment', 'PP&E', 'Capitalized software']),
    268: ('Right-of-use assets', ['Right-of-use assets', 'Operating lease right-of-use']),
    269: ('Goodwill', ['Goodwill']),
    270: ('Intangible assets', ['Intangible assets, net', 'Intangible assets', 'Other intangibles']),
    271: ('Long-term investments', ['Long-term investments', 'Marketable securities, non-current', 'Non-current financial assets', 'Deferred income taxes']),
    272: ('Deferred commissions LT + Other assets', ['Deferred commissions expense, net of current', 'Deferred tax assets', 'Net deferred tax assets', 'Other non-current assets', 'Other long-term assets', 'Other assets']),
    275: ('Accounts payable', ['Accounts payable', 'Funds payable and amounts due to sellers', 'Trade and other payables', 'Trade payables']),
    276: ('Accrued expenses', ['Accrued compensation', 'Accrued commissions', 'Accrued salaries and wages', 'Accrued expenses', 'Other accrued', 'Accrued liabilities']),
    277: ('Short-term debt', ['Short-term debt, net', 'Short-term debt', 'Current portion of long-term debt', 'Current maturities of long-term debt', 'Current bank overdrafts', 'Borrowings under revolving credit agreement', 'Revolving credit facility', 'Current debt', 'ST debt']),
    278: ('Convertible notes (current)', ['Convertible senior notes, current', 'Convertible notes, current']),
    279: ('Deferred revenue (current)', ['Contract liabilities, current', 'Deferred revenue']),
    280: ('Convertible notes / Long-term debt', ['Long-term debt, less current maturities', 'Convertible senior notes', 'Long-term debt', 'LT debt', 'Notes payable']),
    281: ('Other LT debt', ['Long-term debt, net of current', 'Accrued pension liabilities', 'Term loan']),
    282: ('Operating lease liabilities (current)', ['Current lease liabilities', 'Operating lease liabilities, current', 'Lease liabilities, noncurrent', 'Lease liabilities', 'Lease liability']),
    283: ('Other LT liabilities + DefRev LT', ['Non-current lease liabilities', 'Lease liabilities, net of current portion', 'Deferred revenue, net of current portion', 'Other long-term liabilities', 'Other non-current liabilities', 'Other current liabilities', 'Current liabilities of discontinued operations', 'Employee benefit obligations', 'Net deferred tax liabilities', 'Deferred tax liabilities']),
    286: ('Common stock', ['Common stock', 'Share capital']),
    287: ('Additional paid-in capital (APIC)', ['Additional paid-in capital', 'Capital reserves', 'Share premium', 'APIC']),
    288: ('Accumulated deficit / Retained earnings', ['Accumulated deficit', 'Retained earnings']),
    289: ('Treasury stock', ['Cost of shares in treasury', 'Treasury stock', 'Treasury shares']),
    290: ('AOCI', ['Accumulated other comprehensive', 'Other comprehensive income', 'Other reserves', 'AOCI']),
    292: ('Non-controlling interest (equity)', ['NCI', 'Non-controlling interest', 'Minority interest']),
}

# CF rows — must come from the QUARTERLY section (typically r1070+), NOT YTD cumulative.
# Keywords cover US-GAAP and IFRS variants. IFRS reporters (BIRK/PUIG/ONON/SPOT) use:
#   "Trade and other receivables" instead of "Accounts receivable"
#   "Trade and other payables" instead of "Accounts payable"
#   "Contract liabilities" instead of "Deferred revenue" (ASC 606 / IFRS 15)
#   "Share based compensation" (no hyphen) instead of "Stock-based compensation"
#   "Purchases of intangible assets" instead of "Acquisition of intangible assets"
#   "Business combination" (singular) instead of "Business combinations"
#   "Proceeds from loans and borrowings" instead of "Proceeds from issuance of debt"
#   "Distributions to shareholders" instead of "Dividends paid"
CF_SLOTS = {
    297: ('Net income (CF)', ['Net (loss) income', 'Net earnings', 'Net loss', 'Net income']),
    298: ('D&A (CF)', ['Depreciation and amortization']),
    299: ('Other non-cash (single)', ['Bad debt expense', 'Other non-cash']),
    300: ('SBC (CF)', ['Stock-based compensation', 'Share based compensation', 'Share-based compensation']),
    301: ('Discontinued ops (CF)', ['Net loss from discontinued operations', 'Loss from discontinued operations']),
    302: ('Deferred taxes (CF)', ['Deferred income taxes', 'Deferred taxes', 'Deferred tax']),
    303: ('Other non-cash CF adjustments', ['Restructuring charges', 'Income tax expense', 'Income tax paid', 'Amortization of debt discount', 'Amortization of', 'Loss on extinguishment', 'Noncash rent', 'Non-cash operating items', 'Lease termination', 'Asset impairment', 'Impairment of intangible', 'Bond discount', 'Investment gain', 'Investment loss', 'Finance cost', 'Net exchange differences', 'Loss on disposal of property', 'Other non-cash losses', 'Change in expected credit loss', 'Gain from bargain purchase']),
    305: ('AR change', ['Accounts receivable', 'Trade and other receivables', 'Trade receivables']),
    306: ('Prepaid / Inventory / DefComm / DefRent change', ['Prepaid expenses and other current assets', 'Prepaid expenses and other assets', 'Inventories', 'Deferred commissions', 'Deferred rent', 'Right-of-use assets', 'Right to return assets', 'Prepayments']),
    307: ('AP change', ['Accounts payable', 'Trade and other payables', 'Trade payables']),
    308: ('Accrued + Lease liabilities change', ['Accrued expenses', 'Accrued liabilities', 'Income taxes payable', 'Other operating liabilities', 'Lease liabilities', 'Other liabilities', 'Other current financial liabilities', 'Other current provision']),
    309: ('Deferred revenue change', ['Contract liabilities', 'Deferred revenue']),
    311: ('Capex PPE', ['Additions to property, plant and equipment', 'Purchases of property and equipment', 'Purchases of property, plant and equipment', 'Capital expenditures']),
    312: ('Acquisition of business', ['Acquisition of a business', 'Business combination, net of cash acquired', 'Business combinations', 'Business combination', 'Acquisitions, net', 'Acquisitions', 'Cash paid for asset acquisition']),
    313: ('Investment purchases / maturities', ['Purchase of marketable securities', 'Purchases of marketable securities', 'Sales of marketable securities', 'Maturities of marketable securities', 'Purchases of investments', 'Maturities of investments', 'Sales of investments', 'Investments in equity', 'Issuance of loan to related party', 'Proceeds from repayment of loan']),
    314: ('Capitalization of software', ['Capitalization of software development', 'Capitalized internal-use software', 'Development of internal-use software']),
    315: ('Acquisition of intangibles', ['Acquisition of intangible assets', 'Purchases of intangible assets', 'Purchases of intangibles']),
    317: ('Other CFI', ['Restricted cash transfers', 'Investment in NWC', 'Divestiture', 'Purchase of other assets', 'Initial direct costs of right-of-use', 'Receipt of asset-related government grant']),
    319: ('Proceeds from debt', ['Proceeds from issuance of debt', 'Proceeds from long-term debt', 'Proceeds from loans and borrowings', 'Borrowings under revolving credit']),
    320: ('Revolving credit drawdowns / repayments (net)', ['Receipt of revolving credit facility, net', 'Net change in revolving credit']),
    321: ('Repayment of debt', ['Repayment of debt', 'Repayment of loans and borrowings', 'Principal payments on long-term debt']),
    325: ('Proceeds from SBC (option exercises)', ['Proceeds from exercise of stock options', 'Proceeds from issuance of common stock', 'Proceeds from stock option', 'Employee stock purchase', 'Net share issuance']),
    327: ('Taxes paid related to SBC', ['Taxes paid related to', 'Taxes paid for net share settlement']),
    329: ('Share repurchases', ['Repurchase of common stock', 'Repurchase of common shares', 'Share repurchases', 'Treasury stock acquired']),
    330: ('Dividends', ['Dividends paid', 'Dividend distributions', 'Distributions to shareholders']),
    331: ('Other CFF', ['Convertible note', 'Debt issuance costs', 'Premium on convertible', 'Capped call', 'Payment of transaction costs related to refinancing', 'Payment of tax receivable agreement', 'Payments of lease liabilities', 'Repayment of lease liabilities', 'Interest portion of lease liabilities']),
    333: ('FX effect on cash', ['Effect of exchange rate', 'FX effect', 'Effect of foreign exchange', '^FX$']),
    335: ('Beginning cash', ['Beginning Cash Balance', 'Cash at beginning']),
    336: ('Ending cash', ['Ending Cash Balance', 'Cash at end']),
}


# ---------------------------------------------------------------------------
# Section boundary detection — finds row ranges for IS / BS / CF (qtr) sections
# ---------------------------------------------------------------------------

def load_col_a_labels(canalyst_path: Path) -> list[Optional[str]]:
    """Load col A labels of Model tab as a flat list indexed by row-1.

    Uses openpyxl's iter_rows API (fast in read_only mode) and dereferences
    `=A###` formula label-pointers (used in Canalyst's quarterly CF section
    to mirror YTD labels). data_only=True resolves cached formula values.

    Returns: list[Optional[str]] of length = max_row; out[i] is the label at row i+1.
    """
    wb = openpyxl.load_workbook(str(canalyst_path), data_only=True, read_only=True)
    ws = wb['Model']
    labels: list[Optional[str]] = []
    for row_tup in ws.iter_rows(min_col=1, max_col=1, values_only=True):
        v = row_tup[0]
        labels.append(v if isinstance(v, str) else None)
    wb.close()
    return labels


def find_check_rows(labels: list[Optional[str]]) -> dict[str, int]:
    """Find IS Check / CF Check / BS Check anchor rows by exact-match label."""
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


def detect_cf_quarterly_section(labels: list[Optional[str]], cf_check_row: int) -> tuple[int, int]:
    """Find the QUARTERLY CF section bounds.

    Canalyst typically has TWO CF sections:
      1. YTD cumulative (~r987-r1063 for HUBS) — DO NOT USE
      2. Quarterly (~r1069-r1146 for HUBS) — USE THIS

    Detection: 'Ending Cash Balance' appears at the END of each CF section.
    The FIRST occurrence (lower row #) ends the YTD section; the SECOND ends the
    quarterly section. The quarterly section starts immediately AFTER the YTD ends.

    Returns (start_row, end_row).
    """
    ec_rows = [i + 1 for i, v in enumerate(labels)
                if isinstance(v, str) and 'Ending Cash Balance' in v and (i + 1) < cf_check_row]
    if len(ec_rows) >= 2:
        # YTD ends at ec_rows[0]; quarterly starts after that
        return (ec_rows[0] + 1, cf_check_row)
    if len(ec_rows) == 1:
        # No YTD section — only quarterly. Scan from row 1.
        return (1, cf_check_row)
    # No Ending Cash Balance found — fall back to last 100 rows before CF Check
    return (max(1, cf_check_row - 100), cf_check_row)


# ---------------------------------------------------------------------------
# Keyword matching
# ---------------------------------------------------------------------------

RATIO_SUFFIX_PATTERNS = [
    '% of ltm sales', '% of revenue', '% of sales', 'growth, %', 'growth y/y',
    'growth q/q', 'days', ', %', 'per share', 'margin, %', 'mix, %', ', mm/share'
]
"""Substrings that mark a row as a RATIO/DERIVED, not the primary dollar amount.
Strong penalty when matching slots that need primary $ values."""


def _label_is_ratio(label: str) -> bool:
    """True if the label looks like a ratio/percentage/derived row, not the primary $.
    Examples that should return True:
      'Accounts receivable, % of LTM Sales'
      'Inventory days'
      'Revenue growth, %'
    Examples that should return False:
      'Accounts receivable'
      'Total revenue, mm'
      'GAAP Operating margin, %'  → True (ends in ', %')
    """
    label_l = label.lower()
    return any(p in label_l for p in RATIO_SUFFIX_PATTERNS)


def _label_matches(label: str, keywords: list[str]) -> tuple[bool, str, int]:
    """Returns (match?, matched_keyword, specificity_score).

    Scoring:
      - Base: length of matched keyword
      - +20 bonus if label contains 'GAAP' (strong preference over Non-GAAP variants
        — fixes HUBS picking 'Sales and marketing, mm' over 'GAAP S&M expense, mm')
      - -100 penalty if label is a RATIO/PCT (% of LTM Sales, days, growth %)
        — effectively disqualifies ratio rows
      - +30 exact-match bonus (when keyword == full label modulo ', mm' suffix)
    """
    if not isinstance(label, str):
        return (False, '', 0)
    label_l = label.lower().strip()
    # Strip ", mm" suffix for clean equality checks
    label_clean = label_l.removesuffix(', mm').strip()
    is_ratio = _label_is_ratio(label)
    has_gaap = 'gaap' in label_l and 'non-gaap' not in label_l
    best_score = 0
    best_kw = ''
    for i, kw in enumerate(keywords):
        kw_l = kw.lower().strip()
        if kw_l.startswith('^') and kw_l.endswith('$'):
            inner = kw_l[1:-1]
            if label_l == inner:
                score = len(inner) * 2 + 30
                if has_gaap: score += 20
                if is_ratio: score -= 100
                if score > best_score:
                    best_score = score
                    best_kw = kw
        elif kw_l in label_l:
            score = len(kw_l) - i
            if label_clean == kw_l:
                score += 30   # exact match (ignoring ', mm' suffix)
            if has_gaap: score += 20
            if is_ratio: score -= 100
            if score > best_score:
                best_score = score
                best_kw = kw
    return (best_score > 0, best_kw, best_score)


def scan_section_for_slots(labels: list[Optional[str]], slot_dict: dict, row_range: tuple[int, int],
                             also_collect_all: bool = False
                             ) -> tuple[dict, list[dict]]:
    """Scan a row range; for each row, find which slot (if any) it best matches."""
    start, end = row_range
    slot_to_rows: dict[int, list] = {sr: [] for sr in slot_dict}
    all_rows: list[dict] = []
    for r in range(start, end + 1):
        label = labels[r - 1] if r - 1 < len(labels) else None
        if not isinstance(label, str) or not label.strip():
            continue
        best_slot = None
        best_score = 0
        best_kw = ''
        for slot_row, (slot_label, keywords) in slot_dict.items():
            match, kw, score = _label_matches(label, keywords)
            if match and score > best_score:
                best_score = score
                best_slot = slot_row
                best_kw = kw
        if best_slot is not None:
            slot_to_rows[best_slot].append({
                'canalyst_row': r,
                'label': label.strip(),
                'matched_keyword': best_kw,
                'score': best_score,
            })
            if also_collect_all:
                all_rows.append({
                    'canalyst_row': r,
                    'label': label.strip(),
                    'best_slot': best_slot,
                    'matched_keyword': best_kw,
                    'score': best_score,
                })
    return slot_to_rows, all_rows


def scan_section_for_validation(labels: list[Optional[str]], val_slot_dict: dict,
                                  row_range: tuple[int, int]) -> tuple[dict, dict]:
    """Scan for IS validation rows (gaap_op_income / gaap_ebt / etc.).

    Returns (dict[validation_key, canalyst_row], dict[validation_key, meta]).
    """
    start, end = row_range
    out: dict[str, int] = {}
    out_meta: dict[str, dict] = {}
    for r in range(start, end + 1):
        label = labels[r - 1] if r - 1 < len(labels) else None
        if not isinstance(label, str) or not label.strip():
            continue
        for key, (label_desc, keywords) in val_slot_dict.items():
            match, kw, score = _label_matches(label, keywords)
            if match:
                prev_score = out_meta.get(key, {}).get('score', -1)
                if score > prev_score:
                    out[key] = r
                    out_meta[key] = {'label': label.strip(), 'keyword': kw, 'score': score}
    return out, out_meta


# ---------------------------------------------------------------------------
# Per-section convenience helpers
# ---------------------------------------------------------------------------

def _find_is_section_start(labels: list[Optional[str]]) -> int:
    """The IS data block starts AFTER the Consolidated Summary KPI block (r1-r50ish).
    HUBS layout: r6 'Consolidated Summary' header, then KPI rows (customers, ARR),
    then r111 'Segment Summary' header at which point revenue line items begin.

    The Segment Summary block contains the canonical 'Total revenue, mm' line used
    by firm-template r232 (e.g. HUBS r114). The Operating Expense Summary block
    further down contains COGS/S&M/R&D/G&A lines (HUBS r144+). Both belong to IS.

    Start the scan at row 50 to skip the very top KPI rows. Don't anchor to header
    rows — they fall BETWEEN the relevant data blocks.
    """
    return 50


def trace_is_section(labels: list[Optional[str]], check_rows: dict) -> tuple[dict, dict, dict]:
    """Returns (is_slot_candidates, validation_rows, validation_meta).

    IS slots: scan (50 .. CF_Check) — skips top KPI block, includes IS data.
    Validation rows: split by category — IS validation in IS range, CF validation
    in QUARTERLY CF range (avoid the YTD section's CFO/CFI/CFF/end_cash duplicates),
    BS validation in BS range.
    """
    is_start = _find_is_section_start(labels)
    is_end = check_rows.get('cf', 1200) - 1
    slot_to_rows, _ = scan_section_for_slots(labels, IS_SLOTS, (is_start, is_end))

    # Partition validation slots by section
    CF_VAL_KEYS = {'cfo', 'cfi', 'cff', 'net_cash_change', 'end_cash'}
    BS_VAL_KEYS = {'total_liab', 'total_liab_equity', 'canalyst_bs_check'}
    IS_VAL_KEYS = set(IS_VALIDATION_SLOTS) - CF_VAL_KEYS - BS_VAL_KEYS

    is_val_dict   = {k: IS_VALIDATION_SLOTS[k] for k in IS_VAL_KEYS if k in IS_VALIDATION_SLOTS}
    cf_val_dict   = {k: IS_VALIDATION_SLOTS[k] for k in CF_VAL_KEYS if k in IS_VALIDATION_SLOTS}
    bs_val_dict   = {k: IS_VALIDATION_SLOTS[k] for k in BS_VAL_KEYS if k in IS_VALIDATION_SLOTS}

    val_rows: dict = {}
    val_meta: dict = {}

    # IS validation: full IS range
    r1, m1 = scan_section_for_validation(labels, is_val_dict, (is_start, is_end))
    val_rows.update(r1); val_meta.update(m1)

    # CF validation: QUARTERLY CF section only (skip YTD cumulative)
    cf_check = check_rows.get('cf')
    if cf_check:
        cf_start, cf_end = detect_cf_quarterly_section(labels, cf_check)
        r2, m2 = scan_section_for_validation(labels, cf_val_dict, (cf_start, cf_end))
        val_rows.update(r2); val_meta.update(m2)

    # BS validation: BS range
    bs_check = check_rows.get('bs', len(labels))
    bs_start = check_rows.get('cf', 1) + 1
    r3, m3 = scan_section_for_validation(labels, bs_val_dict, (bs_start, bs_check))
    val_rows.update(r3); val_meta.update(m3)

    return slot_to_rows, val_rows, val_meta


def trace_cf_section(labels: list[Optional[str]], check_rows: dict) -> dict:
    """CF QUARTERLY section only (r1070+ for HUBS). Skips YTD cumulative."""
    cf_check = check_rows.get('cf')
    if not cf_check:
        return {}
    start, end = detect_cf_quarterly_section(labels, cf_check)
    slot_to_rows, _ = scan_section_for_slots(labels, CF_SLOTS, (start, end))
    return slot_to_rows


def trace_bs_section(labels: list[Optional[str]], check_rows: dict) -> dict:
    """BS section sits between CF Check and BS Check (or similar tail of sheet)."""
    cf_check = check_rows.get('cf', 1150)
    bs_check = check_rows.get('bs', 1300)
    start = cf_check + 1
    end = bs_check
    slot_to_rows, _ = scan_section_for_slots(labels, BS_SLOTS, (start, end))
    return slot_to_rows


# ---------------------------------------------------------------------------
# Resolve multi-row → single best pick per slot
# ---------------------------------------------------------------------------

def pick_best_per_slot(slot_to_rows: dict) -> dict[int, dict]:
    """For each slot with ≥1 candidate, pick the highest-scoring candidate row.
    Returns dict[slot_row, {canalyst_row, label, ...}]. Ties broken by row order
    (lower row wins — typically the primary 'GAAP' or non-adjusted version)."""
    out = {}
    for slot, candidates in slot_to_rows.items():
        if not candidates:
            continue
        # Sort by score desc, then row asc
        candidates.sort(key=lambda c: (-c['score'], c['canalyst_row']))
        out[slot] = candidates[0]
    return out


# ---------------------------------------------------------------------------
# Render: trace report markdown + draft CanalystRowMaps Python
# ---------------------------------------------------------------------------

def render_trace_report(ticker: str, canalyst_path: Path, check_rows: dict,
                         is_candidates: dict, is_best: dict, val_rows: dict, val_meta: dict,
                         bs_candidates: dict, bs_best: dict,
                         cf_candidates: dict, cf_best: dict) -> str:
    """Render the per-section trace report as analyst-facing markdown."""
    today = datetime.now().strftime('%Y-%m-%d')
    out = []
    out.append(f"# Stage 1b CanalystRowMaps Trace — {ticker}\n")
    out.append(f"**Generated**: {today}  (`stage1b_canalyst_maps.py`)\n")
    out.append(f"**Canalyst file**: `{canalyst_path.name}`\n")
    out.append("\n---\n\n")

    out.append("## Check anchors detected\n\n")
    out.append("| Check | Canalyst row |\n|---|---|\n")
    out.append(f"| IS Check | r{check_rows.get('is', 'NOT FOUND')} |\n")
    out.append(f"| CF Check | r{check_rows.get('cf', 'NOT FOUND')} |\n")
    out.append(f"| BS Check | r{check_rows.get('bs', 'NOT FOUND')} |\n\n")

    def _render_slot_table(slot_dict: dict, candidates: dict, best: dict, section_name: str):
        out.append(f"## {section_name} — proposed slot mapping\n\n")
        out.append(f"| Template slot | Canalyst row | Label | Match keyword | Score | Alternates |\n")
        out.append(f"|---|---|---|---|---|---|\n")
        for slot, (slot_label, keywords) in slot_dict.items():
            cands = candidates.get(slot, [])
            if not cands:
                out.append(f"| r{slot} {slot_label} | _no match_ | — | — | — | — |\n")
                continue
            picked = best.get(slot)
            alt_text = ''
            if len(cands) > 1:
                others = [c for c in cands if c['canalyst_row'] != picked['canalyst_row']]
                alt_text = ', '.join(f"r{c['canalyst_row']} (`{c['label'][:40]}`, score {c['score']})" for c in others[:3])
            out.append(f"| r{slot} {slot_label} | **r{picked['canalyst_row']}** | `{picked['label']}` | `{picked['matched_keyword']}` | {picked['score']} | {alt_text or '_none_'} |\n")
        out.append("\n")

    _render_slot_table(IS_SLOTS, is_candidates, is_best, 'Income Statement (IS)')

    out.append("## IS validation rows (config.canalyst_row_maps.validation_rows)\n\n")
    out.append(f"| Validation key | Canalyst row | Label | Keyword | Score |\n|---|---|---|---|---|\n")
    for key, (label_desc, _) in IS_VALIDATION_SLOTS.items():
        if key in val_rows:
            meta = val_meta[key]
            out.append(f"| `{key}` ({label_desc}) | **r{val_rows[key]}** | `{meta['label']}` | `{meta['keyword']}` | {meta['score']} |\n")
        else:
            out.append(f"| `{key}` ({label_desc}) | _no match_ | — | — | — |\n")
    out.append("\n")

    _render_slot_table(BS_SLOTS, bs_candidates, bs_best, 'Balance Sheet (BS)')
    _render_slot_table(CF_SLOTS, cf_candidates, cf_best, 'Cash Flow Statement (CF QUARTERLY section)')

    out.append("---\n\n")
    out.append("## Next steps (analyst at CP1)\n\n")
    out.append("- [ ] Review every slot with **>1 alternate** — pick the right Canalyst row for multi-line tickers\n")
    out.append("- [ ] Review every slot marked `_no match_` — either the company doesn't disclose that line, "
                "or the keyword library missed it (extend `stage1b_canalyst_maps.py` library)\n")
    out.append("- [ ] For BS multi-line slots (r264 Prepaid+DefComm, r283 Other LT liab), verify whether "
                "Canalyst lists components separately — if so, change `is_rows[slot]` from `(row, sign)` to "
                "`[(row1, sign1), (row2, sign2), ...]` multi-row bundle\n")
    out.append("- [ ] Verify IFRS sign conventions for non-US tickers (PUIG / ONON CHF — COGS/opex/tax stored "
                "as NEGATIVE in Canalyst): flip the `sign_flip` bool to True\n")
    out.append("- [ ] Stage 1b output is a DRAFT — Stage 2 audit (Σ mapped rows vs Total Assets) verifies ties\n")
    return ''.join(out)


def render_draft_canalyst_maps_py(ticker: str, is_best: dict, val_rows: dict,
                                    bs_best: dict, cf_best: dict) -> str:
    """Render the CanalystRowMaps section as Python code — analyst pastes into the draft config."""
    out = []
    out.append(f'# =================================================================\n')
    out.append(f'# Canalyst row maps (Stage 1b — auto-generated draft; analyst confirms)\n')
    out.append(f'# =================================================================\n')
    out.append(f'{ticker}_ROW_MAPS = CanalystRowMaps(\n')

    out.append(f'    is_rows={{\n')
    for slot in sorted(is_best):
        c = is_best[slot]
        out.append(f"        {slot}: ({c['canalyst_row']}, False),    # {c['label']}\n")
    out.append(f'    }},\n')

    out.append(f'    bs_rows={{\n')
    for slot in sorted(bs_best):
        c = bs_best[slot]
        out.append(f"        {slot}: ({c['canalyst_row']}, False),    # {c['label']}\n")
    out.append(f'    }},\n')

    out.append(f'    cf_rows={{\n')
    for slot in sorted(cf_best):
        c = cf_best[slot]
        out.append(f"        {slot}: ({c['canalyst_row']}, False),    # {c['label']}\n")
    out.append(f'    }},\n')

    out.append(f'    validation_rows={{\n')
    for key, row in val_rows.items():
        out.append(f"        {key!r}: {row},\n")
    out.append(f'    }},\n')
    out.append(f')\n')
    return ''.join(out)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def find_canalyst_path(ticker: str, override: Optional[Path] = None) -> Path:
    """Same heuristic as stage1_research.find_canalyst_path. Duplicated here to keep
    the two stages independent."""
    if override:
        if not override.exists():
            raise FileNotFoundError(f"Canalyst override path does not exist: {override}")
        return override
    search_dirs = [
        Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models\Canalyst'),
        Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Canalyst'),
        Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models'),
    ]
    for d in search_dirs:
        if d.exists():
            xlsxs = list(d.glob('*.xlsx'))
            xlsxs = [f for f in xlsxs if not (
                f.name.startswith('~$')
                or f.name.startswith(f'{ticker}_Model')
                or f.name.startswith('Model_Template')
            )]
            if xlsxs:
                ticker_matches = [f for f in xlsxs if ticker.upper() in f.name.upper()]
                if ticker_matches:
                    ticker_matches.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                    return ticker_matches[0]
                xlsxs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                return xlsxs[0]
    raise FileNotFoundError(f"No Canalyst xlsx found for {ticker} in standard dirs.")


def main():
    ap = argparse.ArgumentParser(description='Stage 1b — Canalyst row maps tracer')
    ap.add_argument('ticker', help='Ticker symbol, e.g. HUBS')
    ap.add_argument('--canalyst-path', type=Path, default=None,
                    help='Override Canalyst xlsx path')
    ap.add_argument('--out-dir', type=Path, default=None,
                    help='Override output dir (default: Alt-Data/Finance/<TICKER>/Models)')
    args = ap.parse_args()

    ticker = args.ticker.upper()
    canalyst_path = find_canalyst_path(ticker, args.canalyst_path)
    print(f"[stage1b] Canalyst: {canalyst_path}")

    # Load col A labels (resolving =A### CF quarterly label-pointers via data_only)
    print(f"[stage1b] Loading col A labels...")
    labels = load_col_a_labels(canalyst_path)
    print(f"[stage1b]   loaded {len(labels)} rows")

    # Step 1: find Check anchors
    check_rows = find_check_rows(labels)
    print(f"[stage1b] Check anchors: IS=r{check_rows.get('is')}, CF=r{check_rows.get('cf')}, "
          f"BS=r{check_rows.get('bs')}")

    if 'cf' not in check_rows or 'bs' not in check_rows:
        print(f"[stage1b] WARNING: missing Check anchor(s) — section bounds may be wrong")

    # Step 2: trace each section
    print(f"[stage1b] Scanning IS section...")
    is_candidates, val_rows, val_meta = trace_is_section(labels, check_rows)
    is_best = pick_best_per_slot(is_candidates)
    is_hit = sum(1 for c in is_candidates.values() if c)
    print(f"[stage1b]   IS: {is_hit}/{len(IS_SLOTS)} slots matched; "
          f"{len(val_rows)}/{len(IS_VALIDATION_SLOTS)} validation rows found")

    print(f"[stage1b] Scanning BS section...")
    bs_candidates = trace_bs_section(labels, check_rows)
    bs_best = pick_best_per_slot(bs_candidates)
    bs_hit = sum(1 for c in bs_candidates.values() if c)
    print(f"[stage1b]   BS: {bs_hit}/{len(BS_SLOTS)} slots matched")

    print(f"[stage1b] Scanning CF section (quarterly)...")
    cf_candidates = trace_cf_section(labels, check_rows)
    cf_best = pick_best_per_slot(cf_candidates)
    cf_hit = sum(1 for c in cf_candidates.values() if c)
    print(f"[stage1b]   CF: {cf_hit}/{len(CF_SLOTS)} slots matched")

    # Step 3: write artefacts
    out_dir = args.out_dir or Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models')
    out_dir.mkdir(parents=True, exist_ok=True)

    trace_path = out_dir / f'{ticker}_stage1b_trace.md'
    maps_path  = out_dir / f'{ticker.lower()}_stage1b_canalyst_maps.py'

    trace_md = render_trace_report(ticker, canalyst_path, check_rows,
                                     is_candidates, is_best, val_rows, val_meta,
                                     bs_candidates, bs_best, cf_candidates, cf_best)
    trace_path.write_text(trace_md, encoding='utf-8')
    print(f"[stage1b] Wrote {trace_path}")

    maps_py = render_draft_canalyst_maps_py(ticker, is_best, val_rows, bs_best, cf_best)
    maps_path.write_text(maps_py, encoding='utf-8')
    print(f"[stage1b] Wrote {maps_path}")

    print(f"\n[stage1b] Stage 1b complete. Next: analyst reviews {trace_path.name}; "
          f"pastes confirmed maps into {ticker.lower()}_stage1_draft_config.py.")


if __name__ == '__main__':
    main()
