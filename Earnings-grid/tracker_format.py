"""
Single source of formatting + formula truth for ALL earnings-grid trackers.

Every ``build_tracker.py`` MUST import its number formats and its margin / diff
formula builders from here rather than re-deriving them inline. Per-tracker
copy-pasted format blocks are what let the MDB Q1 FY27 tracker silently regress
to the old, broken pattern:

  * op-margin stored as a x100 number (16.35) with a ``0.0"%"`` display hack
    instead of a FRACTION (0.1635) with ``0.0%``  -> "percentages as not %"
  * pp-diff computed as straight ``a-b`` instead of ``(a-b)*100``  -> wrong pp
  * TBD guide/actual cells written with NO number format, so analyst-typed
    values rendered as ``General`` (no ``$``, no alignment) while cons/actual
    kept ``$#,##0.00``  -> "EPS is $ but guide/cons don't match"
  * plain ``#,##0.0`` number format instead of true accounting format, applied
    inconsistently across bogey / guide / cons / actual columns

See ``Earnings-grid/earnings-grid-va-instructions.md`` (sections 1-3 and 6) for
the rules these helpers enforce, and ``tracker_check.check_format_consistency``
for the mechanical gate that fails a build if a tracker drifts from them.

Design decisions (locked 2026-05-28, Sid):
  * TRUE Excel Accounting number format (gutter-aligned, parens for negatives,
    "-" for zero) for all absolute-$ magnitude / per-share / count columns.
  * NO currency symbol on $M-magnitude columns (the Units column already says
    "$M"); the per-share ($) columns DO carry an aligned currency symbol.
  * Margins are stored as FRACTIONS and rendered ``0.0%`` (never x100 + hack).
  * ONE number format per metric row, applied uniformly to every value column
    (bogey, all guide L/M/H, consensus, actual, and every TBD placeholder).
"""
from __future__ import annotations

# --------------------------------------------------------------------------- #
# Canonical number formats — TRUE Excel Accounting, no $ on $M magnitude cols. #
# --------------------------------------------------------------------------- #
# 4-section format: positive ; negative ; zero ; text. The text section
# ``_(@_)`` aligns "n/a" / "TBD" strings in the same accounting gutter so a
# column reads cleanly whether a cell holds a number or a placeholder.

ACCT_NUM_FMT = '_(* #,##0.0_);_(* (#,##0.0);_(* "-"??_);_(@_)'   # $M and any $-magnitude
ACCT_CNT_FMT = '_(* #,##0_);_(* (#,##0);_(* "-"??_);_(@_)'       # counts (customers, units)
PCT_FMT      = '0.0%'                                            # margins: stored as FRACTIONS
PP_DIFF      = '+0.0" pp";-0.0" pp";0.0" pp"'                    # margin diff -> percentage POINTS
PCT_DIFF     = '+0.0%;-0.0%;0.0%'                                # $/per-share/count diff -> % change

# Units tokens that mean "per share" (EPS, DPS, FCF/share, ...).
PER_SHARE_UNITS = {"$", "$/sh", "$/share", "EPS", "ps"}
# Units tokens that mean "a count" (customers, stores, subscribers, units, ...).
COUNT_UNITS = {"#", "count", "ct", "units"}
# Units tokens that mean a percentage / margin.
PCT_UNITS = {"%", "pct", "margin"}


def acct_per_share_fmt(symbol: str = "$") -> str:
    """True-accounting per-share format. ``symbol`` is the aligned currency mark
    (``"$"`` for USD reporters; pass ``""`` for FX reporters such as ONON/CHF,
    where the currency is conveyed by the Units column instead)."""
    if symbol:
        return (f'_({symbol}* #,##0.00_);_({symbol}* (#,##0.00);'
                f'_({symbol}* "-"??_);_(@_)')
    return '_(* #,##0.00_);_(* (#,##0.00);_(* "-"??_);_(@_)'


def number_format_for(units: str, is_diff: bool = False, *,
                      per_share_symbol: str = "$") -> str:
    """Map a metric's Units token to its Excel number format.

    ``is_diff=False`` returns the VALUE format (for bogey / guide / cons /
    actual / TBD cells — they all share it). ``is_diff=True`` returns the DIFF
    format: percentage POINTS for margin rows, percent CHANGE for everything
    else.

    For FX reporters (per-share not in USD) pass ``per_share_symbol=""``.
    """
    u = (units or "").strip()
    if u in PCT_UNITS:
        return PP_DIFF if is_diff else PCT_FMT
    if u in PER_SHARE_UNITS:
        return PCT_DIFF if is_diff else acct_per_share_fmt(per_share_symbol)
    if u in COUNT_UNITS:
        return PCT_DIFF if is_diff else ACCT_CNT_FMT
    # default: $M / $B / CHF M / any absolute-$ magnitude -> symbol-less accounting
    return PCT_DIFF if is_diff else ACCT_NUM_FMT


# --------------------------------------------------------------------------- #
# Formula builders                                                            #
# --------------------------------------------------------------------------- #
def margin_formula(num_cell: str, den_cell: str) -> str:
    """Same-column margin = numerator / denominator, blank when an input is
    missing. The result is a FRACTION (pair with ``PCT_FMT`` / ``0.0%``).

    Example: ``margin_formula("G8", "G5")`` -> op-margin in column G as a
    formula, so it auto-updates if the op-income or revenue input changes and
    documents the metric definition inside the workbook.
    """
    return (f'=IF(AND(ISNUMBER({num_cell}),ISNUMBER({den_cell}),{den_cell}<>0),'
            f'{num_cell}/{den_cell},"")')


def margin_cell_content(value, col_letter: str,
                        num_row=None, den_row=None):
    """Resolve what a MARGIN cell should hold, VALUE-FIRST then formula-fallback.

    This is the flexibility that lets one tracker handle both shapes of margin
    guidance/reporting:

      * **Hardcoded** — the company guides (or VA/the company reports) the margin
        % DIRECTLY (e.g. SNOW NG op-margin guide 9.0%; ONON gross margin
        "at least 64.5%"). Pass the fraction as ``value`` and it is used as-is.
        Value-first means a directly-stated margin always wins over a derived one
        (rounding / non-GAAP-definition differences make the stated figure the
        truth).
      * **Derived** — the company guides/reports the $ numerator and denominator
        instead (e.g. MDB op income $ + revenue $). Pass ``value=None`` plus the
        numerator/denominator ROW numbers and you get a same-column
        ``=num/den`` formula.
      * **Neither** — no value and no $ component rows -> returns ``None`` (caller
        writes "n/a").

    Returns: a number (hardcoded fraction), a formula string (``=...``), or None.
    Callers format with PCT_FMT (0.0%) regardless.

    Margin-only guide rows (a $ income row that is n/a in guide while the margin
    row is hardcoded) fall out naturally: the margin cell takes ``value`` and
    ignores the absent $ rows.
    """
    if value is not None:
        return value                                   # hardcoded fraction wins
    if num_row is not None and den_row is not None:
        return margin_formula(f"{col_letter}{num_row}", f"{col_letter}{den_row}")
    return None                                        # -> caller writes n/a


def diff_formula(num_cell: str, den_cell: str, *, is_pp: bool) -> str:
    """Difference formula, blank until both inputs are numeric.

    ``is_pp=True``  (margin rows): ``(a-b)*100`` so a fraction delta renders as
                    percentage POINTS (pair with ``PP_DIFF``). The ``*100`` is
                    mandatory because margins are stored as fractions — omitting
                    it was the MDB pp-diff bug.
    ``is_pp=False`` ($/per-share/count rows): ``(a-b)/b`` percent CHANGE (pair
                    with ``PCT_DIFF``).
    """
    if is_pp:
        return (f'=IF(AND(ISNUMBER({num_cell}),ISNUMBER({den_cell})),'
                f'({num_cell}-{den_cell})*100,"")')
    return (f'=IF(AND(ISNUMBER({num_cell}),ISNUMBER({den_cell}),{den_cell}<>0),'
            f'({num_cell}-{den_cell})/{den_cell},"")')


# --------------------------------------------------------------------------- #
# Cell-preparation helper                                                     #
# --------------------------------------------------------------------------- #
def prep_input_cell(cell, value_nf: str) -> None:
    """Pre-format an analyst-input or TBD placeholder cell with the row's VALUE
    number format, so a number typed in later renders consistently with the
    consensus / actual cells (not as ``General``).

    Apply this to EVERY bogey cell AND every TBD guide / actual cell. Skipping
    it on the TBD cells is exactly what caused the MDB EPS guide columns to fall
    back to ``General`` / ``0.00`` once they were hand-filled.
    """
    cell.number_format = value_nf
