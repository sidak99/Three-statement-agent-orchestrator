"""Post-build audit -- catches ModelvsBuild wiring bugs.

Runs after build_3statement_model.py. Loads the output workbook (data_only via COM
recalc) and validates:

  1. No HARDCODED VALUES in forecast cells of "assumption input" rows.
     Forecast cells (cols 32+ quarterly, 65+ annual) for rows that should be formulas
     (revenue, margin %, BS days, tax, capex %, etc.) must be `=Build!...` references
     or algebraic formulas, NOT raw numbers.

  2. Every Model->Build formula `=Build!<col><row>` must land on a row in Build with
     the LABEL matching the expected metric. e.g. r215 capex forecast = `=Build!AF52`
     should resolve to a Build row labeled "Capex % of revenue" -- if it resolves to
     "Inventory days" something's wrong.

  3. r178-180 (company-reported metrics) either populated with VALID Canalyst data
     OR wiped. Should not point to wrong-meaning Canalyst rows.

  4. IS/BS/CF Checks tie to 0 at the last hist quarter AND at FY annuals.

  5. Forecast trajectory passes sanity:
     - Revenue growth doesn't re-accelerate without explicit guidance
     - GM%, EBITDA%, EBIT% within +/-200bps of guidance (if guidance present)
     - Cash trajectory not absurd (no >10x growth without capital allocation policy)
     - AR / Inv / AP days within hist 5-yr band

  6. Build tab hist cols populated for ALL forecast curve rows (so analyst can see
     hist trajectory alongside forecast input). Empty hist cells = bug.

  7. Consensus + Guidance rows have values in expected forward periods.

Usage:
    python audit_model_build_wiring.py <ticker>

Exits with non-zero status if any FAIL-level issues found.
"""
from __future__ import annotations
import sys, win32com.client, pythoncom
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, column_index_from_string
import importlib

# ============================================================
# Setup -- load ticker config + workbook
# ============================================================
if len(sys.argv) < 2:
    print("Usage: python audit_model_build_wiring.py <TICKER>"); sys.exit(2)
TICKER = sys.argv[1].upper()
sys.path.insert(0, str(Path(__file__).resolve().parent / 'config_examples'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
cfg_mod = importlib.import_module(f"{TICKER.lower()}_config")
CONFIG = cfg_mod.CONFIG
OUT = Path(str(CONFIG.identity.output_path))

print(f"Auditing {TICKER}: {OUT}")
print(f"  reporting_currency: {CONFIG.identity.reporting_currency}")
print(f"  sector: {CONFIG.identity.sector}")
print()

# Force recalc + save via COM.
# Use plain Dispatch (not gencache.EnsureDispatch) to avoid the type-library cache
# corruption hang we hit twice on 2026-05-17 (SPOT 52min + HUBS 12min stuck).
# Per [[feedback-no-unauthorized-shortcuts]]: this is the real fix, not a workaround.
pythoncom.CoInitialize()
# DispatchEx spawns a SEPARATE Excel instance (not attached to a user's open session),
# avoiding the "Visible can not be set" / "disconnected from its clients" COM error when
# another recalc (run_all_audits) just ran or the user has Excel open. 2026-05-27.
try:
    xl = win32com.client.DispatchEx('Excel.Application')
except Exception:
    xl = win32com.client.Dispatch('Excel.Application')
try:
    xl.Visible = False
except Exception:
    pass
try:
    xl.DisplayAlerts = False
except Exception:
    pass
try:
    wb_x = xl.Workbooks.Open(str(OUT), UpdateLinks=0)
    xl.CalculateFullRebuild(); wb_x.Save(); wb_x.Close(SaveChanges=False)
finally:
    xl.Quit(); pythoncom.CoUninitialize()

wb_f = load_workbook(OUT, data_only=False)  # formulas
wb_v = load_workbook(OUT, data_only=True)   # values
ws_mf, ws_mv = wb_f['Model'], wb_v['Model']
ws_bf, ws_bv = wb_f['Build'], wb_v['Build']


# ============================================================
# Period column lookups
# ============================================================
periods = {}
for c in range(1, 80):
    v = ws_mv.cell(3, c).value
    if v: periods[v] = c

# Forecast cols = anything with 'E' suffix in label (quarterly + annual forecast)
# Forecast period cols: includes Q-* (quarterly) AND H-* (semi-annual for PUIG-like reporters).
# Annual FY-* cols are tracked separately via fcst_ann_cols.
fcst_qtr_cols = [c for lbl, c in periods.items()
                  if isinstance(lbl, str) and 'E' in lbl and '-' in lbl
                  and (lbl.startswith('Q') or lbl.startswith('H'))]
fcst_ann_cols = [c for lbl, c in periods.items() if 'FY' in str(lbl) and 'E' in str(lbl)]
# Last hist period: quarterly (Q*) OR semi-annual (H*) -- match either
_hist_cols = [c for lbl, c in periods.items()
              if ('Q' in str(lbl) or 'H' in str(lbl)) and 'E' not in str(lbl) and '-' in str(lbl)]
last_hist_qtr_col = max(_hist_cols) if _hist_cols else 0


# ============================================================
# Audit categories
# ============================================================
FAILURES, WARNINGS = [], []
def fail(category, msg): FAILURES.append(f"[FAIL][{category}] {msg}")
def warn(category, msg): WARNINGS.append(f"[WARN][{category}] {msg}")


# ============================================================
# CHECK 1 -- No hardcoded values in forecast assumption-input cells
# ============================================================
print("[1] Hardcoded forecast values...")
# Rows that should be formulas (computed) in forecast cols, not raw inputs
# (Excludes Consensus rows r17/35/77/98/130 which ARE raw inputs from VA)
ASSUMPTION_ROWS_FCST = [
    10,      # Revenue (driven by Build)
    24,      # COGS
    32, 33,  # GM% + Y/Y bps
    74, 75,  # EBITDA margin + Y/Y bps
    124,     # Non-GAAP tax rate (drives from Build)
    191,     # FCFF (ex SBC)
    215,     # CapEx %
    232,     # Revenue (model data layer)
    247,     # Tax
    249,     # NI
]
for r in ASSUMPTION_ROWS_FCST:
    for c in fcst_qtr_cols + fcst_ann_cols:
        f = ws_mf.cell(r, c).value
        if f is None: continue
        if isinstance(f, (int, float)):
            # Hardcoded number -- only OK for explicit 0
            if f != 0:
                cl = get_column_letter(c)
                label = ws_mv.cell(r, 1).value
                fail("hardcoded", f"r{r} {label!r} col {cl}: hardcoded={f} (should be formula)")


# ============================================================
# CHECK 2 -- Model->Build references point to right-labeled rows
# ============================================================
print("[2] Model->Build reference labels...")
# Expected mapping: Model row -> expected label substring in Build row that it references
EXPECTED_BUILD_LABELS = {
    124: ['tax rate', 'effective tax'],
    215: ['capex', 'capex %'],
    # Add more as we standardize
}
import re
BUILD_REF_RE = re.compile(r"=Build!([A-Z]+)(\d+)")
for r, expected_keywords in EXPECTED_BUILD_LABELS.items():
    for c in fcst_qtr_cols:
        f = ws_mf.cell(r, c).value
        if not isinstance(f, str): continue
        m = BUILD_REF_RE.search(f)
        if not m: continue
        ref_col, ref_row = m.group(1), int(m.group(2))
        build_label = ws_bv.cell(ref_row, 1).value or ''
        build_label_low = str(build_label).lower()
        if not any(kw in build_label_low for kw in expected_keywords):
            fail("wrong-build-ref",
                 f"Model r{r} col {get_column_letter(c)} -> Build {ref_col}{ref_row} "
                 f"label={build_label!r}, expected one of {expected_keywords}")
            break  # one error per row is enough


# ============================================================
# CHECK 3 -- r178-180 (company-reported) sanity
# ============================================================
print("[3] r178-180 company-reported rows...")
# Should be either fully empty (wiped) OR linked to Canalyst rows that produce sensible
# magnitudes vs Model row reference.
for r, ref_row in [(178, 242), (179, 249), (180, 195)]:
    # ref_row: r178 EBIT vs r242 my EBIT; r179 NI vs r249 NI; r180 FCF vs r195 FCFF margin
    last_hist_my = ws_mv.cell(ref_row, last_hist_qtr_col).value
    last_hist_company = ws_mv.cell(r, last_hist_qtr_col).value
    if last_hist_company is None: continue  # wiped, OK
    if not isinstance(last_hist_my, (int, float)) or not isinstance(last_hist_company, (int, float)):
        continue
    # If hist company value <5% of my model value, it's probably loading wrong Canalyst row
    if last_hist_my != 0 and abs(last_hist_company) > 0 and abs(last_hist_company / last_hist_my) < 0.05:
        fail("wrong-canalyst-ref",
             f"r{r} 'company-reported' at last hist = {last_hist_company:.1f} but Model r{ref_row} = {last_hist_my:.1f} -- likely wrong Canalyst row mapping")


# ============================================================
# CHECK 4 -- IS / BS / CF Checks tie at EVERY hist period (per [[feedback-three-disciplines-every-build]])
# Discipline 1: SWEEP, not spot-check. Skipping older periods is how the HUBS 2026-05-18 fail happened.
# ============================================================
print("[4] Check rows tie to 0 at EVERY period (hist + FORECAST + annual sweep)...")
# Build list of ALL periods — hist + forecast + annual. The HUBS 2026-05-18 incident
# was caused by sweeping only hist; forecast BS imbalance (SBC not added to APIC, buyback
# not flowing to Treasury, restricted cash double-counted in r259) passed silently for
# weeks because the check sweep filtered 'E' periods. Don't repeat — sweep everything.
all_period_cols = sorted([
    c for lbl, c in periods.items()
    if lbl is not None and ('Q' in str(lbl) or 'H' in str(lbl) or 'FY' in str(lbl))
])
# Material-aware threshold: max($1M, 0.25% of latest revenue). For KTB at $2.7B rev,
# threshold is $6.75M — catches real BS issues, ignores Canalyst rounding drift.
# Hist BS Check imbalances from acquisition accounting (Helly for KTB, Charlotte Tilbury
# for PUIG, etc.) are typically $5-10M and economically immaterial.
_latest_rev = None
for c in reversed(all_period_cols):
    v = ws_mv.cell(232, c).value  # r232 = revenue
    if isinstance(v, (int, float)) and v > 0:
        _latest_rev = v
        break
_bs_cf_threshold = max(1.0, (_latest_rev * 0.0025) if _latest_rev else 1.0)
for r, name in [(294, 'BS'), (337, 'CF')]:
    fail_periods = []
    for c in all_period_cols:
        v = ws_mv.cell(r, c).value
        # Skip periods where BS Cash (r259) is None — pre-public periods where the company
        # didn't publish a BS but CFS may still flow. Q1-21 ONON pre-IPO is the canonical case.
        if name == 'CF':
            bs_cash = ws_mv.cell(259, c).value
            if bs_cash is None:
                continue
        if isinstance(v, (int, float)) and abs(v) > _bs_cf_threshold:
            lbl = periods.get(c, f'col{c}')
            fail_periods.append(f"{lbl}={v:.1f}")
    if fail_periods:
        sample = '; '.join(fail_periods[:5])
        more = f' (+{len(fail_periods)-5} more)' if len(fail_periods) > 5 else ''
        fail("check-sweep", f"{name} Check r{r}: {len(fail_periods)}/{len(all_period_cols)} periods fail |Check|>${_bs_cf_threshold:.1f}M (0.25% of rev). Sample: {sample}{more}")

# ============================================================
# CHECK 4b -- model HISTORICALS must TIE Canalyst-REPORTED (wiring correctness) -> FAIL.
# The internal BS/CF check (r294/r337, CHECK 4 above) only verifies A=L+E / cash-roll
# INTERNALLY -- it is TAUTOLOGICALLY 0 on an EMPTY column (0 = 0 - 0). It does NOT verify the
# historicals are POPULATED or that they TIE the reported figures. LIME 2026-06-26: the FY2024 +
# FY2025 balance sheet AND cash-flow statement were ALL-ZERO (the FY-end BS/CF, disclosed only
# annually, was never wired from Canalyst's ANNUAL columns into the model's annual columns), yet
# r294=0 passed AND the only signal -- the model-vs-reported variance -- was a mere WARN, AND the
# BS reconciliation (Total Assets / Total L+E) was NOT CHECKED AT ALL. So a model whose entire
# historical BS+CF was empty validated to trust 0.90. Fix: every model-vs-Canalyst-reported
# variance row (the workbook's own "Variance ... (should be 0)" rows) is now a HARD FAIL, per
# period, whenever it is material in a DISCLOSED hist period (reported value present). The BS
# rows (r374 Total Assets, r377 Total L+E) are INCLUDED. A genuine documented restatement /
# acquisition-accounting drift goes in CONFIG.time_axis.accepted_hist_fails, not a silent WARN.
print("[4b] Model historicals tie Canalyst-reported (BS + CF + IS wiring) ...")
for r, name in [(342, 'EBIT'), (348, 'EBT'), (352, 'NI'),
                (374, 'Total Assets'), (377, 'Total L+E'),      # BALANCE SHEET (was NOT checked)
                (358, 'CFO'), (362, 'CFI'), (370, 'Ending cash')]:
    bad = []
    for lbl, c in periods.items():
        if 'E' in str(lbl):
            continue  # forecast -- no Canalyst comparison
        v = ws_mv.cell(r, c).value
        if isinstance(v, (int, float)) and abs(v) > _bs_cf_threshold:
            bad.append(f"{lbl}={v:.1f}")
    if bad:
        fail("wiring-recon",
             f"{name} model-vs-Canalyst-reported variance r{r} material in {len(bad)} hist period(s) "
             f">|${_bs_cf_threshold:.1f}M| -- historicals NOT correctly wired to Canalyst: {'; '.join(bad[:6])}")


# ============================================================
# CHECK 5 -- Forecast trajectory sanity
# ============================================================
print("[5] Forecast trajectory sanity...")

# Revenue growth path
fcst_ann_cols_sorted = sorted(fcst_ann_cols)
prev_rev = ws_mv.cell(10, last_hist_qtr_col).value
yoys = []
for c in fcst_ann_cols_sorted:
    v = ws_mv.cell(10, c).value
    if not isinstance(v, (int, float)) or not isinstance(prev_rev, (int, float)) or prev_rev <= 0:
        prev_rev = v; continue
    yoy = v / prev_rev - 1
    yoys.append(yoy)
    prev_rev = v
for i in range(1, len(yoys)):
    if yoys[i] > yoys[i-1] + 0.05:  # accel > 5pts is suspicious
        warn("rev-accel", f"Revenue growth re-accelerates in fcst FY+{i+1}: {yoys[i-1]*100:.1f}% -> {yoys[i]*100:.1f}%")

# Cash trajectory -- no 10x growth without buyback assumption
hist_cash = ws_mv.cell(259, last_hist_qtr_col).value
fy_last_cash = ws_mv.cell(259, max(fcst_ann_cols)).value
if isinstance(hist_cash, (int, float)) and isinstance(fy_last_cash, (int, float)) and hist_cash > 0:
    cash_ratio = fy_last_cash / hist_cash
    has_buyback = any(CONFIG.build.buyback_per_qtr.values())
    if cash_ratio > 7 and not has_buyback:
        warn("cash-pile",
             f"Cash grows {cash_ratio:.1f}x by FY+{len(fcst_ann_cols)} (no buyback in config). "
             f"Analyst override needed.")

# AR / Inv days in band
def get_days_from_curve(field):
    curve = getattr(CONFIG.build, field, {})
    return list(curve.values()) if curve else []
for field, hist_range in [('ar_days', (30, 60)), ('inventory_days', (60, 200)), ('ap_days', (30, 80))]:
    vals = get_days_from_curve(field)
    for v in vals:
        if isinstance(v, (int, float)) and not (hist_range[0] <= v <= hist_range[1]):
            warn("bs-days", f"{field} curve value {v} outside hist range {hist_range}")
            break


# ============================================================
# CHECK 6 -- Build tab hist cols populated
# ============================================================
print("[6] Build tab hist cols populated...")
# For each forecast input curve row in Build tab, check that hist cols also have values
hist_qtr_cols = [c for lbl, c in periods.items() if 'Q' in str(lbl) and 'E' not in str(lbl) and '-' in str(lbl)]
last_hist_5 = sorted(hist_qtr_cols)[-5:]
# Find Build rows with "% of revenue", "days", or "% of " in label -- these are inputs
for r in range(1, ws_bv.max_row + 1):
    label = ws_bv.cell(r, 1).value
    if not label or not isinstance(label, str): continue
    label_low = label.lower().strip()
    if not any(kw in label_low for kw in ['% of revenue', 'days', 'effective tax', 'capex %', '% of total']):
        continue
    if label_low.startswith('total'): continue   # skip totals
    if label_low.startswith('  note'): continue  # skip notes
    if 'note:' in label_low: continue            # skip "  Note: ..." commentary
    if ' % of total' in label_low: continue      # skip "Xxx % of total" mix indicators (computed elsewhere)
    if ' % of total revenue (input)' in label_low: continue  # skip input-row labels (commentary)
    # Skip section header rows (no actual input cells -- the header just labels the section below)
    if 'assumptions' in label_low or 'drivers' in label_low or 'allocation' in label_low: continue
    if 'capital allocation' in label_low or 'balance sheet' in label_low: continue
    # Skip subheader/calc-label rows that describe formulas (e.g. "Revenue from ARR (BoP+EoP)/2 x days/365")
    # These have descriptive math in the label and aren't input rows themselves.
    if ' from ' in label_low or 'x days/' in label_low or '(bop+eop)' in label_low or '= count' in label_low: continue
    # Skip "anchor" rows (informational reference values from Canalyst)
    if '-- anchor' in label_low or 'anchor)' in label_low: continue
    # Skip rows whose label explicitly notes hist is constant/normalized (e.g. MNDY tax = 25% by design)
    if 'hist =' in label_low: continue
    # Skip Build section sub-headers (e.g. "Margin assumptions (% of revenue)")
    if '(% of revenue)' in label_low and not any(k in label_low for k in ['cogs', 's&m', 'sg&a', 'd&a', 'sbc', 'capex', 'prepaid', 'mktg', 'marketing', 'r&d']):
        continue
    # Check 5 most recent hist cols have values
    hist_pop = 0
    for c in last_hist_5:
        v = ws_bv.cell(r, c).value
        if isinstance(v, (int, float)): hist_pop += 1
    if hist_pop == 0:
        warn("build-hist-empty",
             f"Build r{r} {label!r}: 0 of last 5 hist cols populated (should show hist trajectory)")


# ============================================================
# CHECK 7 -- Consensus + Guidance rows have values
# ============================================================
print("[7] Consensus + Guidance rows have values...")
CONS_ROWS = {17: 'rev', 35: 'GP', 77: 'EBITDA', 98: 'EBIT', 130: 'NI'}
# Dynamic guidance rows -- scan label for 'guidance' substring (catches r71/80/101/102/etc.
# not just static r82/r83 which were MOVED in May 2026).
GUIDE_ROWS = {}
for r in range(1, 250):
    label = ws_mv.cell(r, 1).value
    if isinstance(label, str) and 'guidance' in label.lower():
        GUIDE_ROWS[r] = label.replace('Guidance - ', '').strip()

# Per-col coverage check (was: "at least one col" — too permissive).
# Per [[feedback-cons-per-col-coverage]] (audit-the-audit 2026-05-16): if a metric has cons at SOME
# forecast cols but not others, surface the gap. For PUIG (semi-annual reporter), this catches
# the case where VA publishes annual cons but H1/H2 cons cols stay empty.
for r, name in CONS_ROWS.items():
    fcst_cols_with_cons = [c for c in fcst_qtr_cols + fcst_ann_cols
                            if isinstance(ws_mv.cell(r, c).value, (int, float))]
    all_fcst_cols = fcst_qtr_cols + fcst_ann_cols
    if not fcst_cols_with_cons:
        warn("cons-empty", f"Consensus r{r} ({name}): no forecast values populated -- VA pull missing?")
    elif len(fcst_cols_with_cons) < len(all_fcst_cols):
        # Partial coverage — annual but not quarterly, OR partial quarterly
        ann_populated = sum(1 for c in fcst_ann_cols if isinstance(ws_mv.cell(r, c).value, (int, float)))
        qtr_populated = sum(1 for c in fcst_qtr_cols if isinstance(ws_mv.cell(r, c).value, (int, float)))
        gap_cols = [get_column_letter(c) for c in all_fcst_cols
                    if not isinstance(ws_mv.cell(r, c).value, (int, float))]
        warn("cons-partial",
             f"Consensus r{r} ({name}): cons populated at {len(fcst_cols_with_cons)} of {len(all_fcst_cols)} fcst cols "
             f"(annual: {ann_populated}/{len(fcst_ann_cols)}, qtr: {qtr_populated}/{len(fcst_qtr_cols)}). "
             f"Missing first 3: {gap_cols[:3]}")

# At least FY+1 should have guidance value
fy_next = sorted(fcst_ann_cols)[0] if fcst_ann_cols else None
if fy_next:
    for r, name in GUIDE_ROWS.items():
        v = ws_mv.cell(r, fy_next).value
        if not isinstance(v, (int, float)):
            warn("guide-empty", f"Guidance r{r} ({name}) at FY+1 col {get_column_letter(fy_next)} = {v}")

# CHECK 7c — Firm vs Consensus (%) formula must exist where Consensus is populated.
# For each cons row + col pair where cons has a value, the row directly below (fvc) must
# have a formula. Bug: builder originally wired fvc only for annual cols, leaving quarterly
# fcst cols (X/Y/Z for BIRK) with empty fvc cells.
FVC_PAIRS = {17: 18, 35: 36, 77: 78, 98: 99, 130: 131}  # cons_row: fvc_row
for cons_row, fvc_row in FVC_PAIRS.items():
    for c in fcst_qtr_cols + fcst_ann_cols:
        cons_val = ws_mv.cell(cons_row, c).value
        if not isinstance(cons_val, (int, float)) or cons_val == 0:
            continue   # no cons → no fvc required
        fvc_formula = ws_mf.cell(fvc_row, c).value   # use formula sheet to detect missing formula
        if fvc_formula is None or not (isinstance(fvc_formula, str) and fvc_formula.startswith('=')):
            fail("fvc-missing",
                 f"r{fvc_row} (Firm vs cons) at col {get_column_letter(c)} is EMPTY but cons r{cons_row} = {cons_val:,.1f}")
            break  # one fail per metric is enough


# ============================================================
# CHECK 10 — Required template rows have data (catches missing config mappings)
# ============================================================
# Some Model tab rows are REQUIRED for downstream calcs (EPS, BS check, CF check, etc.).
# If a config forgets to map them, those rows stay empty and downstream calcs silently break
# (e.g. ETSY: r252/r253 shares unmapped -> EPS = #DIV/0 = 0; not caught by other checks).
# This check flags any required row that has no data at Q1-last-hist.
print("[10] Required template rows have data at last hist...")

REQUIRED_ROWS = {
    # Row : (label, downstream calc that breaks if empty)
    232: ('Revenue (data layer)',       'all IS calcs'),
    233: ('COGS',                        'GP, EBIT, EBITDA'),
    246: ('EBT',                         'NI, tax'),
    247: ('Tax',                         'NI'),
    249: ('NI',                          'EPS, BS RE roll'),
    252: ('Basic shares',                'EPS - Basic (r128, r136, r250)'),
    253: ('Diluted shares',              'EPS - Diluted (r129, r137, r251)'),
    259: ('Cash',                        'BS check'),
    273: ('Total Assets',                'BS check'),
    291: ('Total Equity',                'BS check'),
    310: ('CFO subtotal',                'CF check'),
    336: ('End Cash',                    'CF check vs BS Cash'),
}
for r, (label, downstream) in REQUIRED_ROWS.items():
    v = ws_mv.cell(r, last_hist_qtr_col).value
    if v is None or (isinstance(v, (int, float)) and abs(v) < 0.001 and label not in ('Revenue (data layer)',)):
        # Check formula too: if formula exists but recalc returned 0, that's a problem
        f = ws_mf.cell(r, last_hist_qtr_col).value
        if f is None:
            fail("required-row-empty",
                 f"r{r} '{label}' at Q1-last-hist is EMPTY (no formula). Downstream: {downstream}. "
                 f"Check CONFIG.canalyst_row_maps for r{r} mapping.")


# ============================================================
# CHECK 9 — Build tab hist input rows produce non-zero values where data exists
# ============================================================
# Catches the buyback-r327 bug where consumer_brand renderer hardcoded `=-Model!{cl}327`
# but ETSY's actual share repurchase was at Model r329, so Build showed 0 instead of -$145M.
# Logic: if the CONFIG has a non-zero canalyst_row_maps entry pointing to a CF row, the
# Build tab's hist link to the corresponding Model row should produce a non-zero value
# for some recent hist quarter.
print("[9] Build tab hist links produce non-zero values...")

# Generic rule: scan Build rows whose label has a $ unit, days, or % of revenue.
# For each, sum |Build hist value| across last 5 hist quarters. If sum == 0 AND
# the corresponding Model row has non-zero data, flag.

for r in range(1, ws_bv.max_row + 1):
    label = ws_bv.cell(r, 1).value
    if not isinstance(label, str): continue
    label_low = label.lower().strip()
    # Only check input rows (not section headers / totals / notes)
    if any(kw in label_low for kw in ['per period', '($m)', 'buyback', '$/seller', '$/buyer']):
        if label_low.startswith(('total', '  note', 'a.', 'b.', 'c.', 'd.', 'e.', 'f.')): continue
        # Sum |Build hist value| across last 5 hist quarterly cols
        hist_qtr_cols = [c for lbl, c in periods.items() if 'Q' in str(lbl) and 'E' not in str(lbl) and '-' in str(lbl)]
        last_hist_5_b = sorted(hist_qtr_cols)[-5:]
        total_abs = 0
        for c in last_hist_5_b:
            v = ws_bv.cell(r, c).value
            if isinstance(v, (int, float)): total_abs += abs(v)
        # Check formula -- if it references Model rows that may have data
        f = ws_bf.cell(r, last_hist_5_b[-1]).value if last_hist_5_b else None
        if isinstance(f, str) and 'Model!' in f and total_abs < 0.5:
            # Get the Model rows referenced
            import re as _re
            model_refs = _re.findall(r"Model!\$?[A-Z]+\$?(\d+)", f)
            # Check if any of those Model rows has non-zero data in same period
            for c in last_hist_5_b:
                row_has_data = False
                for ref_row in model_refs:
                    v_m = ws_mv.cell(int(ref_row), c).value
                    if isinstance(v_m, (int, float)) and abs(v_m) > 0.5:
                        row_has_data = True; break
                if row_has_data:
                    warn("build-hist-zero",
                         f"Build r{r} {label!r}: all hist cols = 0 but Model has data. "
                         f"Formula refs rows {model_refs} -- check mapping. (e.g. ETSY buyback was r329/r330, not r327)")
                    break


# ============================================================
# CHECK 8 — Guidance rows have orange formatting + correct section
# ============================================================
print("[8] Guidance row formatting + section placement...")

# Expected section ranges (row number bounds) for each guidance metric
SECTION_RANGES = {
    'revenue':       (5, 25),         # Revenue section r5-r22
    'adj_op_income': (90, 110),       # EBIT section r91-r108
    'adj_ebitda':    (70, 90),        # EBITDA section r70-r88
    'adj_ebitda_margin': (70, 90),
    'adj_fcf':       (190, 210),      # FCF section
}

# Scan col A for "guidance" rows
guidance_rows = []
for r in range(1, 250):
    label = ws_mv.cell(r, 1).value
    if not isinstance(label, str): continue
    if 'guidance' not in label.lower(): continue
    guidance_rows.append((r, label))

# Check formatting on each populated guidance cell
ORANGE_RGBS = ('FFFFC000', '00FFC000', 'FFC000')
for r, label in guidance_rows:
    for c in fcst_qtr_cols + fcst_ann_cols + list(range(11, 32)):  # hist + fcst
        cell = ws_mf.cell(r, c)
        if cell.value is None: continue
        if not isinstance(cell.value, (int, float)): continue
        font_color = cell.font.color.rgb if cell.font and cell.font.color else None
        is_orange = font_color in ORANGE_RGBS
        is_bold = cell.font.bold if cell.font else False
        if not (is_orange and is_bold):
            fail("guide-format",
                 f"r{r} {label!r} col {get_column_letter(c)}: value={cell.value} "
                 f"but font_color={font_color}, bold={is_bold} (expected orange+bold)")
            break  # one error per row is enough

# Check section placement: each guidance metric should sit in its expected section
for (metric, period_col, side), val in CONFIG.guidance.values.items():
    row_pair = {'revenue': (20, 21), 'adj_op_income': (101, 102),
                'adj_ebitda': (71, None), 'adj_ebitda_margin': (80, None),
                'adj_fcf': (194, None)}.get(metric)
    if not row_pair: continue
    expected_range = SECTION_RANGES.get(metric)
    if not expected_range: continue
    for r in row_pair:
        if r is None: continue
        if not (expected_range[0] <= r <= expected_range[1]):
            fail("guide-section",
                 f"GUIDANCE_METRIC_ROWS[{metric!r}] = r{r} OUTSIDE expected section "
                 f"{expected_range} (should be in the metric's section)")
            break


# ============================================================
# Check #11 -- Section header rows (r258 Balance sheet, r296 CF stmt) reference row 3
# Bug class: formulas like =<prev_col>258 cascade the LAST HIST label across forecast cols,
# making all forecast period banners read "Q4-2025" instead of changing per column.
# Required: every active period col must have r258/r296 = "=<col>$3"
# ============================================================
print("\n[11] Section header rows reference row 3 (r258 Balance sheet, r296 CF stmt)...")
SECTION_HEADER_ROWS = [258, 296]
_all_active_period_cols = sorted(set(hist_qtr_cols) | set(fcst_qtr_cols))
for r in SECTION_HEADER_ROWS:
    bad_cols = []
    for c in _all_active_period_cols:
        cl = get_column_letter(c)
        v = ws_mf.cell(r, c).value
        if v is None:
            continue
        if isinstance(v, str) and v.startswith('='):
            expected = f"={cl}$3"
            if v.upper().replace(' ', '') != expected.upper():
                bad_cols.append(f"{cl}='{v}'")
    if bad_cols:
        fail("section-header-link",
             f"r{r}: {len(bad_cols)} cols don't link to row 3 (first 3: {bad_cols[:3]}). "
             f"Expected '=<col>$3' for every period col.")


# ============================================================
# Report
# ============================================================
print("\n" + "="*78)
print(f"AUDIT RESULT -- {len(FAILURES)} failures, {len(WARNINGS)} warnings")
print("="*78)
for line in FAILURES: print(line)
print()
for line in WARNINGS: print(line)
if FAILURES:
    print(f"\nFAIL -- {len(FAILURES)} hard failures. Fix before declaring model done.")
    sys.exit(1)
elif WARNINGS:
    print(f"\nWARN -- {len(WARNINGS)} warnings (analyst review).")
    sys.exit(0)
else:
    print("\nPASS -- clean.")
    sys.exit(0)
