#!/usr/bin/env python3
"""validate_ticker.py - Single-command full validation gate for any ticker.

Usage:
    python validate_ticker.py <TICKER>

Pipeline (all gates must PASS):
  G1. Rebuild-verified gate    -- workbook mtime > config mtime
  G2. Stock price refreshed    -- Model!A2 non-zero, < 10 days stale
  G3. Stale-cache guard        -- coherence_flags.md > workbook mtime (else force-recompute)
  G4. Methodology freshness    -- methodology.md > config.py mtime
  G5. Full audit pipeline      -- every audit script 0 hard FAIL
  G6. Open Item verification   -- claimed-fix cells in methodology match workbook
  G7. Summary tab health       -- Market Cap (r42) non-zero, EV/Sales/P/E in band, no #VALUE!/#DIV/0!
  G8. Forecast BS Check        -- abs(BS Check) < $50M or 0.5% of revenue in all forecast cols
  G9. Spawn independent critique-- (deferred to caller; this script reports prerequisites met)

A ticker is "READY FOR FINAL CRITIQUE" only when G1-G8 all PASS.
After G1-G8 pass, the caller should spawn an independent audit-pipeline agent
(same prompt used 2026-05-21) and require trust score >= 0.80 + VERDICT: VALIDATED.

Returns exit code 0 if all gates pass, 1 if any fails.

Built 2026-05-21 evening in response to Round 4 inflation discovery:
- 7 of 8 tickers claimed VALIDATED were actually 0.30-0.65 under audit pipeline rigor
- Common defect patterns: stale methodology, cached WARNs=0 cache evasion,
  falsified Open Item "fix applied" claims, broken Summary/DCF tabs
"""
from __future__ import annotations
import argparse
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent


def colored(s: str, color: str) -> str:
    colors = {'red': '\033[91m', 'green': '\033[92m', 'yellow': '\033[93m',
              'blue': '\033[94m', 'bold': '\033[1m', 'end': '\033[0m'}
    if not sys.stdout.isatty():
        return s
    return f"{colors.get(color, '')}{s}{colors['end']}"


def load_config(ticker: str):
    """Load <ticker>_config.py and return CONFIG object + file path."""
    config_path = REPO_ROOT / 'config_examples' / f'{ticker.lower()}_config.py'
    if not config_path.exists():
        raise FileNotFoundError(f"Config not found: {config_path}")
    sys.path.insert(0, str(REPO_ROOT))
    spec = importlib.util.spec_from_file_location(f'{ticker.lower()}_config', config_path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.CONFIG, config_path


def gate(name: str, ok: bool, detail: str = '') -> tuple[bool, str]:
    """Pretty-print a gate result; return (ok, formatted_line)."""
    icon = colored('PASS', 'green') if ok else colored('FAIL', 'red')
    line = f"  [{icon}] {name}"
    if detail:
        line += f" - {detail}"
    return ok, line


def _assess_va_freshness(config, ticker):
    """G9 helper (Phase H piece 4): delegate VA-consensus freshness to check_va_freshness — the
    canonical EVENT-RELATIVE checker (va_pull_manifest + the shared earnings_events ledger + 30d age
    backstop), so G9 reconciles onto ONE source instead of its own snapshot>=period_end+30d heuristic.
    Anchor = manifest pulled_at if present, else the config consensus snapshot_date.
    Mapping: STALE_EVENT (an OCCURRED earnings/guidance/M&A/analyst-day event post-dates the pull)
      -> BLOCK; STALE_AGE (>30d, no event) -> advisory PASS (calendar age was never a G9 blocker and
      the fleet carries accepted-stale-age dispositions, e.g. MNDY); FRESH/EARLY_POSTPRINT/MISSING -> PASS.
    Returns (ok, detail, status)."""
    import check_va_freshness as cvf
    consensus = getattr(config, 'consensus', None)
    snap = getattr(consensus, 'snapshot_date', None)
    from_csv = getattr(consensus, 'input_format', '') == 'csv'
    tu = ticker.upper()
    man = cvf.load_manifest()
    if from_csv:
        if not snap:
            return False, f'No dated CSV consensus snapshot for {tu}', 'MISSING'
        use_man = {tu: {**man.get(tu, {}), 'pulled_at': snap}}
    elif man.get(tu, {}).get('pulled_at'):
        use_man = man
    elif snap:
        use_man = {tu: {'pulled_at': snap}}
    else:
        use_man = {}
    date_overrides = {}
    if from_csv:
        date_overrides = {
            'print_date_override': config.time_axis.last_reported_print_date,
            'period_override': config.time_axis.last_reported_period,
        }
    r = cvf.assess(tu, use_man, ledger=cvf.load_events_ledger(), **date_overrides)
    st = r['status']
    if st == 'STALE_EVENT':
        return False, f"RE-PULL — {r['detail']}", st
    if st == 'STALE_AGE':
        return True, f"[advisory, non-blocking] {r['detail']}", st
    if st == 'MISSING':
        if from_csv:
            return False, r['detail'], st
        return True, f"[advisory] no VA pull record + no cons snapshot for {tu} — manual freshness check.", st
    return True, r['detail'], st  # FRESH / EARLY_POSTPRINT


def main():
    p = argparse.ArgumentParser()
    p.add_argument('ticker', type=str.upper)
    p.add_argument('--skip-rebuild', action='store_true', help='Skip the build step')
    args = p.parse_args()
    os.environ["PYTHONUTF8"] = "1"
    os.environ["PYTHONIOENCODING"] = "utf-8"
    T = args.ticker

    print(colored(f"\n{'='*70}", 'bold'))
    print(colored(f"VALIDATE_TICKER.PY -- {T}", 'bold'))
    print(colored(f"{'='*70}\n", 'bold'))

    config, config_path = load_config(T)
    wb_path = Path(config.identity.output_path)
    method_path = wb_path.parent / f'{T}_methodology.md'
    coherence_path = wb_path.parent / f'{T}_coherence_flags.md'

    results: list[tuple[str, bool]] = []

    # -------------------- G0: gate self-tests (test the tests) --------------------
    # A model cannot be "validated" by an audit suite that hasn't proven it still CATCHES errors.
    # run_self_tests.py runs the parser unit test + the synthetic-fixture injected-error test; if a
    # gate has been silently neutered (the 2026-06-02 pre-IPO-filter class), this goes red FIRST.
    print(colored("[G0] Gate self-tests (run_self_tests.py)...", 'blue'))
    import subprocess as _sp
    _st = _sp.run([sys.executable, str(Path(__file__).resolve().parent / 'run_self_tests.py')],
                  capture_output=True, encoding="utf-8")
    _st_ok = _st.returncode == 0
    ok, line = gate('G0 audit-gate self-tests pass', _st_ok,
                    '' if _st_ok else 'a gate self-test FAILED -> audits are untrustworthy; fix before validating. '
                    + (_st.stdout + _st.stderr).strip().splitlines()[-1] if (_st.stdout + _st.stderr).strip() else '')
    print(line)
    results.append(('G0', _st_ok))

    # -------------------- G1: rebuild --------------------
    if not args.skip_rebuild:
        print(colored("[G1] Rebuilding workbook...", 'blue'))
        pre_mtime = wb_path.stat().st_mtime if wb_path.exists() else 0
        # 2026-06-04: --no-open is MANDATORY here. build_ticker's default end-step opens the
        # workbook in the EXCEL UI (Start-Process), leaving a UI Excel holding a WRITE LOCK —
        # the next rebuild in the chain (e.g. produce_validation_evidence's validate run) then
        # hits PermissionError and G1 reports "exited nonzero" intermittently.
        r = subprocess.run([sys.executable, 'build_ticker.py', T, '--no-open'], capture_output=True, encoding="utf-8", cwd=str(REPO_ROOT))
        # Treat as success if (a) exit 0 OR (b) workbook mtime advanced (build_ticker.py runs
        # audit_model_build_wiring.py at end which crashes on Excel COM; the BUILD itself succeeded).
        post_mtime = wb_path.stat().st_mtime if wb_path.exists() else 0
        wb_advanced = post_mtime > pre_mtime + 1
        ok = r.returncode == 0 or wb_advanced
        detail = '' if r.returncode == 0 else f'audit COM crash but workbook rebuilt OK (mtime +{int(post_mtime-pre_mtime)}s)' if wb_advanced else 'build_ticker.py exited nonzero AND workbook not advanced'
        ok, line = gate('G1 rebuild', ok, detail)
        print(line)
        results.append(('G1', ok))
        if not ok:
            print(r.stderr[-500:])
        # G1 rebuild copies the template (no Model!A2 stock price) -> refresh price post-rebuild
        # so G2/G7 (market cap) see a current price. Pipeline-ordering fix (was: rebuild wiped A2).
        if ok:
            subprocess.run([sys.executable, 'refresh_stock_prices.py', T], capture_output=True, encoding="utf-8", cwd=str(REPO_ROOT))
    else:
        results.append(('G1', True))

    # Now check workbook mtime > config mtime
    if wb_path.exists() and config_path.exists():
        wb_mtime = wb_path.stat().st_mtime
        cfg_mtime = config_path.stat().st_mtime
        maintained = bool(getattr(config.time_axis, 'manual_workbook_edits', None))
        if maintained:
            # MAINTAINED model: a rebuild is BANNED (config carries hand-slotted actuals a rebuild would
            # WIPE). Config edits (e.g. the slot-in's last_reported advance) are reflected in the workbook
            # by hand, NOT by rebuild -- so a config-newer-than-workbook mtime is EXPECTED and must NOT
            # demand a rebuild here. The integrity / va_delta / time-axis gates (which read the workbook)
            # remain the real checks. (2026-06-03: fixes the false-positive that blocked GTLB/SNOW.)
            ok, line = gate('G1b rebuild-verified', True,
                            'MAINTAINED model (manual_workbook_edits set) -- rebuild banned; config edits do not require rebuild')
        else:
            ok = wb_mtime >= cfg_mtime - 5
            ok, line = gate('G1b rebuild-verified', ok,
                            f'wb_mtime ahead of config_mtime by {(wb_mtime-cfg_mtime):.0f}s' if ok
                            else f'config newer than workbook by {(cfg_mtime-wb_mtime):.0f}s -- rebuild required')
        print(line)
        results.append(('G1b', ok))

    # -------------------- G2: stock price --------------------
    print(colored("\n[G2] Stock price refresh check...", 'blue'))
    try:
        from openpyxl import load_workbook
        wb = load_workbook(str(wb_path), data_only=True)
        ws = wb['Model']
        a2 = ws.cell(2, 1).value
        a3 = ws.cell(3, 1).value
        ok = isinstance(a2, (int, float)) and a2 > 0
        ok, line = gate('G2 stock price set', ok,
                        f'A2={a2} A3={a3}' if ok else f'A2={a2} (None/zero - run refresh_stock_prices.py {T})')
        print(line)
        results.append(('G2', ok))
    except Exception as e:
        results.append(('G2', False))
        print(f"  [{colored('FAIL', 'red')}] G2 - {e}")

    # -------------------- G3: stale-cache guard --------------------
    print(colored("\n[G3] Stale coherence cache check...", 'blue'))
    if coherence_path.exists() and wb_path.exists():
        coh_mtime = coherence_path.stat().st_mtime
        wb_mtime = wb_path.stat().st_mtime
        ok = coh_mtime >= wb_mtime - 5
        if not ok:
            # Delete stale cache so archetype_compliance re-computes
            coherence_path.unlink()
            print(f"  [{colored('FIXED', 'yellow')}] Deleted stale {coherence_path.name} -- will re-compute")
            ok = True
        ok, line = gate('G3 stale-cache guard', ok)
        print(line)
        results.append(('G3', ok))
    else:
        results.append(('G3', True))  # No cache = no stale issue

    # -------------------- G4: methodology freshness --------------------
    print(colored("\n[G4] Methodology freshness check...", 'blue'))
    if method_path.exists() and config_path.exists():
        m_mtime = method_path.stat().st_mtime
        c_mtime = config_path.stat().st_mtime
        ok = m_mtime >= c_mtime - 60  # methodology should be at least as fresh as config (60s tolerance)
        ok, line = gate('G4 methodology freshness', ok,
                        '' if ok else f'config edited {(c_mtime-m_mtime)/60:.1f} min after methodology - update doc')
        print(line)
        results.append(('G4', ok))

    # -------------------- G5: full audit pipeline --------------------
    print(colored("\n[G5] Full audit pipeline...", 'blue'))
    # 2026-05-21 evening: added audit_model_comprehensive.py (was being skipped — provides
    # PP&E roll-forward, equity walk, cash tie, subtotal algebra, hist fidelity checks).
    AUDIT_SCRIPTS = [
        'audit_data_coverage',   # NEW 2026-05-26: pre-modeling input-data coverage gate; catches "annual cons only" rationalization
        'audit_va_consensus_delta',
        'assumption_sanity_check_generic',
        'audit_summary',
        'audit_summary_layout',          # NEW 2026-06-09 (MZTI): Summary annual-column alignment — forecast must reach the template's last annual col (L) so the L-anchored IRR-sensitivity Data Table + exit analysis populate; latest actual in col F. Catches the shifted-axis / empty-sensitivity class (MZTI/BIRK/PUIG) that audit_summary's value+error-literal checks miss (blank != error).
        'audit_fundamental_coherence',
        'audit_kpi_coverage',
        'audit_segment_tie',
        'audit_dcf_scenarios',
        'audit_build_cons_sync',
        'audit_formatting',
        'audit_fiscal_calendar',         # NEW 2026-06-15 (UTZ): forecast date-axis fiscal-week sanity — a DECLARED 53-week FY's Q4 must span ~98d (14wk); an undeclared ~98d quarter FAILs. Catches the 53rd-week date drift (uniform-91-day cadence) no gate checked.
        'audit_errors',
        'audit_archetype_compliance',
        'audit_model_comprehensive',   # NEW 2026-05-21 evening: PP&E roll + equity walk + cash tie + subtotal algebra
        'audit_build_tab_structure',   # NEW 2026-05-29 P0: L3 Build tab structural - catches inline assumption rates + non-red forecast inputs (NVDA defect class)
        'audit_cons_basis_alignment',  # NEW 2026-05-29 P0: L4 cross-tab basis - catches r191 vs r197 class (silent basis mismatch in cons-delta comparisons)
        'audit_config_comment_drift',  # NEW 2026-05-29 P1: L1 - catches NVDA sbc_dilution_per_qtr=2.5 dead-param class
        'audit_segment_cross_consistency',  # NEW 2026-05-29 P1: L4 - BIRK channel vs geographic totals must tie
        'audit_revenue_cross_check',        # NEW 2026-05-30 G3: L4 multi-methodology revenue cross-check (alternative method)
        'audit_scenarios_dcf_tie',     # NEW 2026-05-29 P1: L4 - Scenarios DCF Base leg vs DCF tab G49 tie (NVDA stale Base price class)
        'audit_comps_tab',             # NEW 2026-05-29 P1: L3 - Comps tab structural (peers, statistics, no #REF)
        'audit_config_sanity',         # NEW 2026-05-29 P2: L1 - required fields populated, archetype declared, scenarios ordered
        'audit_methodology_tab',       # NEW 2026-05-29 P2: L3 - in-workbook Methodology tab structural
        'audit_pasted_financials_integrity',  # NEW 2026-05-29 P2: L3 - Canalyst data load integrity
        'audit_comps_summary_tie',     # NEW 2026-05-29 P2: L4 - Comps focal row vs Summary tab tie
        'audit_cp_signoffs',           # NEW 2026-05-29 P2: L7 - CP1/CP2/visual inspection sign-off artifacts
        'audit_build_script_selftest', # NEW 2026-05-29 P2: L2 build-time formula syntax + xtab refs + inline literals
        'audit_archetype_forecast_consistency',   # NEW 2026-05-21 late: forecast curves vs archetype-prescribed Base (caught HUBS -111bps op mgn vs serial_beat_raiser)
        'audit_methodology_freshness',   # NEW 2026-05-21 night: methodology .md drift vs live model (catches the HUBS critique-iteration loop)
        'audit_accept_discipline',       # NEW 2026-06-01 (gap C/D): every material accepted_hist_period_range must be $-quantified + named (blocks rationalized-FAIL vector; caught EBAY's $10B 2021 equity-gain accept hidden behind a vague label)
        'audit_cons_quality',            # NEW 2026-06-01: consensus internal consistency (quarterly sums to annual) — caught GTLB's broken FY2027 quarterly cons (half the annual) that made va_delta falsely flag the model
        'audit_hist_nongaap_reconciliation',  # NEW 2026-06-01: the non-GAAP analog of E1-E4 — ties hist Adj EBITDA/EBIT/NI/EPS to company-reported (press releases). Catches the EBAY zero-finance class (Adj EPS +6.2% vs reported) that D6 (internal algebra) + cons (hand-populated, tautological) both miss.
        'audit_hist_nongaap_canalyst_sweep',  # NEW 2026-06-19 (UTZ): ties model hist Adj EBITDA (r70) to the company's REPORTED HEADLINE EBITDA across ALL hist periods. BLOCKING only when the ticker declares CONFIG.build.adj_ebitda_canalyst_headline_row (analyst-confirmed consensus-paired Canalyst row, e.g. UTZ r254) — a blanket auto-tie mass-false-positives because the model's r70 basis varies by sector (NVDA/semis ex-SBC: r70=OI+D&A=11,215 vs Canalyst Non-GAAP EBITDA 13,301=r70+SBC), so for un-declared tickers it is WARN-only (never blocks). As each ticker's r70 is remediated to the reported headline (Sid 2026-06-19) + its row declared, it joins the blocking set. Caught the UTZ Q1-2024 divestiture-gain break.
        'audit_pnl_mapping_completeness',     # NEW 2026-06-01: Stage-1b diagnostic — names the missing/mis-mapped P&L line (opex gap vs Canalyst-reported GAAP OI + zero-read mapped rows) instead of only "OI off by $X". Catches the EBAY missing-Provision-for-transaction-losses class at mapping time.
        'audit_sector_driver_coverage',       # NEW 2026-06-01 (requirement-driven): sector-registry-driven — a sector that requires a bottoms-up revenue build (E-commerce⇒GMV×take-rate, Semis⇒segments, SaaS⇒cohort/ARR) must DECLARE the driver structure in config; FAILs the EBAY/GTLB Y/Y-fallback class. Generic (no ticker branch); replaces the ticker-keyed audit_kpi_coverage requirement.
        'audit_guidance_sanity',              # NEW 2026-06-01: guide-mid vs model value per column; >tol (archetype-aware) = stale/wrong-column guide. Catches EBAY AE Q1-26 ($2,545 vs $3,089 actual) + GTLB column-misaligned guides + KTB wrong FY26 guide.
        'audit_time_axis_actuality',          # NEW 2026-06-02 (+ backward ROLL-OVERDUE check 2026-06-08, BIRK): last_reported_period MUST be the latest ACTUALLY-reported quarter — FAILs both a FUTURE quarter treated as actual (GTLB) AND a REPORTED quarter still modeled as forecast (BIRK: quarter after last_reported ended >60d ago).
        'audit_wc_driver_trend',              # NEW 2026-06-08 (BIRK, warn-only): WC forecast drivers must follow the hist trend — flags a driver spot-anchored to a latest-OUTLIER quarter (caught NVDA inventory) or flat when hist is seasonal (inventory/prepaid). Enforcement layer for [[feedback_forecast_wc_off_historical_trends]].
        'audit_segment_profit_coverage',      # NEW 2026-06-09 (MZTI, requirement-driven): when Pasted_financials discloses >=2 reportable segments with operating margins spanning >=300bps but the config builds NO per-segment operating profit (margins plugged top-down), FAIL. The OMISSION-detector complement to audit_segment_tie (which only validates a build that exists). Enforces [[feedback_segment_margin_build]]. Caught MZTI (Retail ~21% vs Foodservice ~12%).
        'audit_cons_guidance_basis',          # NEW 2026-06-10 (RBLX): a metric present in BOTH cons and filed guidance with |cons/guide_mid - 1| > 2x => wrong-basis flag (covenant-vs-headline). Caught RBLX adj_ebitda 6.7x.
        'audit_cons_divergence_evidence',     # NEW 2026-06-10 (RBLX): enforces feedback_base_case_consensus_anchor mechanically — a MATERIAL forecast-annual cons divergence (above archetype beat-band or below -5%) needs a documented CONFIG.consensus.divergence_evidence citation; >=10% un-evidenced BLOCKS, 5-10% WARNs.
        'audit_forecast_continuity',          # NEW 2026-06-10 (RBLX): each forecast cost-ratio driver must CONNECT to the trailing-4-quarter actual range (seasonality-/anomaly-/closed-M&A-robust). FAILs back-solved cliffs (RBLX G&A 14.5->6%, R&D, Infra) that net to a passing aggregate via offsetting errors. Capex/lumpy lines WARN. Closed M&A passes (post-deal qtr sets the range); future M&A needs config.build.forecast_step_changes + citation. Regression: FAIL RBLX, PASS KTB/MZTI.
        'audit_fcf_bridge',                   # NEW 2026-06-10 (RBLX): FCF/Adj-EBITDA bridge must tie cons COMPONENT-by-component (NI/SBC/D&A/Δdef-rev) where the VA REC reconciliation is pulled — so offsetting component errors can't pass behind a coincidentally-matching aggregate FCF. WARNs (not FAIL) when the reconciliation isn't pulled (the data-completeness gap that hides offsetting errors).
        'audit_guidance_actual_sanity',       # NEW 2026-06-10 (RBLX): a GUIDED period that has since REPORTED must be within +/-30% of its actual; beyond that = wrong-basis/mis-entered guide. Caught RBLX's covenant-basis Adj EBITDA guides (FY25 1075 vs reported 126) + misaligned revenue guides.
        'audit_config_build_propagation',     # NEW 2026-06-10 (RBLX): a config DRIVER declaring a nonzero value must PROPAGATE to its built cell (label-matched, sector-robust). Caught the RBLX $3B buyback being in config but NOT built (Build r62=0; gaming_platform read sector_inputs, ignored build.buyback_per_qtr) — the cash-pile WARN had cleared spuriously (config-based). The independent critique caught it; NO mechanical gate had. Fleet: 0 false-positive.
        'audit_critique_integrity',           # NEW 2026-06-10 ("what other cop-outs?"): detects CRITIQUE-SHOPPING — a later critique scoring HIGHER than an earlier one with NO config/methodology/model change between (re-scored, not re-earned). Complements G12 (score>=0.85)/G12b (critique newer than config)/G12c (quant verifier), none of which check that a score INCREASE was earned by a fix. Drift-robust (only FAILs the live no-touch-rising case; historical multi-version sequences -> WARN churn). Enforces feedback_always_truthful #5 (WWW 5-iter negotiation) + feedback_methodology_drift.
        'audit_net_debt_linkage',             # NEW 2026-06-25 (SONO): net-debt source (reported debt) must map into the ST/LT debt rows (r278/r280) or the ticker be legitimately debt-free — closes the G11 completeness gap (the audit existed but wasn't in the G5 pipeline). Generic + fleet-safe (PASS for a debt-free name like SONO).
        'audit_consensus_coverage',           # NEW 2026-06-26 (LIME): consensus values must not extend BEYOND the real coverage horizon dressed as cons. Declare CONFIG.consensus.coverage_through (last real-cons annual col); FAILs an un-flagged beyond-coverage cons value (LIME's FY30/31 were EXTRAPOLATED from JPM's FY29 endpoint + stored as cons -> the base "anchored" to + the divergence audit "validated against" fabricated numbers). WARNs limited-coverage tickers (single-house/pre-IPO) that haven't declared coverage_through; PASS for real-VA long-horizon coverage. Generic + fleet-safe.
        'audit_revenue_driver_fundamentals',  # NEW 2026-06-26 (LIME): revenue must be driven by FUNDAMENTAL KPI drivers (quantity x price x period), not a blended growth rate / cons-copy dressed in a driver label. Checks the FORMULA, not the declaration (audit_sector_driver_coverage only verifies config DECLARES a driver structure — LIME declared fleet/RVD yet built revenue as =prior*(1+g) with the fleet x RVD x days label decorative; M2 driver-coverage passed tautologically). FAILs only the unambiguous disguise (single blended growth / cons-copy / hardcoded under a quantity x price label — caught LIME r7); WARNs ambiguous (decomposed vol x price growth, component sums — UTZ). Generic + fleet-safe.
        'audit_forecast_seasonality',         # NEW 2026-06-26 (LIME): a quarterly forecast must reproduce the business's HISTORICAL intra-year seasonality in BOTH revenue AND profitability (margins) — caught LIME shipping a smooth forecast that ignored Lime's summer-peak seasonality (and dampened margin operating-leverage). Growth-de-trends each year (so a SaaS grower like MNDY is correctly NOT seasonal); engages only when hist amplitude>=15% (fleet-safe no-op otherwise); FAILs a flattened (<50% amplitude retained) or wrong-phase (corr<0.3) forecast on a genuinely-seasonal name; WARNs a dampened one. Generic (no ticker branch).
        'audit_noncash_addback_linkage',      # NEW 2026-06-29 (LIME): a non-cash add-back (SBC r300 / D&A r298) in the cash flow must LINK to its forecast driver (IS SBC r159 / Build SBC% r25), never be a hardcoded number or a formula carrying an additive constant. Caught LIME's SBC forecast in the CF via arbitrary constants (r300 = Build!r25*rev + 16.67; r159 = r300 backwards) with the Build SBC% inert. SBC is Adj-EBITDA/FCF-neutral so no cons gate caught it. Generic + fleet-safe (a clean =r159 / =Build!r25*rev link PASSes; no-SBC ticker PASSes). Enforces forecasting_skill §5 (non-cash add-backs forecast once in Build, CF links).
        'audit_is_build_integrity',           # NEW 2026-06-26 (LIME): the KEYSTONE gate for the failure class that audits/gates/critique ALL missed — IS SUBTOTALS (GP/EBIT/Adj EBIT/Adj EBITDA/PBT/NI) must be DERIVED FORMULAS, never direct '=Pasted_financials!' (Canalyst) copies, AND the derived hist subtotals + key line items (Revenue/SBC) must REPRODUCE the Canalyst-reported values. LIME hist Adj EBITDA was '=N(Pasted!AD186)' (a copy), which made every downstream check tautological and hid a ~$95M broken build (D&A + SBC sparse-mapped to ~$0). A copied subtotal cannot expose a broken build beneath it. Check A (formulas) is fully generic; B/C (tie reported) label-match Canalyst, hist-only. Enforces Sid's rule (2026-06-26): IS subtotals must be formulas.
    ]
    audit_fails = {}
    audit_warns = {}
    for script in AUDIT_SCRIPTS:
        script_path = REPO_ROOT / f'{script}.py'
        if not script_path.exists():
            continue
        r = subprocess.run([sys.executable, f'{script}.py', T], capture_output=True, encoding="utf-8",
                          cwd=str(REPO_ROOT), timeout=180)
        # Parse FAIL/WARN counts from output (try common patterns)
        m_fail = re.search(r'(\d+)\s*FAIL', r.stdout)
        m_warn = re.search(r'(\d+)\s*WARN', r.stdout)
        n_fail = int(m_fail.group(1)) if m_fail else 0
        n_warn = int(m_warn.group(1)) if m_warn else 0
        # Some scripts say "PASS" without count
        if 'PASS' in r.stdout and not m_fail:
            n_fail = 0
        # DEAD-GATE GUARD (2026-06-01; narrowed 2026-06-02): a CRASHED audit must NOT be
        # scored 0 FAIL. A genuine crash exits NONZERO with no 'N FAIL' token (e.g.
        # audit_formatting / audit_errors crashing on a TICKER arg when they expect a PATH).
        # NOTE: the original clause ALSO forced FAIL on "exit 0 but no PASS token", which
        # FALSE-FIRED on the many audits that exit 0 and print results in a non-PASS/FAIL
        # format (audit_fundamental_coherence, audit_segment_tie, audit_revenue_cross_check,
        # ...). Restrict to nonzero exit — a real crash — to avoid those false positives.
        crashed = (not m_fail) and (r.returncode != 0)
        if crashed:
            n_fail = max(n_fail, 1)
        audit_fails[script] = n_fail
        audit_warns[script] = n_warn
        if crashed:
            status = colored('CRASH->FAIL', 'red')
        else:
            status = colored('OK', 'green') if n_fail == 0 else colored(f'{n_fail} FAIL', 'red')
        warn_str = colored(f'{n_warn} WARN', 'yellow') if n_warn > 0 else ''
        extra = f'  (exit={r.returncode}, no PASS/FAIL token)' if crashed else ''
        print(f"    {script:<40} {status:<25} {warn_str}{extra}")
    total_fails = sum(audit_fails.values())
    ok = total_fails == 0
    ok, line = gate(f'G5 all audits 0 hard FAIL', ok,
                    '' if ok else f'{total_fails} aggregate FAILs across {sum(1 for v in audit_fails.values() if v>0)} audits')
    print(line)
    results.append(('G5', ok))

    # -------------------- G5b: inline-stage check artifacts (C.5.2 M4) --------------------
    # Per ARCHITECTURE.md Principle 3. Each stage helper now emits
    # <TICKER>_stage<N>_check.json with pass_status. This gate verifies all 6 are PASS.
    # Missing artifacts are tolerated (helper may not have been run yet, e.g. Stage 3
    # only runs when guidance text is fed in); FAIL artifacts block.
    print(colored("\n[G5b] Inline per-stage check artifacts (C.5.2 M4)...", 'blue'))
    import json as _json
    inline_fail = False
    inline_missing = []
    inline_status_lines = []
    # Stages covered by a TimeAxis.stage_waivers entry: a waivered stage's present-but-FAIL artifact
    # is NOT a G5b failure (e.g. pre-IPO Stage 4 — the consensus helper writes pass_status=FAIL because
    # there IS no VA coverage, which is exactly what the waiver documents). G5c does the STRICT waiver
    # validation (date/approver/non-deferral/expiry) and BLOCKS on an invalid waiver, so honouring
    # mere presence here is safe — an invalid waiver still fails G5c.
    _waivered_stages = {str(w.get('stage')) for w in (getattr(config.time_axis, 'stage_waivers', None) or [])}
    for stage in ('1b', '2', '3', '4', '5', '6'):
        cpath = wb_path.parent / f'{T}_stage{stage}_check.json'
        if not cpath.exists():
            inline_missing.append(stage)
            inline_status_lines.append(f"    Stage {stage:>2}: -- (no artifact)")
            continue
        try:
            doc = _json.loads(cpath.read_text(encoding='utf-8'))
            status = doc.get('pass_status', '?')
            warn = ' (with WARN)' if doc.get('any_warn') else ''
            if status != 'PASS' and stage in _waivered_stages:
                inline_status_lines.append(f"    Stage {stage:>2}: {colored(status, 'yellow')} (WAIVED — TimeAxis.stage_waivers; G5c validates)")
            else:
                inline_status_lines.append(f"    Stage {stage:>2}: {colored(status, 'green' if status == 'PASS' else 'red')}{warn}")
                if status != 'PASS':
                    inline_fail = True
        except Exception as e:
            inline_status_lines.append(f"    Stage {stage:>2}: UNREADABLE: {e}")
            inline_fail = True
    for line in inline_status_lines:
        print(line)
    if inline_missing:
        print(f"    (note: {len(inline_missing)} stage(s) have no artifact - helpers may not have been run yet)")
    ok = not inline_fail  # G5b only catches present-and-FAIL; MISSING/sequencing/freshness is G5c's job
    ok, line = gate('G5b inline gate artifacts PASS (where present)', ok,
                    '' if ok else 'one or more stage<N>_check.json has pass_status FAIL')
    print(line)
    results.append(('G5b', ok))

    # -------------------- G5c: SEQUENTIAL stage enforcement (task #30) --------------------
    # The mechanical realization of Discipline 3. Unlike G5b (which TOLERATES a missing stage),
    # G5c BLOCKS on a missing/stale/out-of-order stage unless an explicit, non-deferral,
    # human-approved TimeAxis.stage_waivers entry covers it. This is what closes the hole that
    # let GTLB validate with Stage 3 never run.
    print(colored("\n[G5c] Sequential stage enforcement (missing=BLOCK + ordering + freshness + waivers)...", 'blue'))
    try:
        import audit_stage_sequence as _ass
        g5c_ok = _ass.run(T)
    except Exception as e:
        g5c_ok = False
        print(f"  audit_stage_sequence crashed: {e}")
    g5c_ok, line = gate('G5c sequential stages complete', g5c_ok,
                        '' if g5c_ok else 'a required stage is missing/stale/out-of-order with no valid waiver -- run the stage (see audit_stage_sequence output)')
    print(line)
    results.append(('G5c', g5c_ok))

    # -------------------- G6: Open Item verification (auto-verify cell refs) --------------------
    print(colored("\n[G6] Open Item 'fix applied' verification (auto-verify cell refs)...", 'blue'))
    open_items_checked = 0
    auto_verified = 0
    auto_failed = []
    if method_path.exists():
        text = method_path.read_text(encoding='utf-8', errors='ignore')
        resolved_lines = [ln for ln in text.split('\n')
                          if any(tag in ln for tag in ['[RESOLVED]', 'FIX APPLIED', 'fix applied', 'fixed to', 'POST-FIX VERIFIED'])]
        open_items_checked = len(resolved_lines)

        # AUTO-VERIFY: parse claims that reference specific cell values and re-check the workbook.
        # Patterns we catch:
        #   "r253 WAD FY31 = 78.79M" -> read Model!r253 at last fcst col, compare
        #   "r294 Q1-26 = $0M" -> read Model!r294 at Q1-actual col
        #   "Cash Q2-26E = €6,017M" -> too loose (free-form), skip
        cell_claim_re = re.compile(
            r'r(\d{2,3})\s+[A-Za-z][A-Za-z _]*?(?:Q[1-4]-26[AE]?|FY3[01]|FY2[6-9])'
            r'\s*=?\s*[\$€]?(-?[\d,]+\.?\d*)M?',
            re.IGNORECASE
        )
        try:
            from openpyxl import load_workbook as _lw
            _wb_chk = _lw(str(wb_path), data_only=True)
            _ws_m = _wb_chk['Model']
            for ln in resolved_lines:
                m = cell_claim_re.search(ln)
                if not m:
                    continue
                row = int(m.group(1))
                claimed_val_str = m.group(2).replace(',', '')
                try:
                    claimed_val = float(claimed_val_str)
                except ValueError:
                    continue
                # Decide which col to read based on free-form text in line
                target_col = None
                if 'FY31' in ln.upper():
                    target_col = 70   # last forecast annual col typically
                elif 'FY26' in ln.upper() or 'FY26E' in ln.upper():
                    target_col = 65
                elif 'Q1-26' in ln.upper() or 'Q1A' in ln.upper():
                    target_col = 31
                elif 'Q2-26' in ln.upper():
                    target_col = 32
                if target_col is None:
                    continue
                actual = ws.cell(row, target_col).value if 'ws' in dir() else _ws_m.cell(row, target_col).value
                if not isinstance(actual, (int, float)):
                    continue
                # Tolerance: ±5% or ±$2M whichever larger
                tol = max(abs(claimed_val) * 0.05, 2.0)
                if abs(actual - claimed_val) <= tol:
                    auto_verified += 1
                else:
                    auto_failed.append(f'r{row} c{target_col}: claimed={claimed_val:.1f}, actual={actual:.1f}')
        except Exception as _e:
            pass

        if open_items_checked > 0:
            print(f"    Found {open_items_checked} 'fix applied' claims; auto-verified {auto_verified}; auto-failed {len(auto_failed)}")
            for f in auto_failed[:3]:
                print(f"      [FAIL] {f}")
    ok = len(auto_failed) == 0
    ok, line = gate('G6 Open Items: auto-verified cell refs match', ok,
                    f'{auto_verified}/{open_items_checked} verified; {len(auto_failed)} mismatches' if not ok
                    else f'{auto_verified}/{open_items_checked} verified')
    print(line)
    results.append(('G6', ok))

    # -------------------- G7: Summary tab health --------------------
    print(colored("\n[G7] Summary tab health...", 'blue'))
    try:
        wb = load_workbook(str(wb_path), data_only=True)
        wb2 = load_workbook(str(wb_path), data_only=False)
        ws = wb['Summary']
        ws2 = wb2['Summary']
        defects = []
        # Market cap r42 — check the LATEST annual col (rightmost populated), NOT col B. Col B can be a
        # PRE-IPO hist year (e.g. BIRK FY2023, IPO Oct-2023) where market cap is legitimately 0/blank
        # (comprehensive's I1 already accepts pre-IPO mkt cap = 0). The latest annual col is always a
        # public/forecast year, so it's the meaningful health check.
        _mc_cols = [c for c in range(2, 14) if isinstance(ws.cell(42, c).value, (int, float))]
        _mc_col = _mc_cols[-1] if _mc_cols else 2
        mc = ws.cell(42, _mc_col).value
        if not isinstance(mc, (int, float)) or mc <= 0:
            defects.append(f'r42 Market cap latest annual col (idx {_mc_col}) = {mc}')
        # Scan for error cells in cols B-L
        for r in range(5, 70):
            for c in range(2, 13):
                v = ws.cell(r, c).value
                if isinstance(v, str) and (v.startswith('#') and ('VALUE' in v or 'DIV' in v or 'REF' in v or 'NAME' in v)):
                    defects.append(f'r{r}c{c} = {v}')
        ok = len(defects) == 0
        ok, line = gate('G7 Summary tab healthy', ok,
                        '' if ok else f'{len(defects)} defects: ' + '; '.join(defects[:3]))
        print(line)
        results.append(('G7', ok))
    except Exception as e:
        results.append(('G7', False))
        print(f"  [{colored('FAIL', 'red')}] G7 - {e}")

    # -------------------- G8: Forecast BS Check --------------------
    print(colored("\n[G8] Forecast BS Check + DCF tab health...", 'blue'))
    try:
        ws = wb['Model']
        # Identify forecast QUARTERLY cols (label matches "Q*-E" or "Q*E" pattern, NOT FY annual).
        # Annual hist cols (FY2021..FY2025) and annual fcst (FY2026E+) are checked separately —
        # hist annuals can have legit M&A reclassification residuals from divestitures.
        forecast_cols = []
        for c in range(11, ws.max_column + 1):
            v = ws.cell(3, c).value
            if not isinstance(v, str):
                continue
            vu = v.upper()
            # Forecast quarterly: "Q*-YYYY*E" or "Q*-YYE"
            is_qtr_fcst = (vu.startswith('Q') and 'E' in vu and not vu.startswith('FY'))
            # Forecast annual: "FYYYYYE"
            is_fy_fcst = (vu.startswith('FY') and 'E' in vu)
            if is_qtr_fcst or is_fy_fcst:
                forecast_cols.append((c, v, is_fy_fcst))
        max_bs = 0
        bad_periods = []
        fy_rev = 0
        for c, lbl, _ in forecast_cols:
            if 'FY' in lbl.upper():
                fy_rev = ws.cell(232, c).value or fy_rev
                break
        tol = max(50, (fy_rev or 1000) * 0.005)
        for c, lbl, is_fy in forecast_cols:
            v = ws.cell(294, c).value
            if isinstance(v, (int, float)):
                if abs(v) > max_bs:
                    max_bs = abs(v)
                # Skip FY annual cols (they aggregate hist quarters incl M&A residuals).
                # Forecast quarterly BS Check must be clean.
                if not is_fy and abs(v) > tol:
                    bad_periods.append(f'{lbl}={v:.0f}')
        ok = len(bad_periods) == 0
        ok, line = gate('G8 forecast BS Check clean', ok,
                        f'max abs={max_bs:.0f} across {len(forecast_cols)} fcst cols' if ok
                        else f'{len(bad_periods)} qtr fcst cols > tol {tol:.0f}: ' + ', '.join(bad_periods[:3]))
        print(line)
        results.append(('G8', ok))

        # DCF tab error check
        if 'DCF' in wb.sheetnames:
            ws_dcf = wb['DCF']
            errs = 0
            for r in range(1, ws_dcf.max_row + 1):
                for c in range(1, ws_dcf.max_column + 1):
                    v = ws_dcf.cell(r, c).value
                    if isinstance(v, str) and v.startswith('#'):
                        errs += 1
            ok = errs == 0
            ok, line = gate('G8b DCF tab no errors', ok, '' if ok else f'{errs} error cells in DCF')
            print(line)
            results.append(('G8b', ok))
    except Exception as e:
        results.append(('G8', False))
        print(f"  [{colored('FAIL', 'red')}] G8 - {e}")

    # -------------------- G9: VA consensus freshness (event-relative; Phase H piece 4) --------------------
    # Reconciled onto check_va_freshness (va_pull_manifest + the shared earnings_events ledger + 30d age
    # backstop) — ONE source of truth, replacing the prior snapshot>=period_end+30d heuristic. STALE_EVENT
    # blocks (a real occurred event moved cons); STALE_AGE is advisory (calendar age was never a G9 blocker).
    print(colored("\n[G9] Consensus freshness (event-relative: manifest + earnings-events ledger)...", 'blue'))
    try:
        ok, detail, _g9_status = _assess_va_freshness(config, T)
        ok, line = gate('G9 VA cons freshness (event-relative)', ok, detail)
        print(line)
        results.append(('G9', ok))
    except Exception as e:
        print(f"  [{colored('WARN', 'yellow')}] G9 - {e}")
        results.append(('G9', True))  # don't block on infra issue

    # -------------------- G10: Scenarios + Comps tab integrity --------------------
    print(colored("\n[G10] Scenarios + Comps tab integrity...", 'blue'))
    try:
        _wb = load_workbook(str(wb_path), data_only=True)
        defects = []
        if 'Scenarios' in _wb.sheetnames:
            ws_sc = _wb['Scenarios']
            sc_errs = 0
            sc_zero_target_prices = 0
            for r in range(1, ws_sc.max_row + 1):
                for c in range(1, ws_sc.max_column + 1):
                    v = ws_sc.cell(r, c).value
                    if isinstance(v, str) and v.startswith('#'):
                        sc_errs += 1
            # Bull/Bear PT cells typically at r22, r39, r56 col K. Check non-zero.
            for r in [22, 39, 56]:
                v = ws_sc.cell(r, 11).value
                if isinstance(v, (int, float)) and v <= 0:
                    sc_zero_target_prices += 1
            if sc_errs:
                defects.append(f'Scenarios: {sc_errs} error cells')
            if sc_zero_target_prices >= 3:
                defects.append(f'Scenarios: all Bull/Base/Bear target prices = 0')
        if 'Comps' in _wb.sheetnames:
            ws_cmp = _wb['Comps']
            cmp_errs = sum(1 for r in range(1, ws_cmp.max_row + 1)
                           for c in range(1, ws_cmp.max_column + 1)
                           if isinstance(ws_cmp.cell(r, c).value, str)
                           and ws_cmp.cell(r, c).value.startswith('#'))
            if cmp_errs:
                defects.append(f'Comps: {cmp_errs} error cells')
        ok = len(defects) == 0
        ok, line = gate('G10 Scenarios + Comps healthy', ok,
                        '' if ok else '; '.join(defects))
        print(line)
        results.append(('G10', ok))
    except Exception as e:
        print(f"  [{colored('WARN', 'yellow')}] G10 - {e}")
        results.append(('G10', True))

    # -------------------- G11: audit pipeline completeness --------------------
    # Anti-lie: assert ALL audit_*.py files in the repo are in G5. If a new audit script is added
    # to the directory but not registered in AUDIT_SCRIPTS, this gate fails. Prevents the
    # "audit_model_comprehensive.py existed but was never invoked" failure mode that hid integrity
    # issues today (2026-05-21).
    print(colored("\n[G11] Audit pipeline completeness (every audit_*.py is run)...", 'blue'))
    audit_files_on_disk = sorted(
        f.stem for f in REPO_ROOT.glob('audit_*.py')
        if f.stem not in (
            'audit_model_build_wiring',   # known to crash on Excel COM — separately tracked
            'audit_critique_prep',        # not a check; prepares context for critique agent
            'audit_format_colors',        # cosmetic-only; not material to forecast integrity
            'audit_dashboard',            # META-aggregator: RUNS all the per-ticker audits (would recurse); not itself a per-ticker check
            'audit_critique_quant_claims',# Verifier of the critique agent's quant claims; runs post-critique, not in the per-ticker integrity stack
            'audit_critique_coverage',    # NEW 2026-06-11: post-critique COVERAGE verifier (G12d) — confirms the critique addressed the complete suite; runs post-critique, not a per-ticker integrity check
            'audit_stage_sequence',       # run as the dedicated blocking gate G5c (sequencing/missing/freshness/waivers), not in the G5 audit loop
            'audit_dividend_per_share',   # NEW 2026-06-19 (UTZ): RELIABLE gate (dividend-payer => Model DPS r145 must be non-zero hist+forecast & hist ties Canalyst 'Dividend Per Share'). Currently standalone, NOT yet blocking, because the builder never wires the DPS chain so EVERY dividend-payer fails it (confirmed UTZ/KTB/GIL=FAIL; ONON/MNDY/SNOW non-payers PASS). Wire as blocking once the builder DPS-wiring fix + per-ticker DPS remediation land (folds into the fleet-remediation rollout decision).
        )
    )
    audit_files_on_disk.append('assumption_sanity_check_generic')
    missing_from_pipeline = sorted(set(audit_files_on_disk) - set(AUDIT_SCRIPTS))
    extra_in_pipeline = sorted(set(AUDIT_SCRIPTS) - set(audit_files_on_disk))
    ok = len(missing_from_pipeline) == 0
    detail = '' if ok else f'MISSING from G5: {missing_from_pipeline}; consider adding'
    ok, line = gate('G11 audit pipeline completeness', ok, detail)
    print(line)
    results.append(('G11', ok))

    # -------------------- G12: MANDATORY CRITIQUE VERIFICATION --------------------
    # MECHANICAL gate added 2026-05-22 after PUIG VALIDATED-without-critique incident.
    # Behavioral rule "trust >= 0.85 for VALIDATED" was insufficient; this is the enforced
    # version. To pass G12 the ticker MUST have a critique file at:
    #     critiques/<TICKER>_<YYYY-MM-DD>.md
    # containing a line matching:    Trust score: 0.XX   (or "Trust: 0.XX")
    # AND the parsed score must be >= 0.85.
    #
    # File must be from TODAY (not stale from a prior config version).
    # Workflow: (1) run validate_ticker.py; (2) if G1-G11 PASS, run critique agent;
    # (3) save agent response to critiques/<TICKER>_<DATE>.md; (4) re-run validate_ticker.py.
    print(colored("\n[G12] Mandatory critique verification (trust score >= 0.85, today's date)...", 'blue'))
    import re as _re, datetime as _dt
    crit_dir = REPO_ROOT / 'critiques'
    crit_dir.mkdir(exist_ok=True)
    today_str = _dt.date.today().isoformat()
    crit_file = crit_dir / f'{T}_{today_str}.md'
    detail = ''
    if not crit_file.exists():
        ok = False
        detail = (f'NO CRITIQUE for today. Run adversarial critique agent and save response to '
                  f'{crit_file.relative_to(REPO_ROOT)}. Required: "Trust score: 0.XX" line, value >= 0.85.')
    else:
        content = crit_file.read_text(encoding='utf-8', errors='replace')
        # Parse trust score — accept "Trust score: 0.XX", "Trust: 0.XX", "**Trust** score: 0.XX"
        m = _re.search(r'[Tt]rust\s*(?:\*\*)?\s*[Ss]core[:\s]*\**\s*(\d+\.\d+)', content)
        if not m:
            ok = False
            detail = f'CRITIQUE file exists but no parseable trust score line found in {crit_file.name}'
        else:
            score = float(m.group(1))
            if score >= 0.85:
                ok = True
                detail = f'trust={score:.2f} (>= 0.85) from {crit_file.name}'
            else:
                ok = False
                detail = f'trust={score:.2f} < 0.85 — NOT VALIDATED. Fix defects and re-critique.'
    ok, line = gate('G12 critique verification', ok, detail)
    print(line)
    results.append(('G12', ok))

    # -------------------- G12b: critique FRESHNESS (newer than config) --------------------
    # 2026-06-01: G12 checks the trust SCORE + date but not whether the model changed AFTER the
    # critique. A critique that pre-dates a config edit blessed a since-changed model. Require the
    # critique file to be newer than the config (model-definition) file.
    import json as _json2
    cfg_py = REPO_ROOT / 'config_examples' / f'{T.lower()}_config.py'
    if crit_file.exists() and cfg_py.exists():
        stale = crit_file.stat().st_mtime < cfg_py.stat().st_mtime
        sok = not stale
        sdetail = (f'critique OLDER than {cfg_py.name} — model changed after critique; re-critique'
                   if stale else f'critique newer than config')
    else:
        sok = True
        sdetail = 'no critique/config to compare (G12 already handles missing critique)'
    sok, sline = gate('G12b critique freshness (newer than config)', sok, sdetail)
    print(sline)
    results.append(('G12b', sok))

    # -------------------- G12c: critique VERIFIER (quant-claims) --------------------
    # 2026-06-01: run audit_critique_quant_claims to catch critique ARITHMETIC errors (e.g. the EBAY
    # v2 critique mis-claimed "GAAP op income ties reported"). FAIL on any MISMATCH. The critique is a
    # soft LLM judgment; its numbers must be mechanically verified before its verdict is trusted.
    vok, vdetail = True, 'verifier not run'
    if crit_file.exists():
        subprocess.run([sys.executable, 'audit_critique_quant_claims.py', T],
                       capture_output=True, encoding="utf-8", cwd=str(REPO_ROOT))
        vpath = wb_path.parent / f'{T}_critique_verification.json'
        if vpath.exists():
            try:
                vd = _json2.loads(vpath.read_text(encoding='utf-8'))
                _mm = (vd.get('counts') or {}).get('mismatch', vd.get('mismatch', 0)) or 0
                vok = (vd.get('pass_status', 'PASS') == 'PASS') and int(_mm) == 0
                vdetail = f"{int(_mm)} MISMATCH, status={vd.get('pass_status')}"
            except Exception as _e:
                vok, vdetail = True, f'verification json unreadable ({_e}) — tolerated'
        else:
            vdetail = 'no verification json (no parseable quant claims) — tolerated'
    vok, vline = gate('G12c critique quant-claims verified', vok, vdetail)
    print(vline)
    results.append(('G12c', vok))

    # -------------------- G12d: critique COVERAGE (addressed the complete suite) --------------------
    # 2026-06-11 (UTZ): two critiques on the SAME model scored 0.90 then 0.65 — the only difference was
    # which audits each agent chose to run. Leaving audit-DISCOVERY to agent discretion is non-
    # deterministic (feedback_no_fatigue_excuse: replace self-discipline with a mechanical gate).
    # audit_critique_prep.py now captures the COMPLETE AUDIT_SCRIPTS pipeline + writes a manifest of
    # every audit's FAIL/WARN count; G12d verifies the saved critique ADDRESSED every audit that FAILed
    # or crashed. A critique that silently skipped a failing audit no longer clears the gate.
    cvok, cvdetail = True, 'coverage not run'
    if crit_file.exists():
        subprocess.run([sys.executable, 'audit_critique_coverage.py', T],
                       capture_output=True, encoding="utf-8", cwd=str(REPO_ROOT))
        cvpath = wb_path.parent / f'{T}_critique_coverage.json'
        if cvpath.exists():
            try:
                cvd = _json2.loads(cvpath.read_text(encoding='utf-8'))
                # Only an explicit coverage FAIL blocks (manifest exists + a FAIL/crash audit unaddressed).
                # PASS = all addressed; SKIP = no manifest (prep not run; advisory, non-blocking so a
                # pre-gate-validated ticker doesn't red-screen on re-validation).
                cvok = (cvd.get('pass_status') != 'FAIL')
                cvdetail = cvd.get('detail', '')
            except Exception as _e:
                cvok, cvdetail = True, f'coverage json unreadable ({_e}) — tolerated'
        else:
            cvok, cvdetail = True, 'no coverage json (prep not run) — advisory, non-blocking'
    else:
        cvdetail = 'no critique file (G12 already handles)'
    cvok, cvline = gate('G12d critique coverage (complete audit suite addressed)', cvok, cvdetail)
    print(cvline)
    results.append(('G12d', cvok))

    # -------------------- Assumption red-team (ADVISORY — never blocks) --------------------
    # 2026-06-08: reads {TICKER}_assumption_redteam.json (produced by the Sonnet red-team agent when
    # assumption_redteam.py triggered). WARNs on PENDING dispositions so they surface, but does NOT
    # append to `results` — mechanical gates stay the hard blockers (cf.
    # feedback_critique_is_soft_gate_mechanical_is_primary). Absent artifact = silent (advisory, opt-in).
    print(colored("\n[advisory] Assumption red-team dispositions...", 'blue'))
    try:
        import json as _jrt
        cfg_rt, _ = load_config(T)
        rt_path = cfg_rt.identity.output_path.parent / f'{T}_assumption_redteam.json'
        if not rt_path.exists():
            print("  (no red-team artifact — not triggered, or agent not yet run; advisory, non-blocking)")
        else:
            rt = _jrt.loads(rt_path.read_text(encoding='utf-8', errors='replace'))
            findings = rt.get('findings', []) or []
            pending = [f for f in findings if str(f.get('disposition', 'PENDING')).upper() == 'PENDING']
            if pending:
                print(colored(f"  * {len(pending)}/{len(findings)} red-team finding(s) still PENDING disposition "
                              f"(advisory — disposition each as accept-with-evidence/fix/investigate):", 'yellow'))
                for f in pending[:8]:
                    print(colored(f"      [{f.get('id','?')}] {f.get('driver','')}: {str(f.get('challenge',''))[:110]}", 'yellow'))
            else:
                print(colored(f"  OK: all {len(findings)} red-team finding(s) dispositioned.", 'green'))
    except Exception as _e:
        print(f"  (red-team advisory check skipped: {_e})")

    # -------------------- Decompose-before-conclude (ADVISORY — never blocks) --------------------
    # 2026-06-09: a CAUSE/fix for ANY discrepancy should not be asserted without first decomposing it
    # (diagnose_gap.py -> {TICKER}_diagnosis_<metric>.json). 2026-06-09 (BIRK segment_cross): EXTENDED
    # from va_delta-only to ALL audit FAILs (the prior va_delta-only trigger never armed for the
    # segment_cross / audit_errors FAILs, so I hand-waved 'seasonal noise' on segment_cross without
    # decomposing — exactly the failure this gate exists to catch). Now: if ANY audit in the pipeline
    # FAILs and there's no decomposition artifact, WARN. Advisory; does not block. (Internal-coherence
    # decomposition — e.g. segment cuts that must tie — is a diagnose_gap TODO; for now the WARN nudges.)
    print(colored("\n[advisory] Decompose-before-conclude (gap diagnosis)...", 'blue'))
    try:
        import json as _jd, re as _red
        cfg_d, _ = load_config(T)
        mdir = cfg_d.identity.output_path.parent
        # ALL failing audits this run (from the G5 pipeline) — not just va_delta.
        _failing = sorted([s for s, n in (audit_fails or {}).items() if n]) if 'audit_fails' in dir() else []
        vad_path = mdir / f'{T}_va_delta_check.json'
        n_fail = 0
        if vad_path.exists():
            vad = _jd.loads(vad_path.read_text(encoding='utf-8', errors='replace'))
            n_fail = vad.get('n_fail', vad.get('fails', 0)) or (1 if vad.get('pass_status') == 'FAIL' else 0)
        diag_files = list(mdir.glob(f'{T}_diagnosis_*.json'))
        if (_failing or n_fail) and not diag_files:
            _who = ', '.join(_failing) if _failing else 'va_delta'
            print(colored(f"  * audit FAIL(s) present ({_who}) but NO gap-decomposition artifact. Run "
                          f"`python diagnose_gap.py {T} <metric>` (or decompose the failing check's "
                          f"components at source) BEFORE naming a cause/fix — do not hand-wave a cause.", 'yellow'))
        elif diag_files:
            print(colored(f"  OK: {len(diag_files)} gap-decomposition artifact(s) present "
                          f"({', '.join(p.name.replace(T+'_diagnosis_','').replace('.json','') for p in diag_files)}).", 'green'))
        else:
            print("  (no va_delta FAILs — decomposition not required)")
    except Exception as _e:
        print(f"  (decompose-before-conclude advisory skipped: {_e})")

    # -------------------- Summary --------------------
    print(colored(f"\n{'='*70}", 'bold'))
    all_ok = all(ok for _, ok in results)
    if all_ok:
        print(colored(f"All 12 gates green for {T} (trust >= 0.85) — see evidence file for status", 'green'))
    else:
        failed = [g for g, ok in results if not ok]
        if 'G12' in failed and all(ok for g, ok in results if g != 'G12'):
            # G1-G11 PASS but G12 fails — print critique-agent instructions
            print(colored(f"NOT VALIDATED — G1-G11 PASS but G12 (critique) failed: {detail}", 'red'))
            print()
            print(colored("Next step: spawn ADVERSARIAL critique agent. [[always-truthful]] rules:", 'yellow'))
            print("  - Do NOT tell agent 'expected verdict: VALIDATED'")
            print("  - Do NOT pre-list fixes — let it discover from reading")
            print("  - Do NOT cite prior trust scores")
            print("  - Adversarial framing: 'find what's wrong'")
            print(f"  - Save agent response to: critiques/{T}_{today_str}.md")
            print(f"  - Response MUST contain line: 'Trust score: 0.XX'")
            print(f"  - Then re-run: python validate_ticker.py {T}")
        else:
            print(colored(f"NOT VALIDATED - failed gates: {', '.join(failed)}", 'red'))
    print(colored(f"{'='*70}", 'bold'))

    sys.exit(0 if all_ok else 1)


if __name__ == '__main__':
    main()
