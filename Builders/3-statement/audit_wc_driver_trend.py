"""audit_wc_driver_trend.py — working-capital forecast drivers must follow the HISTORICAL TREND.

The defect (BIRK 2026-06-08, Sid caught): inventory_days and prepaid_pct_of_rev were anchored to a
single ELEVATED spot quarter (Q1-26) held FLAT, when the hist is strongly SEASONAL and the spot
quarter was an outlier. That over-built WC and made forecast FCF a ~EUR86M outlier vs the broker
median. The rule ([[feedback_forecast_wc_off_historical_trends]]): every WC driver is forecast off
its hist trend (level + seasonality), never a single spot quarter, absent strong named evidence.

This is the ENFORCEMENT layer for that memory (a memory is recalled probabilistically; a gate fires
every build). WARN-ONLY by design: WC seasonality/level judgement is legitimately analyst-driven, so
a hard FAIL would red the fleet on defensible curves and get ignored. It surfaces two mechanical
signals for analyst review:

  (A) SPOT-ANCHOR-TO-OUTLIER: the forecast (year-1 mean) sits within ANCHOR_TOL of the LATEST hist
      quarter, AND that latest quarter is an OUTLIER (> OUTLIER_TOL off the trailing-hist mean).
      => the forecast is anchored to a spot quarter that is not representative of the trend.
  (B) SEASONALITY-LOST: hist is clearly seasonal (max/min of the trailing quarters > SEASONAL_RATIO)
      but the forecast curve is ~FLAT (coefficient of variation < FLAT_CV).
      => a flat forecast discards a real seasonal pattern (and, on a days-vs-quarterly-COGS basis,
         can invert the true seasonal level pattern).

Drivers checked (template-standard Model rows): inventory_days (r263 vs COGS r24), ar_days (r262 vs
rev r10), ap_days (r275 vs COGS r24), accrued_days (r276 vs rev r10), prepaid_pct_of_rev (r264 / r10).

Usage: python audit_wc_driver_trend.py <TICKER>
Prints `SUMMARY: 0 FAIL / N WARN`; exits 0 (warn-only).
"""
import sys
import importlib
import statistics
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

ANCHOR_TOL   = 0.05    # forecast within 5% of latest hist quarter = "anchored to it"
OUTLIER_TOL  = 0.18    # latest hist quarter > 18% off the trailing-hist mean = "outlier"
SEASONAL_RATIO = 1.30  # hist max/min > 1.30 = "seasonal"
FLAT_CV      = 0.03    # forecast coeff-of-variation < 3% = "flat"
HIST_Q       = 8       # trailing hist quarters to profile

# (driver attr, numerator Model row, denominator Model row, days?, seasonality_check?)
#   denominator: COGS r24 / rev r10. seasonality_check restricted to the LEVEL-critical drivers
#   (inventory + prepaid) where a lost seasonal pattern materially mis-states the WC build / FCF;
#   AR/AP days held flat at the hist mean is an acceptable simplification (their apparent seasonality
#   is largely a days-vs-quarterly-COGS artifact). SPOT-ANCHOR-TO-OUTLIER applies to ALL drivers.
DRIVERS = [
    ('inventory_days',     263, 24, True,  True),
    ('ar_days',            262, 10, True,  False),
    ('ap_days',            275, 24, True,  False),
    ('accrued_days',       276, 10, True,  False),
    ('prepaid_pct_of_rev', 264, 10, False, True),
]


def _num(ws, r, c):
    v = ws.cell(row=r, column=c).value
    return v if isinstance(v, (int, float)) else None


def audit(ticker: str) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    wb = openpyxl.load_workbook(cfg.identity.output_path, data_only=True)
    ws = wb['Model']

    # Identify hist quarterly columns: header row 3, quarter labels without trailing 'E'.
    hist_cols, fcst_cols = [], []
    for c in range(2, ws.max_column + 1):
        h = ws.cell(row=3, column=c).value
        if not isinstance(h, str):
            continue
        hl = h.strip()
        is_q = hl[:1] == 'Q' and 'FY' not in hl.upper() and hl[1:2].isdigit()
        is_q = is_q or (hl[:1] == 'Q' and '-' in hl)  # 'Q1-2025' style
        if not is_q:
            continue
        (fcst_cols if hl.rstrip().endswith('E') else hist_cols).append(c)

    print(f"\n{'='*88}\nWC DRIVER TREND -- {ticker}\n{'='*88}")
    print(f"  hist q-cols={len(hist_cols)}  fcst q-cols={len(fcst_cols)}")
    if len(hist_cols) < 4 or len(fcst_cols) < 4:
        print("  [N/A] insufficient quarterly columns (non-quarterly or sparse) — skipped.")
        print("\nSUMMARY: 0 FAIL / 0 WARN")
        return 0

    warns = []
    for attr, num_r, den_r, is_days, seasonality_check in DRIVERS:
        # ---- hist series (days or %) over the trailing HIST_Q quarters ----
        hist_vals = []
        for c in hist_cols[-HIST_Q:]:
            num = _num(ws, num_r, c)
            den = _num(ws, den_r, c)
            if num is None or not den:
                continue
            hist_vals.append(num / den * 91.0 if is_days else num / den)
        if len(hist_vals) < 4:
            continue
        hmean = statistics.fmean(hist_vals)
        hmedian = statistics.median(hist_vals)   # robust to a single spike quarter (the mean is not)
        hlatest = hist_vals[-1]
        hmax, hmin = max(hist_vals), min(hist_vals)
        if hmedian == 0:
            continue

        # ---- forecast series from the config curve (first 4 forecast period values) ----
        curve = getattr(cfg.build, attr, None)
        if not isinstance(curve, dict) or not curve:
            continue
        # builder forecast period names, in order
        try:
            from sector_kpis.consumer_brand import _consumer_brand_fcst_period_names as _names
            pnames = _names(cfg.time_axis)
        except Exception:
            pnames = list(curve.keys())
        fvals = [curve[p] for p in pnames if p in curve]
        if len(fvals) < 4:
            fvals = list(curve.values())
        f1 = fvals[:4]                       # year-1 forecast values
        fmean = statistics.fmean(f1)
        fcv = (statistics.pstdev(f1) / fmean) if fmean else 0.0

        # ---- signal (A): spot-anchor to an outlier latest quarter ----
        # Compare the latest quarter to the MEDIAN (robust to a single spike that would distort the
        # mean and misfire — e.g. GTLB accrued_days had a 150 outlier inflating the mean to 50.4 while
        # the normalized level ~34 is where the forecast correctly sits).
        latest_off = abs(hlatest - hmedian) / hmedian
        anchored = abs(fmean - hlatest) / hlatest < ANCHOR_TOL if hlatest else False
        # Structural-ramp guard (2026-06-09): the latest quarter is only a SPOT OUTLIER if it jumped off
        # the RECENT level too. If the last 3 quarters before it are at a similar level (sustained ramp /
        # new structural plateau, e.g. NVDA inventory 106/119/114/115 — demand-driven build, not a one-off
        # spike), the latest IS the current trend and anchoring near it is correct — even if it sits above
        # the stale full-window median. Suppress the flag when latest is within OUTLIER_TOL of the prior-3q
        # median. (Can only REDUCE false positives; a true one-off spike still flags.)
        _recent_prior = statistics.median(hist_vals[-4:-1]) if len(hist_vals) >= 4 else hmedian
        _latest_off_recent = abs(hlatest - _recent_prior) / _recent_prior if _recent_prior else 0.0
        sustained = _latest_off_recent <= OUTLIER_TOL
        if anchored and latest_off > OUTLIER_TOL and not sustained:
            warns.append(f"[{attr}] SPOT-ANCHOR-TO-OUTLIER: forecast yr-1 mean {fmean:.3g} ~= latest hist "
                         f"quarter {hlatest:.3g}, but that quarter is {(hlatest-hmedian)/hmedian:+.0%} off the "
                         f"{len(hist_vals)}-qtr hist MEDIAN {hmedian:.3g} (range {hmin:.3g}-{hmax:.3g}). "
                         f"Forecast off the TREND, not the spot quarter.")

        # ---- signal (B): seasonality lost (hist seasonal, forecast flat) ----
        # Ramp guard (2026-06-09): a high max/min can be a structural RAMP (monotonic trend), not a
        # repeating seasonal CYCLE. If the recent half-window mean is materially above the earlier half
        # (e.g. NVDA inventory ramping 78→115 on data-center demand), the dispersion is trend not season,
        # and a smooth/declining forecast is correct — don't demand a seasonal pattern. Only treat as
        # seasonal when the series is NOT a one-directional ramp.
        _h = hist_vals
        _half = max(2, len(_h) // 2)
        _early = statistics.fmean(_h[:_half]); _late = statistics.fmean(_h[-_half:])
        is_ramp = (abs(_late - _early) / _early > 0.25) if _early else False
        seasonal = ((hmax / hmin) > SEASONAL_RATIO) and not is_ramp if hmin > 0 else False
        flat = fcv < FLAT_CV
        if seasonality_check and seasonal and flat:
            warns.append(f"[{attr}] SEASONALITY-LOST: hist is seasonal (max/min {hmax/hmin:.2f} over {len(hist_vals)} q) "
                         f"but the forecast curve is ~flat (CV {fcv:.1%}). Reproduce the hist seasonal pattern; "
                         f"anchor the fiscal-year-END level to hist.")

    print(f"\nSUMMARY: 0 FAIL / {len(warns)} WARN")
    for w in warns:
        print(f"  * WARN {w}")
    if not warns:
        print("  (all WC drivers track the hist trend — no spot-anchor / seasonality-lost signals)")
    return 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("usage: python audit_wc_driver_trend.py <TICKER>")
        sys.exit(2)
    audit(sys.argv[1].upper())
    sys.exit(0)
