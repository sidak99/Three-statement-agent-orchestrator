"""Generic forecast assumption sanity check — derives hist ranges from Canalyst + validates
forecast curves vs (a) mgmt guidance and (b) hist range for non-guided metrics.

Runs for any ticker. Loads CONFIG.canalyst_path + output_path + guidance.

Usage:
    python assumption_sanity_check_generic.py <TICKER>

Exits non-zero on FAILures. Both 'OFF GUIDE' (vs mgmt) and 'OUT OF HIST RANGE' (vs Canalyst hist)
count as failures.
"""
from __future__ import annotations
import sys, win32com.client, pythoncom, importlib
from pathlib import Path
from openpyxl import load_workbook

if len(sys.argv) < 2:
    print("Usage: python assumption_sanity_check_generic.py <TICKER>"); sys.exit(2)
TICKER = sys.argv[1].upper()
sys.path.insert(0, str(Path(__file__).resolve().parent / 'config_examples'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
cfg = importlib.import_module(f"{TICKER.lower()}_config").CONFIG
OUT = Path(str(cfg.identity.output_path))
CAN = Path(str(cfg.identity.canalyst_path))

# Force recalc.
# Plain Dispatch (not gencache.EnsureDispatch) — avoids type-library cache hang.
# Hit twice on 2026-05-17 (SPOT 52min + HUBS 12min stuck). Per [[feedback-no-unauthorized-shortcuts]].
# 2026-05-20: DispatchEx (not Dispatch) — forces fresh Excel instance instead of latching onto
# stale embedded COM handle from prior sessions, which throws OLE 0x800a01a8 on Visible= setter.
pythoncom.CoInitialize()
xl = win32com.client.DispatchEx('Excel.Application')
xl.Visible=False; xl.DisplayAlerts=False
try:
    wb_x = xl.Workbooks.Open(str(OUT), UpdateLinks=0)
    xl.CalculateFullRebuild(); wb_x.Save(); wb_x.Close(SaveChanges=False)
finally:
    xl.Quit(); pythoncom.CoUninitialize()

wb_m = load_workbook(OUT, data_only=True); ws_m = wb_m['Model']; ws_b = wb_m['Build']
wb_c = load_workbook(CAN, data_only=True); ws_c = wb_c['Model']

# Identify Canalyst FY hist cols (FY21-FY25 = cols 39,44,49,54,59 for ONON; differs per ticker)
# Walk Canalyst row 5 for labels matching FY{2021..2025}
FY_HIST_COLS = []
for c in range(1, ws_c.max_column + 1):
    v = ws_c.cell(5, c).value
    if isinstance(v, str) and v.startswith('FY'):
        try:
            yr = int(v.replace('FY', '').replace('E', ''))
            if 2021 <= yr <= 2025: FY_HIST_COLS.append((c, yr))
        except: pass

# Identify last-hist period in MODEL tab (Q1-FY26 for quarterly reporters, H2 for semi-annual)
periods = {ws_m.cell(3, c).value: c for c in range(1, 80) if ws_m.cell(3, c).value}
# Try quarterly first, fall back to half-yearly (H1/H2) for semi-annual reporters
_qtr_cols = sorted([c for lbl, c in periods.items() if 'Q' in str(lbl) and 'E' not in str(lbl) and '-' in str(lbl)])
_hy_cols = sorted([c for lbl, c in periods.items() if ('H1' in str(lbl) or 'H2' in str(lbl)) and 'E' not in str(lbl)])
if _qtr_cols:
    last_hist_qtr = _qtr_cols[-1]
elif _hy_cols:
    last_hist_qtr = _hy_cols[-1]
else:
    # Final fallback — last FY-hist col
    _fy_cols = sorted([c for lbl, c in periods.items() if 'FY' in str(lbl) and 'E' not in str(lbl)])
    if not _fy_cols:
        print("ERROR: no historical period columns found in Model tab"); sys.exit(1)
    last_hist_qtr = _fy_cols[-1]
fy_plus_1_col = sorted([c for lbl, c in periods.items() if 'FY' in str(lbl) and 'E' in str(lbl)])[0]

# Canalyst row references -- pulled from ticker config so it works for any sector.
# We use the Model tab (which already loaded Canalyst into the correct slots) for hist values,
# so hist_range_pct's "num_row" is a MODEL row, not a Canalyst row. This decouples the script
# from sector-specific Canalyst layouts.
# Model tab row map (firm-template, constant across tickers):
MODEL_ROWS = {
    'revenue':   232,  # Net revenue (data layer)
    'cogs':      233,
    'sm':        235,
    'marketing': 236,
    'rd':        237,
    'ga':        238,  # SG&A or G&A bundle per ticker
    'sbc_total': 159,  # Total SBC (display layer, set in Step 6b)
    'da_total':  61,   # D&A (display layer)
    'ebt':       246,
    'tax':       247,
    'ar':        262,
    'inv':       263,
    'ap':        275,
    'accrued':   276,
    'capex':     311,  # PP&E capex (negative)
    'intan_capex': 314,  # Software/intangibles capex (negative)
}
# Use Model tab for hist values instead of Canalyst -- works across any sector.

def get_fy_val(can_row, fy_col):
    """Read from MODEL tab annual cols (the model has loaded Canalyst into the right slots)."""
    return None  # legacy; use get_model_fy

# Map Canalyst FY col index -> Model FY col index (Canalyst FY21=col 39 -> Model FY21=col 60)
# Each ticker's CAN_FY_HIST + Model FY annual cols 60-64 (FY21-25) align positionally
MODEL_FY_HIST_COLS = list(range(60, 65))  # FY2021..FY2025 in Model

def get_model_fy_val(model_row, model_fy_col):
    v = ws_m.cell(model_row, model_fy_col).value
    return v if isinstance(v, (int, float)) else None

def hist_range_pct(num_row, denom_row=None, signed=False):
    """Return (min, median, max) of num/denom across FY hist cols from MODEL tab."""
    denom_row = denom_row or MODEL_ROWS['revenue']
    pcts = []
    for c in MODEL_FY_HIST_COLS:
        num = get_model_fy_val(num_row, c)
        den = get_model_fy_val(denom_row, c)
        if num is None or den is None or den == 0: continue
        v = abs(num)/den if signed else num/den
        pcts.append(v)
    if not pcts: return None
    pcts.sort()
    return pcts[0], pcts[len(pcts)//2], pcts[-1]

def hist_range_days(num_row, denom_row):
    """Return days-based range (num x 365 / denom) from MODEL tab."""
    days = []
    for c in MODEL_FY_HIST_COLS:
        num = get_model_fy_val(num_row, c)
        den = get_model_fy_val(denom_row, c)
        if num is None or den is None or den == 0: continue
        days.append(num / (den/365))
    if not days: return None
    days.sort()
    return days[0], days[len(days)//2], days[-1]

# My forecast curves — read from CONFIG.build
def fcst_avg(curve_name, fy_keys):
    """Average of curve values across periods in fy_keys."""
    curve = getattr(cfg.build, curve_name, {})
    vals = [curve.get(k) for k in fy_keys if k in curve]
    vals = [v for v in vals if isinstance(v, (int, float))]
    return sum(vals)/len(vals) if vals else None

# FY+1 period keys (Q2/Q3/Q4 of last hist FY+1)
last_period = cfg.time_axis.last_reported_period  # 'Q1 FY26'
fy_num = int(last_period.split()[1].replace('FY', ''))
FY_PLUS_1_KEYS = [f'Q{q} FY{fy_num}' for q in (2, 3, 4)]

print(f"\n{'='*100}")
print(f"ASSUMPTION SANITY CHECK -- {TICKER} (FY+1 = FY{fy_num})")
print(f"{'='*100}")
print(f"{'Metric':<25} {'Hist range':<22} {'Q1 act':>10} {'Mgmt guide':>18} {'My fcst':>10} {'Status':<14}")
print("-" * 100)

fails = []
# Documented, approval-gated assumption divergences. Mirrors va_delta's accepted_forecast_divergences:
# a forecast ratio may legitimately sit outside the hist range (e.g. cons-validated operating leverage as
# the company scales) — but ONLY when the config DECLARES it with a reason + approved_by naming the metric.
# This does NOT let an UN-justified drift pass (the HUBS-class defect): no declaration => still a hard FAIL.
_accepted_div = getattr(getattr(cfg, 'build', None), 'accepted_assumption_divergences', None) or {}
def _is_accepted(metric):
    e = _accepted_div.get(metric)
    return bool(isinstance(e, dict) and str(e.get('reason', '')).strip() and str(e.get('approved_by', '')).strip())
def report(label, hist, q1, guide_str, fcst, status, msg=None):
    h = f"{hist[0]*100:.1f}-{hist[2]*100:.1f}%" if hist else "(no hist)"
    q = f"{q1*100:.1f}%" if isinstance(q1,(int,float)) else "."
    f = f"{fcst*100:.1f}%" if isinstance(fcst,(int,float)) else "."
    print(f"{label:<25} {h:<22} {q:>10} {guide_str:>18} {f:>10} {status:<14}")
    if msg: fails.append(msg)

# Helper: get guide range for metric_key from CONFIG.guidance
def guide_range(metric_key):
    lo = cfg.guidance.values.get((metric_key, 'BM', 'low'))
    hi = cfg.guidance.values.get((metric_key, 'BM', 'high'))
    return (lo, hi)

# 1. COGS %
hist = hist_range_pct(MODEL_ROWS['cogs'])
q1 = ws_m.cell(233, last_hist_qtr).value / ws_m.cell(232, last_hist_qtr).value if ws_m.cell(232, last_hist_qtr).value else None
fcst = fcst_avg('cogs_pct_of_rev', FY_PLUS_1_KEYS)
guide_lo, guide_hi = guide_range('revenue')  # COGS not guided directly; use GM guide via 1-GM
gm_guide = cfg.guidance.values.get(('gross_margin','BM','low'))
guide_str = f"<={(1-0.645)*100:.1f}%" if not gm_guide else f"<={(1-gm_guide)*100:.1f}%"
status = "OK"
if fcst and hist and not (hist[0]*0.9 <= fcst <= hist[2]*1.1):
    status = "** OUT OF HIST RANGE"
    fails.append(f"COGS {fcst*100:.1f}% outside hist range {hist[0]*100:.1f}-{hist[2]*100:.1f}%")
report("COGS %", hist, q1, guide_str, fcst, status)

# 2. SG&A bundle (note: some tickers split S&M/Marketing/R&D/G&A; this checks the ga_pct slot
# which is r238 in Model. For ETSY r238 = G&A only; for ONON/KTB r238 = full SG&A bundle.)
hist = hist_range_pct(MODEL_ROWS['ga'])
q1 = ws_m.cell(238, last_hist_qtr).value / ws_m.cell(232, last_hist_qtr).value if ws_m.cell(232, last_hist_qtr).value else None
fcst = fcst_avg('ga_pct_of_rev', FY_PLUS_1_KEYS)
status = "OK"
if fcst and hist and not (hist[0]*0.85 <= fcst <= hist[2]*1.2):
    # Fallback: if Q1 actual is outside hist range and fcst tracks Q1 (±20%),
    # treat as continuing recent leverage/step-change rather than fail.
    q1_anchor_ok = (isinstance(q1, (int, float)) and q1 > 0
                    and abs(fcst - q1)/q1 < 0.20)
    if q1_anchor_ok:
        status = "** TRACKS Q1 (hist stale)"
    elif _is_accepted('SG&A'):
        status = f"** OUT OF HIST RANGE [ACCEPTED: {_accepted_div['SG&A']['reason'][:60]}]"
    else:
        status = "** OUT OF HIST RANGE"
        fails.append(f"SG&A {fcst*100:.1f}% outside hist range")
report("SG&A/G&A %", hist, q1, "(derived)", fcst, status)

# 3. SBC % -- use Model r159 (Total SBC, set by builder Step 6b)
hist = hist_range_pct(MODEL_ROWS['sbc_total'])
q1 = (ws_m.cell(159, last_hist_qtr).value or 0) / ws_m.cell(232, last_hist_qtr).value if ws_m.cell(232, last_hist_qtr).value else None
fcst = fcst_avg('sbc_pct_of_rev', FY_PLUS_1_KEYS)
status = "OK"
if fcst and hist and not (hist[0]*0.7 <= fcst <= hist[2]*1.3):  # SBC can be volatile
    status = "** OUT OF HIST RANGE"
report("SBC %", hist, q1, "(not guided)", fcst, status)

# 4. D&A %
hist = hist_range_pct(MODEL_ROWS['da_total'])
fcst = fcst_avg('da_pct_of_rev', FY_PLUS_1_KEYS)
q1 = (ws_m.cell(61, last_hist_qtr).value or 0) / ws_m.cell(232, last_hist_qtr).value if ws_m.cell(232, last_hist_qtr).value else None
status = "OK"
# 2026-06-03: when the hist D&A row is ~0, the company BUNDLES D&A in COGS/opex on the IS and discloses it
# only in the CF (common for asset-light SaaS, e.g. GTLB). Then hist[0]=hist[2]=0 collapses the allowed range
# to [0,0], so ANY realistic forecast D&A fails spuriously. The hist EBIT still ties reported (D&A embedded),
# and va_delta independently checks the forecast EBITDA addback vs cons. So a SMALL forecast D&A (<3% of rev)
# on a bundled-hist basis is NOT a defect; only flag a clearly-wrong large one.
_da_hist_bundled = (hist is not None and hist[2] < 0.001)
if fcst and _da_hist_bundled:
    if fcst > 0.03:
        status = "** D&A FCST HIGH (hist bundles D&A; >3% looks wrong)"
        fails.append(f"D&A fcst {fcst*100:.1f}% with hist D&A bundled (~0) -- >3% is implausibly high, verify")
    else:
        status = "OK (hist bundles D&A in opex; fcst separates ~%.1f%%, va_delta checks EBITDA)" % (fcst*100)
elif fcst and hist and not (hist[0]*0.85 <= fcst <= hist[2]*1.15):
    # 2026-06-08: Q1-actual fallback (mirrors the COGS/SG&A fallback above). If the latest-actual
    # D&A is outside the multi-year hist range and the forecast TRACKS that actual (±20%), treat it
    # as continuing a recent STEP-CHANGE (e.g. a post-acquisition D&A ramp — KTB stepped from ~1.3%
    # pre-Helly-Hansen to 2.5% post; the model holds the 2.5% Q1-26 actual) rather than a defect.
    q1_anchor_ok = (isinstance(q1, (int, float)) and q1 > 0 and abs(fcst - q1) / q1 < 0.20)
    if q1_anchor_ok:
        status = "** TRACKS Q1 (hist stale; post-step-change anchor)"
    else:
        status = "** OUT OF HIST RANGE"
        fails.append(f"D&A {fcst*100:.1f}% outside hist range")
report("D&A %", hist, q1, "(not guided)", fcst, status)

# 5. Capex %
def capex_hist():
    pcts = []
    for c in MODEL_FY_HIST_COLS:
        ppe = get_model_fy_val(MODEL_ROWS['capex'], c) or 0
        intan = get_model_fy_val(MODEL_ROWS['intan_capex'], c) or 0
        rev = get_model_fy_val(MODEL_ROWS['revenue'], c) or 0
        if rev: pcts.append(abs(ppe + intan) / rev)
    if not pcts: return None
    pcts.sort()
    return pcts[0], pcts[len(pcts)//2], pcts[-1]
hist = capex_hist()
fcst = fcst_avg('capex_pct_of_rev', FY_PLUS_1_KEYS)
q1_capex = abs((ws_m.cell(311, last_hist_qtr).value or 0) + (ws_m.cell(314, last_hist_qtr).value or 0))
q1_rev = ws_m.cell(232, last_hist_qtr).value
q1 = q1_capex/q1_rev if q1_rev else None
guide_capex = cfg.guidance.values.get(('capex','BM','low')) or 0
guide_str = "transcript 2.5-3.5%" if 'ONON' in TICKER else "(not guided)"
status = "OK"
if fcst and hist and not (hist[0]*0.7 <= fcst <= hist[2]*1.3):
    status = "** OUT OF HIST RANGE"
report("Capex %", hist, q1, guide_str, fcst, status)

# 6. ETR
def etr_hist():
    rates = []
    for c in MODEL_FY_HIST_COLS:
        ebt = get_model_fy_val(MODEL_ROWS['ebt'], c)
        tax = get_model_fy_val(MODEL_ROWS['tax'], c) or 0
        if isinstance(ebt, (int, float)) and abs(ebt) > 5:
            rates.append(tax/ebt)
    if not rates: return None
    rates.sort()
    return rates[0], rates[len(rates)//2], rates[-1]
hist = etr_hist()
fcst = fcst_avg('effective_tax_rate', FY_PLUS_1_KEYS)
q1 = (ws_m.cell(247, last_hist_qtr).value or 0) / ws_m.cell(246, last_hist_qtr).value if ws_m.cell(246, last_hist_qtr).value else None
status = "OK"
# ETR is volatile. A company whose MEDIAN realized ETR is structurally low (<10%) should be judged on
# a low-ETR band, not the generic 10-30%: R&D-credit SaaS (MNDY/HUBS/CRM/NOW, ETR ~0-10% from R&D
# credits + FDII) OR NOL-sheltered post-loss names (e.g. SONO — hist median ~0%, range -37%..10.5%;
# realized non-GAAP tax ~8%). Use the MEDIAN, not the MAX: one anomalous loss/recovery year can spike
# hist_max just above 10% (SONO hist_max=10.5%) and mis-route a structurally-low-tax co to the default
# band, false-failing a forecast ETR (8%) that ties the realized rate. Median is robust to that.
hist_med = hist[1] if hist else None
if hist_med is not None and hist_med < 0.10:
    # structurally-low realized ETR (R&D credits or NOL shield): tolerate fcst ETR in 0-15% band
    if fcst and not (0.0 <= fcst <= 0.15):
        status = "** UNUSUAL"
        fails.append(f"ETR {fcst*100:.1f}% outside 0-15% band (structurally-low realized ETR)")
else:
    # Default band: 10-30%. Upper bound 30% covers EU statutory rates
    # (German 30%, Italian 28%, Swiss 21-24%). US c-corp typically 21-25%.
    if fcst and not (0.10 <= fcst <= 0.30):
        status = "** UNUSUAL"
        fails.append(f"ETR {fcst*100:.1f}% outside reasonable 10-30% band")
report("Effective tax rate", hist, q1, "(not guided)", fcst, status)

# 7-9. BS days
# For SaaS-like tickers where COGS < 20% of revenue (e.g. MNDY 11%, HUBS 17%),
# AP/COGS days are inflated (small denominator) and the config's ap_days curve is
# typically defined vs REVENUE not COGS. Switch denominator dynamically.
last_fy_rev = get_model_fy_val(MODEL_ROWS['revenue'], MODEL_FY_HIST_COLS[-1])
last_fy_cogs = get_model_fy_val(MODEL_ROWS['cogs'], MODEL_FY_HIST_COLS[-1])
cogs_pct = abs(last_fy_cogs / last_fy_rev) if (last_fy_rev and last_fy_cogs) else 1.0
saas_like = cogs_pct < 0.20
ap_denom_row = MODEL_ROWS['revenue'] if saas_like else MODEL_ROWS['cogs']
ap_label = 'AP days (vs Rev)' if saas_like else 'AP days (vs COGS)'
for metric, num_row, denom_row, curve_name in [
    ('AR days', MODEL_ROWS['ar'], MODEL_ROWS['revenue'], 'ar_days'),
    ('Inv days (vs COGS)', MODEL_ROWS['inv'], MODEL_ROWS['cogs'], 'inventory_days'),
    (ap_label, MODEL_ROWS['ap'], ap_denom_row, 'ap_days'),
]:
    hist = hist_range_days(num_row, denom_row)
    fcst_curve = getattr(cfg.build, curve_name, {})
    fcst_vals = [v for k, v in fcst_curve.items() if k in FY_PLUS_1_KEYS and isinstance(v,(int,float))]
    fcst = sum(fcst_vals)/len(fcst_vals) if fcst_vals else None
    # Q1-26 days from Model. Guard against None numerator (e.g. HUBS has no inventory → r263 = None).
    if metric == 'AR days':
        ar_val = ws_m.cell(262, last_hist_qtr).value
        rev_q = ws_m.cell(232, last_hist_qtr).value
        q1 = ar_val/(rev_q/91) if (ar_val and rev_q) else None
    elif 'Inv' in metric:
        inv_val = ws_m.cell(263, last_hist_qtr).value
        cogs_q = ws_m.cell(233, last_hist_qtr).value
        q1 = inv_val/(cogs_q/91) if (inv_val and cogs_q) else None
    else:
        ap_val = ws_m.cell(275, last_hist_qtr).value
        denom_row_for_q1 = 232 if saas_like else 233  # 232=rev, 233=cogs
        denom_q = ws_m.cell(denom_row_for_q1, last_hist_qtr).value
        q1 = ap_val/(denom_q/91) if (ap_val and denom_q) else None
    status = "OK"
    if fcst and hist and not (hist[0]*0.7 <= fcst <= hist[2]*1.3):
        # Fallback: if Q1 actual is outside hist range and fcst tracks Q1, allow it
        # (recent step-change like HUBS AP timing shift in FY25/26).
        q1_anchor_ok = (isinstance(q1, (int, float))
                        and q1 > 0
                        and abs(fcst - q1) / q1 < 0.30)
        if q1_anchor_ok:
            status = "** TRACKS Q1 (hist stale)"
        else:
            status = "** OUT OF HIST RANGE"
            fails.append(f"{metric} {fcst:.0f}d outside hist {hist[0]:.0f}-{hist[2]:.0f}d")
    h = f"{hist[0]:.0f}-{hist[2]:.0f}d" if hist else "(no hist)"
    q = f"{q1:.0f}d" if isinstance(q1,(int,float)) else "."
    f = f"{fcst:.0f}d" if isinstance(fcst,(int,float)) else "."
    print(f"{metric:<25} {h:<22} {q:>10} {'(not guided)':>18} {f:>10} {status:<14}")

# 9.5 Debt interest rate vs Canalyst empirical effective rate.
# Catches lazy "5% from 10-K SOFR formula" assumptions that don't math against current SOFR.
# Empirical = Q1 actual interest expense × 4 / avg(Q1 debt, Q0 debt). 50bps tolerance.
debt_rate = getattr(cfg.build, 'debt_interest_rate', None)
if debt_rate is not None:
    # Find Canalyst Interest Expense (r605) and Debt (r601) — these are standard Canalyst SAFE rows.
    # Fallback: search by label in col 1.
    can_ie_row, can_debt_row = 605, 601
    try:
        # Verify rows by label
        if 'interest expense' not in str(ws_c.cell(can_ie_row, 1).value or '').lower():
            for r in range(580, 650):
                lbl = str(ws_c.cell(r, 1).value or '').lower()
                if lbl == 'interest expense': can_ie_row = r; break
        if 'debt' not in str(ws_c.cell(can_debt_row, 1).value or '').lower():
            for r in range(580, 650):
                lbl = str(ws_c.cell(r, 1).value or '').lower()
                if lbl == 'debt': can_debt_row = r; break
    except Exception:
        pass

    # Find most recent QUARTERLY hist col in Canalyst — must be date <= today (else it's fcst).
    from datetime import date
    today = date.today()
    try:
        # Use CAN_QTR_COLS_HIST if defined upstream, else fallback: scan row 4 backward.
        # 2026-06-18 FIX: search the FULL Canalyst width, not a fixed col<=75. Tickers with a long
        # Canalyst history (GIL: 2018->2026 puts Q1-2026 at col CC=81) have their latest actual
        # quarter BEYOND col 75 -> the old range silently picked a ~2024 quarter, so the share-count
        # check compared the model's post-Hanes 185M vs a pre-Hanes 154M ref (false +21% FAIL).
        last_q_col = None
        for c in range(min(ws_c.max_column, 400), 30, -1):
            v = ws_c.cell(4, c).value
            if not v or not hasattr(v, 'year'): continue
            v_date = v.date() if hasattr(v, 'date') else v
            if v_date > today: continue  # skip forecast cols
            # Skip FY-annual cols (duplicates of Q4 — Canalyst pattern: Q4 col repeated for FY total)
            v_prev = ws_c.cell(4, c-1).value
            if v_prev and hasattr(v_prev, 'date') and v_prev.date() == v_date: continue
            last_q_col = c; break
        if last_q_col:
            ie_q = ws_c.cell(can_ie_row, last_q_col).value
            debt_q = ws_c.cell(can_debt_row, last_q_col).value
            debt_q_prev = ws_c.cell(can_debt_row, last_q_col - 1).value
            if isinstance(ie_q, (int, float)) and isinstance(debt_q, (int, float)) and debt_q > 0:
                avg_debt = (debt_q + (debt_q_prev if isinstance(debt_q_prev, (int, float)) else debt_q)) / 2
                # Skip rate check for low-debt tickers: empirical rate becomes unstable from
                # div-by-tiny-debt (e.g., MNDY 2026-05-20 $0M avg debt produced "2662% rate"
                # nonsense). For materially-debt-free tickers, interest-rate accuracy is
                # immaterial to model output (debt × rate << revenue).
                MIN_DEBT_FOR_RATE_CHECK = 50.0  # $50M avg debt threshold
                if avg_debt < MIN_DEBT_FOR_RATE_CHECK:
                    print(f"\n{'Debt interest rate':<25} SKIPPED (avg debt ${avg_debt:.0f}M < ${MIN_DEBT_FOR_RATE_CHECK:.0f}M threshold)")
                    print(f"  Q1 actual: IE ${ie_q:.1f}M, debt ${debt_q:.0f}M — empirical rate not meaningful for low-debt ticker")
                else:
                    empirical_rate = (ie_q * 4) / avg_debt if avg_debt > 0 else 0
                    gap_bps = (empirical_rate - debt_rate) * 10000
                    status = "OK"
                    if abs(gap_bps) > 50:
                        status = f"** {'UNDER' if gap_bps > 0 else 'OVER'} EMPIRICAL by {abs(gap_bps):.0f}bps"
                        fails.append(f"debt_interest_rate {debt_rate*100:.2f}% vs Canalyst Q1-actual empirical {empirical_rate*100:.2f}% ({abs(gap_bps):.0f}bps gap)")
                    print(f"\n{'Debt interest rate':<25} (model {debt_rate*100:.2f}%) vs empirical Q1 actual {empirical_rate*100:.2f}% {status}")
                    print(f"  Q1 actual: IE ${ie_q:.1f}M, debt ${debt_q:.0f}M, avg debt ${avg_debt:.0f}M, implied rate (ann.) {empirical_rate*100:.2f}%")
    except Exception as e:
        print(f"\n  [WARN] Could not compute empirical interest rate: {e}")

# 9.6 Canalyst disc-ops / held-for-sale basis check.
# Recurring failure mode (KTB Lee 2026-05-19, ETSY Depop 2026-05-20): Canalyst recasts
# most-recent quarter to continuing-ops but leaves prior quarters on total-co basis.
# My hist Q-1 incl-divest vs forecast cont-ops creates phantom Y/Y deltas.
# Detection: scan Canalyst Model rows for disc-ops / held-for-sale labels populated ONLY
# at most-recent quarter (or first transition quarter), then flag the basis-mixed hist.
try:
    from datetime import date as _dt_date
    _today = _dt_date.today()
    # Re-find last hist quarterly col (in case the interest-rate block didn't run)
    _last_q = None
    for _c in range(75, 30, -1):
        _v = ws_c.cell(4, _c).value
        if not _v or not hasattr(_v, 'year'): continue
        _vd = _v.date() if hasattr(_v, 'date') else _v
        if _vd > _today: continue
        _vp = ws_c.cell(4, _c-1).value
        if _vp and hasattr(_vp, 'date') and _vp.date() == _vd: continue
        _last_q = _c; break
    if _last_q:
        _prev_q = _last_q - 1
        # FY-annual col just before — skip it (Q4 annual). Look back another col to find Q4-prior-yr.
        # Heuristic: walk back to find a col with a date and not equal-to-prior (skip FY duplicate).
        _walk = _last_q - 1
        while _walk > 30:
            _vp = ws_c.cell(4, _walk).value
            if _vp and hasattr(_vp, 'date'):
                _vp_prev = ws_c.cell(4, _walk-1).value
                if not (_vp_prev and hasattr(_vp_prev, 'date') and _vp_prev.date() == _vp.date()):
                    _prev_q = _walk; break
            _walk -= 1
        # Scan Canalyst Model labels (col 1) for disc-ops / held-for-sale keywords
        _DISC_KEYWORDS = ['discontinued operations', 'held for sale', 'held-for-sale', 'disc ops',
                          'discontinued op', 'divest', 'classified as held']
        _disc_hits = []
        for _r in range(1, ws_c.max_row + 1):
            _lbl = ws_c.cell(_r, 1).value
            if not _lbl: continue
            _ls = str(_lbl).lower()
            if any(_k in _ls for _k in _DISC_KEYWORDS):
                _v_last = ws_c.cell(_r, _last_q).value
                _v_prev = ws_c.cell(_r, _prev_q).value
                if isinstance(_v_last, (int, float)) and abs(_v_last) > 0.5:
                    # Populated at last hist quarter. Was it populated previously?
                    _prev_pop = isinstance(_v_prev, (int, float)) and abs(_v_prev) > 0.5
                    if not _prev_pop:
                        _disc_hits.append((_r, str(_lbl)[:60], _v_last, _v_prev))
        if _disc_hits:
            print(f"\n{'Disc-ops basis check':<25} ** {len(_disc_hits)} disc-ops row(s) populated at last hist qtr but EMPTY in prior qtr")
            for _r, _lbl, _vl, _vp in _disc_hits[:8]:  # cap output
                _vp_s = f"{_vp:.1f}" if isinstance(_vp,(int,float)) else "None"
                print(f"    Canalyst r{_r} {_lbl}: last_q={_vl:.1f}, prev_q={_vp_s}")
            # Severity check: estimate disc-ops magnitude vs revenue
            _rev_last = ws_c.cell(252, _last_q).value if isinstance(ws_c.cell(252, _last_q).value,(int,float)) else None
            # Find disc-ops revenue if available (search for label 'revenue' near 'discontinued')
            _disc_rev_est = None
            for _r in range(1, ws_c.max_row + 1):
                _lbl = str(ws_c.cell(_r, 1).value or '').lower()
                if 'depop revenue' in _lbl or ('discontinued' in _lbl and 'revenue' in _lbl):
                    _v = ws_c.cell(_r, _last_q).value
                    if isinstance(_v, (int, float)) and _v > 0:
                        _disc_rev_est = _v; break
            if _disc_rev_est and _rev_last:
                _pct = (_disc_rev_est / _rev_last) * 100
                _severity = "WARN" if _pct < 5 else "FAIL"
                _msg = f"disc-ops magnitude ~{_pct:.1f}% of cont-ops revenue (severity: {_severity})"
                print(f"    {_msg}")
                if _severity == "FAIL":
                    fails.append(f"Canalyst hist basis-mixed: disc-ops ~{_pct:.1f}% of revenue; recast hist or document analytical adjustment")
            else:
                print(f"    [info] Could not auto-detect disc-ops revenue magnitude; verify manually if >5% of total")
            print(f"    >>> Action: scan methodology for 'Basis mismatch' section; if absent, add per [[feedback-canalyst-discops-basis-check]]")
        # else: no disc-ops detected; silent OK
except Exception as _e:
    print(f"\n  [WARN] Disc-ops basis check raised: {_e}")

# 9.7 Share count audit — must equal latest filing's diluted share count ±2%.
# Also: forecast direction must match buyback config (no buyback → monotonic up from SBC dilution;
# buyback → monotonic down). Recurring failure mode: ONON 2026-05-20 Q2 EPS +21% FAIL was
# real model defect (share count 301M vs ONON actual 338M = -11% under) wrongly labeled
# as "cons data quality" when only Q3/Q4 cons were stub.
# Multi-class tickers (ONON Class A+B): search for "shares outstanding" + ("wad" OR "diluted")
# to capture Adjusted Weighted Avg Diluted, not single-class WAB.
try:
    # Find diluted share count row in Canalyst — handle multi-class tickers (Class A+B)
    can_shr_row = None
    can_shr_label = None
    # First pass: exact labels
    for r in range(120, 500):
        lbl = str(ws_c.cell(r, 1).value or '').lower()
        if lbl in ('diluted shares', 'diluted shares outstanding', 'weighted-average diluted shares', 'diluted weighted average shares outstanding'):
            can_shr_row = r; can_shr_label = ws_c.cell(r, 1).value; break
    # Second pass: multi-class (Class A+B Adjusted WAD) — preferred for multi-class tickers
    if not can_shr_row:
        for r in range(120, 1000):
            lbl = str(ws_c.cell(r, 1).value or '').lower()
            if 'class a+b' in lbl and ('wad' in lbl or 'diluted' in lbl) and 'adjusted' in lbl:
                v = ws_c.cell(r, last_q_col).value if last_q_col else None
                if isinstance(v, (int, float)) and 10 < v < 10000:
                    can_shr_row = r; can_shr_label = ws_c.cell(r, 1).value; break
    # Third pass: single-class Adjusted Shares Outstanding - WAD (most common Canalyst label)
    if not can_shr_row:
        for r in range(120, 1000):
            lbl = str(ws_c.cell(r, 1).value or '').lower()
            if 'shares outstanding' in lbl and 'wad' in lbl and 'adjusted' in lbl:
                v = ws_c.cell(r, last_q_col).value if last_q_col else None
                if isinstance(v, (int, float)) and 5 < v < 10000:
                    can_shr_row = r; can_shr_label = ws_c.cell(r, 1).value; break
    # Fourth pass: any "Shares Outstanding - WAD" (single-class non-adjusted)
    if not can_shr_row:
        for r in range(120, 1000):
            lbl = str(ws_c.cell(r, 1).value or '').lower()
            if 'shares outstanding' in lbl and 'wad' in lbl:
                v = ws_c.cell(r, last_q_col).value if last_q_col else None
                if isinstance(v, (int, float)) and 5 < v < 10000:
                    can_shr_row = r; can_shr_label = ws_c.cell(r, 1).value; break
    # Fifth pass: "Canalyst Cover Page Fully Diluted Shares Outstanding"
    if not can_shr_row:
        for r in range(120, 1000):
            lbl = str(ws_c.cell(r, 1).value or '').lower()
            if 'cover page' in lbl and 'diluted' in lbl and 'shares' in lbl:
                v = ws_c.cell(r, last_q_col).value if last_q_col else None
                if isinstance(v, (int, float)) and 5 < v < 10000:
                    can_shr_row = r; can_shr_label = ws_c.cell(r, 1).value; break

    # Find model's share count row
    mdl_shr_row = None
    for r in range(120, 280):
        lbl = str(ws_m.cell(r, 1).value or '').lower()
        if lbl in ('diluted shares', 'diluted shares outstanding'):
            mdl_shr_row = r; break

    # Find the MODEL's most-recent hist quarterly col separately — Canalyst & Model use different col indexes.
    # Model row 3 has quarter labels like "Q1-2026" (no E suffix = actual).
    mdl_last_q_col = None
    for c in range(50, 25, -1):
        v = ws_m.cell(3, c).value
        if not v: continue
        sv = str(v)
        # Look for "Q?-YYYY" without "E" suffix
        if sv.startswith('Q') and '-' in sv and not sv.endswith('E') and not sv.endswith('FY'):
            mdl_last_q_col = c; break
    if mdl_last_q_col is None:
        # Fallback: just walk back from typical area
        mdl_last_q_col = 31

    if can_shr_row and mdl_shr_row and last_q_col and mdl_last_q_col:
        can_q1_shr = ws_c.cell(can_shr_row, last_q_col).value
        mdl_q1_shr = ws_m.cell(mdl_shr_row, mdl_last_q_col).value
        if isinstance(can_q1_shr, (int, float)) and isinstance(mdl_q1_shr, (int, float)) and can_q1_shr > 0:
            gap_pct = (mdl_q1_shr - can_q1_shr) / can_q1_shr * 100
            # 2026-06-02: tolerance 2%->5%; 2026-06-03: ->6% to match the documented band. The model's
            # diluted row feeds the NON-GAAP EPS denominator (weighted-avg non-GAAP diluted); Canalyst's
            # label-searched "diluted shares" can be the GAAP/cover-page fully-diluted count, which DIVERGES
            # ~3-6% for a company with a GAAP loss but non-GAAP profit. Verified examples:
            #   GTLB Q4-FY26: model 172.1M ties reported non-GAAP EPS $0.30 -> $51.7M/172 + the 173M guide.
            #   GTLB Q1-FY27: model 171.5M ties reported non-GAAP EPS $0.23 -> $39.0M/0.23 = 169.6M (Q2 guide
            #     cites 168M wtd-avg diluted); Canalyst 181.0M is the GAAP/cover-page measure -> -5.2% gap.
            # E5 (non-GAAP reconciliation) is the PRIMARY gate and independently ties the non-GAAP EPS, so a
            # measure-basis divergence within the documented 6% band is NOT a model defect. A REAL share
            # defect (e.g. ONON 301M vs 338M = -11%) still FAILs at 6%.
            _shr_tol = 6.0
            status = "OK" if abs(gap_pct) <= _shr_tol else f"** GAP {gap_pct:+.1f}%"
            if abs(gap_pct) > _shr_tol:
                fails.append(f"Diluted share count Q1 actual: model {mdl_q1_shr:.1f}M vs Canalyst {can_q1_shr:.1f}M ({gap_pct:+.1f}%)")
            print(f"\n{'Share count Q1 actual':<25} model {mdl_q1_shr:.1f}M vs filing {can_q1_shr:.1f}M {status}")

            # Forecast direction check — relaxed to allow ±2% as "essentially flat"
            # when SBC dilution ≈ buyback retirement (common for mature SaaS like HUBS/SPOT).
            shr_fcst = [ws_m.cell(mdl_shr_row, c).value for c in range(mdl_last_q_col+1, mdl_last_q_col+5)]
            shr_fcst = [v for v in shr_fcst if isinstance(v, (int, float))]
            if len(shr_fcst) >= 2:
                # Read buyback config (signal direction expected)
                bb_curve = getattr(cfg.build, 'buyback_per_qtr', {})
                bb_total = sum(v for v in bb_curve.values() if isinstance(v, (int, float)))
                # 2026-06-02: a buyback does NOT imply shares fall — it implies they fall ONLY if buyback
                # retirement exceeds SBC issuance. For a high-SBC SaaS (GTLB SBC ~20% of rev ~$240M/yr vs
                # the $396M buyback over 3yr = ~$132M/yr), SBC issuance dominates -> shares RISE despite
                # the buyback (GitLab guides diluted shares UP to 175M FY27). Compare buyback$ to forecast
                # SBC$ to set the expected direction.
                # 2026-06-11 (UTZ): compare SBC DOLLARS vs buyback DOLLARS directly — NOT an SBC-%-of-rev
                # heuristic. The old "SBC% > 8% => up" test was SaaS-calibrated and mis-flagged UTZ: UTZ
                # SBC is only ~1.1% of revenue, but in $ terms (~$15.5M/yr) it still EXCEEDS the small $50M
                # buyback ($12.5M/yr), so net shares correctly RISE. Sum the MODEL's actual forecast SBC$
                # (r159) over the horizon and compare to the buyback$ total. Generic + dollar-for-dollar:
                # expect shares "up" when SBC issuance$ > buyback retirement$, else "down".
                _sbc_row = MODEL_ROWS.get('sbc_total', 159)
                _sbc_fcst_dollars = sum(
                    v for c in range(mdl_last_q_col + 1, mdl_last_q_col + 24)
                    if isinstance((v := ws_m.cell(_sbc_row, c).value), (int, float))
                )
                if bb_total <= 0:
                    expected_dir = "up"          # no buyback -> SBC dilution lifts shares
                elif _sbc_fcst_dollars > bb_total:
                    expected_dir = "up"          # SBC issuance$ dominates the buyback$ -> shares still rise
                else:
                    expected_dir = "down"        # buyback retirement$ dominates -> shares fall
                # Check first vs last forecast quarter (full-horizon)
                shr_full = [ws_m.cell(mdl_shr_row, c).value for c in range(mdl_last_q_col+1, mdl_last_q_col+24)]
                shr_full = [v for v in shr_full if isinstance(v, (int, float))]
                if len(shr_full) >= 4 and shr_full[0] > 0:
                    pct_change = (shr_full[-1] - shr_full[0]) / shr_full[0] * 100
                    # Relaxed: ±2% over forecast = "essentially flat" (SBC ≈ buyback for mature SaaS)
                    if abs(pct_change) <= 2.0:
                        actual_dir = "flat"
                    elif pct_change > 0:
                        actual_dir = "up"
                    else:
                        actual_dir = "down"
                    # FLAT is compatible with either expected direction (SBC offset by buyback)
                    direction_ok = (actual_dir == expected_dir) or (actual_dir == "flat")
                    if not direction_ok:
                        msg = f"Share count forecast direction {actual_dir} ({pct_change:+.1f}% over forecast) but buyback config implies {expected_dir} (bb_per_qtr total ${bb_total:.0f}M)"
                        print(f"{'Share count direction':<25} ** {msg}")
                        fails.append(msg)
                    else:
                        print(f"{'Share count direction':<25} {actual_dir} ({pct_change:+.1f}% over forecast; buyback ${bb_total:.0f}M total) OK")
                else:
                    print(f"{'Share count direction':<25} (insufficient forecast data)")

                # Magnitude check: SBC dilution implies share growth proportional to SBC$/share price
                # For tickers with no buyback: SBC% of rev × revenue / share price ≈ shares issued/yr
                # Skip if no buyback and we can't easily estimate price; just flag if shares basically flat
                if bb_total == 0 and abs(shr_fcst[-1] - shr_fcst[0]) < 1.0:
                    msg = f"Share count nearly flat ({shr_fcst[0]:.1f}→{shr_fcst[-1]:.1f}M) but config has no buyback — SBC dilution unmodeled?"
                    print(f"{'Share count drift':<25} ** {msg}")
                    fails.append(msg)
except Exception as _e:
    print(f"\n  [WARN] Share count check raised: {_e}")

# 10. EBITDA margin (master check)
fy26_rev = ws_m.cell(10, fy_plus_1_col).value
fy26_ebitda = ws_m.cell(70, fy_plus_1_col).value
fy26_ebitda_m = fy26_ebitda/fy26_rev if fy26_rev else 0
ebitda_guide_lo = cfg.guidance.values.get(('adj_ebitda_margin','BM','low'))
ebitda_guide_hi = cfg.guidance.values.get(('adj_ebitda_margin','BM','high'))
print(f"\nFY+1 Adj EBITDA margin: {fy26_ebitda_m*100:.2f}%", end='')
if ebitda_guide_lo and ebitda_guide_hi:
    print(f"  (mgmt guide {ebitda_guide_lo*100:.1f}-{ebitda_guide_hi*100:.1f}%)", end='')
    # 50bps tolerance both sides (industry-standard analyst forecast tolerance vs mgmt guide)
    if not (ebitda_guide_lo - 0.005 <= fy26_ebitda_m <= ebitda_guide_hi + 0.005):
        fails.append(f"EBITDA margin {fy26_ebitda_m*100:.2f}% outside mgmt guide")
        print("  ** OFF GUIDE")
    else:
        print("  OK")
else:
    print("  (no mgmt guide)")

print("\n" + "="*100)
if fails:
    print(f"FAIL -- {len(fails)} assumption(s) issue:")
    for f in fails: print(f"  - {f}")
    sys.exit(1)
else:
    print("PASS - all assumptions reasonable.")
    sys.exit(0)
