"""Shared share-count forecast helper used by all sector modules.

Wires Model r252 (basic shares) + r253 (diluted shares) forecast formulas:
  basic[t]   = basic[t-1] - buyback$ / share_price + SBC_dilution_shares
  diluted[t] = basic[t] + (last_hist_diluted - last_hist_basic)

The diluted-basic spread is captured from the last hist quarter and held
constant across the forecast — handles ticker-specific option overhang
(e.g., ETSY ~18M overhang) without per-ticker hardcoded spreads.

SBC dilution mode (2026-05-20 fix per Sid critique on ONON share count gap):
  Default mode is now FORMULA-BASED: dilution = (sbc_pct × revenue) / share_price,
  pulled from Build sbc_pct row + Model revenue r232 + Model price A2. This scales
  with each ticker's actual SBC magnitude rather than a hard-coded 0.5M/qtr that
  over-modeled SBC for low-SBC tickers (KTB Q1 actual SBC = 0.13M/qtr empirical
  vs 0.5M default = 4x over). Pass build_sbc_pct_row=None to fall back to the
  legacy float `sbc_dilution_per_qtr` constant (rare; only use for tickers where
  sbc_pct row isn't available in Build).

Without this helper, sector modules that don't write r252/r253 leave the
template's broken self-reference formulas in place, causing shares to hold
flat across all 23 forecast quarters → Summary tab FY30=FY31 multiples
identical, EPS gap vs cons compounds over time.
"""
from openpyxl.utils import get_column_letter


def wire_share_count_forecast(
    ws_model,
    tpl_qtr_cols_fcst,
    tpl_qtr_cols_hist,
    build_buyback_row,
    sbc_dilution_per_qtr: float = 0.5,
    build_sbc_pct_row=None,
    revenue_model_row: int = 232,
):
    """Write basic + diluted share forecast formulas to Model r252 / r253.

    Args:
        ws_model:               openpyxl Model worksheet
        tpl_qtr_cols_fcst:      list of int column indices for forecast quarters
        tpl_qtr_cols_hist:      list of int column indices for hist quarters
                                (last element used to anchor diluted-basic spread)
        build_buyback_row:      int Build row containing $ buyback per quarter, OR None
                                if the Build tab has no buyback row (e.g., ETSY, ONON, PUIG).
                                When None, only SBC dilution applies.
        sbc_dilution_per_qtr:   FALLBACK net SBC dilution in M shares per quarter.
                                Only used if build_sbc_pct_row is None (legacy mode).
                                Default 0.5 — INCORRECT for most tickers; pass
                                build_sbc_pct_row instead.
        build_sbc_pct_row:      int Build row containing sbc_pct of revenue (preferred mode).
                                When provided, dilution = sbc_pct × rev / price (scales
                                with ticker's actual SBC magnitude).
        revenue_model_row:      int Model row for revenue (default 232).

    Formula logic:
        basic_t   = IF(ISNUMBER(price), basic_{t-1} - buyback_t/price + SBC_dil_t, basic_{t-1})
                    where SBC_dil_t = (sbc_pct_t × rev_t) / price (if build_sbc_pct_row)
                                    OR = sbc_dilution_per_qtr (legacy fallback)
        diluted_t = basic_t + (last_hist_diluted - last_hist_basic)
    """
    if not tpl_qtr_cols_fcst or not tpl_qtr_cols_hist:
        return
    last_hist_cl = get_column_letter(tpl_qtr_cols_hist[-1])
    # Diluted-basic spread anchor: captured from last hist quarter, held flat in forecast.
    spread_expr = f"${last_hist_cl}$253-${last_hist_cl}$252"

    for tpl_col in tpl_qtr_cols_fcst:
        cl = get_column_letter(tpl_col)
        pl = get_column_letter(tpl_col - 1)
        # SBC dilution component: prefer formula-based (sbc_pct × rev / price) if available.
        if build_sbc_pct_row is not None:
            sbc_dil_expr = f"Build!{cl}{build_sbc_pct_row}*Model!{cl}{revenue_model_row}/Model!$A$2"
        else:
            sbc_dil_expr = f"{sbc_dilution_per_qtr}"
        # Basic shares roll-forward — buyback term only added if Build has a buyback row.
        if build_buyback_row is not None:
            basic_expr = (
                f"=IF(ISNUMBER(Model!$A$2),"
                f"{pl}252-Build!{cl}{build_buyback_row}/Model!$A$2+{sbc_dil_expr},"
                f"{pl}252)"
            )
        else:
            # No buyback configured; SBC dilution still applies (additive).
            if build_sbc_pct_row is not None:
                basic_expr = f"=IF(ISNUMBER(Model!$A$2),{pl}252+{sbc_dil_expr},{pl}252)"
            else:
                basic_expr = f"={pl}252+{sbc_dil_expr}"
        ws_model.cell(252, tpl_col).value = basic_expr
        ws_model.cell(252, tpl_col).number_format = '#,##0.0'
        # Diluted = basic + (last_hist_diluted - last_hist_basic), anchored on hist
        ws_model.cell(253, tpl_col).value = f"={cl}252+({spread_expr})"
        ws_model.cell(253, tpl_col).number_format = '#,##0.0'
