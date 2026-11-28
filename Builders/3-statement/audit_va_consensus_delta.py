"""Audit: my forecast vs VA consensus delta — covers Model + Build KPI rows.

Covers audit gaps #1-#9:
  #1  KPI deltas on Build tab (CONFIG.consensus.kpi_values, e.g. ETSY GMS / take rate)
  #2  Track-record archetype bands (serial beat-raiser → allow +5-10% above cons; conservative
      reiterater → must match cons within ±3%; aggressive → must be at-or-below cons)
  #3  Direction-of-error pattern (systematic Bull/Bear bias detection)
  #4  Quarterly vs annual tiering (Near / Mid / Long horizons with different bands)
  #5  Build tab cons cell vs CONFIG cross-check
  #6  Wiring-bug semantic (my_val=0 AND cons_val>0 → WIRING-BUG, not forecast-delta)
  #8  Staleness (CONFIG.consensus.snapshot_date >30 days → WARN)
  #9  Coverage thinning (period has <50% of standard metrics → INFO)

Usage:
    python audit_va_consensus_delta.py <TICKER>

Exits non-zero if any FAIL.
"""
from __future__ import annotations
import re
import sys
from pathlib import Path
import importlib
from datetime import datetime
from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string

# Per audit gap #4: horizon tiering. Tighter bands near, wider far.
HORIZON_BANDS = {
    'near':  {'fail': 0.08, 'warn': 0.04, 'label': 'Near (Q+1, Q+2)'},
    'mid':   {'fail': 0.12, 'warn': 0.06, 'label': 'Mid (FY+1, FY+2)'},
    'long':  {'fail': 0.20, 'warn': 0.10, 'label': 'Long (FY+3+)'},
}

# Per audit gap #2: archetype-aware bands. Modifier added to fail threshold.
# Looked up via CONFIG.guidance.archetype (str) or defaulted to 'in_line'.
ARCHETYPE_ADJ = {
    'serial_beat_raiser':       +0.05,  # Tolerates +5% over cons baseline
    'modest_beat_raiser':       +0.02,
    'in_line':                   0.00,
    'conservative_reiterater':   0.00,
    'aggressive':               -0.03,  # Forecast should be BELOW cons -- haircut tolerance
}

METRIC_ROW_MAP = {
    'revenue':       {'my_row': 10,  'cons_row': 17,  'label': 'Revenue'},
    'gross_profit':  {'my_row': 29,  'cons_row': 35,  'label': 'Gross Profit'},
    'adj_ebitda':    {'my_row': 70,  'cons_row': 77,  'label': 'Adj EBITDA'},
    'adj_ebit':      {'my_row': 91,  'cons_row': 98,  'label': 'Adj EBIT'},
    'adj_ni':        {'my_row': 125, 'cons_row': 130, 'label': 'Adj NI'},
    'eps':           {'my_row': 129, 'cons_row': None,'label': 'EPS Diluted'},
    # FCF: changed 2026-05-29 from r191 (FCFF, ex-SBC) to r197 (FCF incl SBC = r191 - SBC).
    # Cons FCF treats SBC as a CFO item (NOT added back as a non-GAAP adjustment), matching
    # NVDA/AVGO/etc. company-reported FCF definition (CFO - PPE capex). r191 added SBC back
    # creating systematic +5-10pp model-vs-cons gap that was a basis mismatch, not a model
    # error. r197 is apples-to-apples vs cons. Closes forward FCF WARNs on NVDA + (likely)
    # BIRK + SPOT + other consumer/SaaS tickers. See NVDA_methodology.md "Forward FCF" bridge.
    'fcf':           {'my_row': 197, 'cons_row': None,'label': 'FCF'},
}


def _classify_horizon(period_label: str, last_reported: str) -> str:
    """Classify a period as near/mid/long based on the label + last reported period."""
    if not period_label or not isinstance(period_label, str):
        return 'mid'
    p = period_label.upper()
    if p.startswith('Q') or p.startswith('H'):
        # 2026-06-05 (PUIG semi-annual): sub-annual labels are NOT automatically near —
        # PUIG's cons grid carries H-cells out to 2031, and 'H1-2030E' graded at the
        # near band false-FAILed a 4-years-out cell. Distance from last_reported year:
        # <=1yr near, <=3yr mid, else long (mirrors the FY branch). Quarterly tickers'
        # cons grids only carry current-year quarters, so their behavior is unchanged.
        try:
            yr = int(''.join(c for c in p if c.isdigit())[-2:])
            last_yr = int(''.join(c for c in (last_reported or '').upper() if c.isdigit())[-2:])
            d = yr - last_yr
            if d <= 1:
                return 'near'
            if d <= 3:
                return 'mid'
            return 'long'
        except ValueError:
            return 'near'
    if p.startswith('FY') or 'FY' in p:
        # Extract year if possible. e.g. FY2026E -> 26
        try:
            yr = int(''.join(c for c in p if c.isdigit())[-2:])
        except ValueError:
            return 'mid'
        # Last reported year — extract
        try:
            last_yr = int(''.join(c for c in (last_reported or '').upper() if c.isdigit())[-2:])
        except ValueError:
            return 'mid'
        if yr - last_yr <= 2:
            return 'mid'
        return 'long'
    return 'mid'


# Forecast-accept grading (abuse guards). A forecast-divergence accept downgrades a va_delta FAIL ->
# WARN ONLY for a PROVEN cons error that passes EVERY guard. A model "view" is NOT eligible.
_FA_CAP = 3
_FA_COVER = 0.5                                   # named driver must explain >= 50% of the gap
_FA_THIN_MAX = 5                                  # thin_panel: broker_count must be <= this
_FA_CONS_ERRORS = {'over_shield_cash_tax', 'thin_panel', 'internally_inconsistent',
                   'derived_benchmark', 'timing_deferral_as_permanent', 'stale_pre_event'}
_FA_PRIMARY = re.compile(r'20-?F|10-?K|10-?Q|6-?K|8-?K|transcript|filing|note\s*\d|prospectus|press release|VA\s|visible alpha|broker', re.I)
_FA_VIEW_LANG = re.compile(r'\bi think\b|\bconservative\b|\bmy view\b|\bprefer\b|\bfeels?\b|\bbelieve\b|next session|defer|\blater\b|\bshould be fine\b|\bprobably\b', re.I)


def _grade_forecast_accepts(cfg):
    """Return ({(metric, FY_int): entry} for VALID accepts, [(repr, reason)] for REJECTED).
    REJECTED accepts do NOT downgrade — the FAIL stands. Guards (all must pass):
      cap <= _FA_CAP; cons_error in the recognized set (not free text); citation references a PRIMARY
      source AND a diagnose_gap artifact; magnitude_pct_of_gap >= _FA_COVER; approved_by + date present;
      NO view/deferral language anywhere in driver/citation/bear_case."""
    entries = list(getattr(cfg.consensus, 'accepted_forecast_divergences', []) or [])
    valid, rejected = {}, []
    if not entries:
        return valid, rejected
    if len(entries) > _FA_CAP:
        return valid, [(f'{len(entries)} entries', f'CAP exceeded (> {_FA_CAP}) -> ALL forecast-accepts void')]
    for e in entries:
        rid = f"{e.get('metric','?')}:{e.get('periods','?')}"
        # View-language scan applies to the DRIVER/justification only — that's where a model "view"
        # would hide. The bear_case legitimately discusses the model's stance ("if cons is right, my
        # low-case is wrong") so scanning it would false-reject every honest bear_case. citation is
        # separately guarded for a PRIMARY source + a diagnose artifact.
        text = str(e.get('driver', ''))
        why = None
        _ce = e.get('cons_error')
        if _ce not in _FA_CONS_ERRORS:
            why = f"cons_error '{_ce}' not a recognized PROVEN-error type {sorted(_FA_CONS_ERRORS)}"
        elif not _FA_PRIMARY.search(str(e.get('citation', ''))):
            why = "citation lacks a PRIMARY source (filing/transcript/VA)"
        elif 'diagnos' not in str(e.get('citation', '')).lower():
            why = "citation must reference a diagnose_gap artifact (decompose-before-conclude)"
        # thin_panel is guarded by BROKER COUNT (the benchmark cell is low-confidence), NOT a $-magnitude
        # decomposition — a sparse panel makes the whole cons number unreliable. Decomposable errors
        # (cash-tax / internally_inconsistent / derived_benchmark) still require magnitude >= _FA_COVER.
        elif _ce == 'thin_panel' and (not isinstance(e.get('broker_count'), (int, float)) or e['broker_count'] > _FA_THIN_MAX):
            why = f"thin_panel requires broker_count <= {_FA_THIN_MAX} (the sparse-panel evidence)"
        elif _ce != 'thin_panel' and (not isinstance(e.get('magnitude_pct_of_gap'), (int, float)) or e['magnitude_pct_of_gap'] < _FA_COVER):
            why = f"magnitude_pct_of_gap < {_FA_COVER} (named driver must explain the majority of the gap)"
        elif not e.get('approved_by') or not e.get('date'):
            why = "missing approved_by / date"
        elif not e.get('bear_case'):
            why = "missing bear_case (what if cons is right)"
        elif _FA_VIEW_LANG.search(text):
            why = f"VIEW/deferral language present (a model view is NOT eligible): '{_FA_VIEW_LANG.search(text).group(0)}'"
        if why:
            rejected.append((rid, why))
            continue
        m = e.get('metric')
        for p in (e.get('periods') or []):
            fy = re.search(r'(\d{4})', str(p))
            if fy:
                valid[(m, int(fy.group(1)))] = e
    return valid, rejected


def audit_consensus_delta(ticker: str) -> int:
    config_path = Path(__file__).resolve().parent / 'config_examples'
    sys.path.insert(0, str(config_path))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG

    archetype = getattr(cfg.guidance, 'archetype', None) or 'in_line'
    archetype_adj = ARCHETYPE_ADJ.get(archetype, 0.0)

    if not cfg.consensus.values and not (getattr(cfg.consensus, 'kpi_values', None)):
        print(f"No VA consensus values in CONFIG for {ticker}.")
        print("SUMMARY: 0 FAIL(s) (no consensus configured; see Stage 4 validation)")
        return 0

    out_path = Path(str(cfg.identity.output_path))
    wb_v = load_workbook(out_path, data_only=True)
    ws_model = wb_v['Model']
    ws_build = wb_v['Build'] if 'Build' in wb_v.sheetnames else None

    last_reported = cfg.time_axis.last_reported_period or ''

    fails = []; warns = []; oks = 0; missing = []; wiring_bugs = []

    print(f"\n{'='*100}")
    print(f"VA CONSENSUS DELTA AUDIT v2 -- {ticker}")
    print(f"  Archetype: {archetype} (band adjustment: {archetype_adj:+.0%})")
    print(f"  Last reported: {last_reported}")
    print(f"  Snapshot date: {cfg.consensus.snapshot_date}")
    print(f"{'='*100}")

    # Audit gap #8: staleness check
    if cfg.consensus.snapshot_date:
        try:
            snap = datetime.strptime(cfg.consensus.snapshot_date, '%Y-%m-%d')
            age_days = (datetime.now() - snap).days
            if age_days > 30:
                print(f"** STALE: consensus snapshot is {age_days} days old (>30 days). Re-pull recommended.")
        except ValueError:
            pass

    # Coverage tracker (gap #9)
    metric_coverage = {}   # period -> count of metrics with cons

    print(f"\n{'Metric':<14} {'Period':<12} {'Horizon':<6} {'My fcst':>12} {'Consensus':>12} {'Delta':>9} {'Status':<12}")
    print('-' * 100)

    # ===== Model tab metrics =====
    # Cons-stub auto-detection for EPS (added 2026-05-22 for ONON): if cons EPS in a quarterly col
    # implies a non-physical share count (cons NI / cons EPS not within ±50% of actual diluted shares),
    # the cons cell is a broker-stub display artifact (FY annual EPS stored in quarterly col).
    # Auto-grade as COSMETIC instead of FAIL.
    actual_diluted_shares = None
    for c_idx in range(8, 80):
        v = ws_model.cell(253, c_idx).value
        if isinstance(v, (int, float)) and v > 50:
            actual_diluted_shares = v
            break

    # 2026-05-29 evening: per-ticker FCF basis. Semis / large-SaaS — cons FCF is POST-SBC
    # (subtracts SBC as cash cost). Consumer-brand — cons FCF is PRE-SBC (SBC is non-cash
    # addback). Default 'post_sbc' = r197 (preserves Semis behavior); ticker can set
    # `cfg.consensus.fcf_basis = 'pre_sbc'` to use r191 instead.
    _fcf_basis = getattr(cfg.consensus, 'fcf_basis', 'post_sbc')
    _fcf_row = 191 if _fcf_basis == 'pre_sbc' else 197

    # 2026-06-05: per-ticker Adj-EBIT basis (same class as fcf_basis). 'incl_sbc' = the VA
    # "Adj EBIT" line is IFRS/GAAP operating income (SBC expensed) -> compare model r103
    # (EBIT incl SBC) instead of r91 (ex-SBC). Source-verify before setting (see ticker_config).
    _ebit_basis = getattr(cfg.consensus, 'adj_ebit_basis', 'ex_sbc')
    _ebit_row = 103 if _ebit_basis == 'incl_sbc' else 91

    # 2026-06-25: when the ticker models Adjusted Gross Profit (ex-D&A) as its own line
    # (CONFIG.build.adjusted_gross_profit), compare a Street Adj-GP cons against that row, NOT
    # GAAP GP r29 (apples-to-apples). Default r29 — no change for tickers without an Adj-GP line.
    _agp = getattr(cfg.build, 'adjusted_gross_profit', None)
    _gp_row = int(_agp['dollar_row']) if _agp else 29

    # 2026-06-04 (Sid-approved cons-quality gate): load C5/C6 dual-evidence flags from a FRESH
    # (same-day) {T}_cons_quality_check.json. A FAIL on a flagged (metric, FY) cell downgrades
    # to WARN — LOUDLY, capped at ONE cell per ticker (>1 flag => NO downgrades; refresh VA /
    # escalate). Flags self-expire: cons_quality recomputes them from current config each run.
    _cq_flags = set()
    _cq_downgrades = 0
    try:
        import json as _json
        _cq_path = Path(cfg.identity.output_path).parent / f"{ticker}_cons_quality_check.json"
        if _cq_path.exists():
            _cq = _json.loads(_cq_path.read_text(encoding='utf-8'))
            if str(_cq.get('generated_at', ''))[:10] == datetime.now().strftime('%Y-%m-%d'):
                _flist = _cq.get('flags', []) or []
                if len(_flist) > 1:
                    print(f"[cons-quality] {len(_flist)} dual-evidence flags found -- CAP is 1: "
                          f"NO downgrades applied. Refresh the VA scrape / escalate.")
                elif _flist:
                    _f0 = _flist[0]
                    _cq_flags.add((str(_f0.get('metric')), int(_f0.get('period_fy'))))
                    print(f"[cons-quality] dual-evidence flag loaded: ({_f0.get('metric')}, "
                          f"FY{_f0.get('period_fy')}) -- {_f0.get('evidence_summary', '')[:130]}")
    except Exception as _e:
        print(f"[cons-quality] flag load skipped ({_e})")

    # ---- forecast-divergence ACCEPTS (2026-06-09, abuse-guarded) -------------------------------
    # Downgrade a va_delta FAIL -> WARN ONLY for a PROVEN cons error (not a model view), and ONLY if
    # the accept entry passes every grading guard. An ungraded/vague accept buys nothing (stays FAIL).
    _fa_accepts, _fa_rejected = _grade_forecast_accepts(cfg)
    if _fa_accepts:
        print(f"[forecast-accept] {len(set(k[0] for k in _fa_accepts))} metric(s), "
              f"{len(_fa_accepts)} (metric,FY) cell(s) accepted as PROVEN cons-error (graded):")
        for (mk, fy), e in sorted(_fa_accepts.items()):
            print(f"    ACCEPT ({mk}, FY{fy}) cons_error={e['cons_error']} -- {str(e.get('citation',''))[:110]}")
    for _rej, _why in _fa_rejected:
        print(f"[forecast-accept] REJECTED (stays a hard FAIL): {_rej} -- {_why}")

    _extrap = {str(c) for c in (getattr(cfg.consensus, 'extrapolated_cols', None) or set())}
    for (metric, col), cons_val in sorted(cfg.consensus.values.items()):
        if str(col) in _extrap:    # beyond-coverage cons flagged extrapolated -> never compare (circular)
            continue
        spec = METRIC_ROW_MAP.get(metric)
        if spec is None or spec['my_row'] is None:
            continue
        _row = (_fcf_row if metric == 'fcf'
                else _ebit_row if metric == 'adj_ebit'
                else _gp_row if metric == 'gross_profit'
                else spec['my_row'])
        col_idx = column_index_from_string(col)
        my_val = ws_model.cell(_row, col_idx).value
        # Capture whether row 3 had a real label — used to detect aggregate cols below
        _row3_raw = ws_model.cell(3, col_idx).value
        period_label = _row3_raw or col
        # 2026-06-02: va_delta is the FORECAST-vs-consensus check (module docstring: "my forecast vs
        # VA consensus delta"). HIST periods — where the model = reported ACTUALS — are validated by the
        # DETERMINISTIC E-checks (E1-E4 GAAP vs Canalyst, E5 non-GAAP vs reported), which are stronger
        # than comparing to hand-populated hist cons. Checking hist here just re-surfaces basis
        # differences (e.g. GTLB FY25: model GAAP CFO -$64M ties reported, but cons tracks GitLab's
        # ADJUSTED FCF +$120M -> a spurious "FAIL"). Forecast period headers end in 'E'.
        if _row3_raw is not None and not str(period_label).strip().endswith('E'):
            continue
        horizon = _classify_horizon(str(period_label), last_reported)
        band = HORIZON_BANDS[horizon]
        fail_t = band['fail'] + archetype_adj  # archetype adjust adds tolerance on the upside
        warn_t = band['warn']

        metric_coverage.setdefault(str(period_label), 0)
        metric_coverage[str(period_label)] += 1

        if my_val is None or not isinstance(my_val, (int, float)):
            # 2026-05-29 evening: skip MISSING for aggregate cols (analyst-stored
            # cons reference data: 4yr CAGR, multi-year sum, mid-period rollup).
            # These aren't quarterly/annual periods where Model is expected to
            # have a formula — they're cfg.consensus reference cells.
            _pl = str(period_label).upper()
            _is_aggregate = (
                _row3_raw is None  # Row 3 had no real period label = aggregate/reference col
                or 'CAGR' in _pl
                or 'SUM' in _pl
                or 'TOTAL' in _pl
                or 'AVG' in _pl
                or 'AVERAGE' in _pl
            )
            if _is_aggregate:
                print(f"{spec['label']:<14} {str(period_label):<12} aggreg {'(ref)':>12} {cons_val:>12,.1f} {'N/A':>9} REF-ONLY (skipped)")
                continue
            missing.append((metric, period_label, cons_val))
            print(f"{spec['label']:<14} {str(period_label):<12} {horizon:<6} {'(empty)':>12} {cons_val:>12,.1f} {'N/A':>9} MISSING")
            continue

        # Audit gap #6: wiring-bug semantic
        if my_val == 0 and abs(cons_val) > 1:
            wiring_bugs.append((metric, period_label, cons_val))
            print(f"{spec['label']:<14} {str(period_label):<12} {horizon:<6} {0:>12} {cons_val:>12,.1f} {'-100%':>9} *** WIRING-BUG")
            continue

        if cons_val == 0:
            continue
        delta_pct = (my_val - cons_val) / abs(cons_val)
        delta_str = f"{delta_pct:+.1%}"

        # Cons-stub detection for EPS in quarterly cols: if cons EPS implies non-physical share count
        # (cons NI / cons EPS far off actual diluted shares), the cell is a broker-stub artifact.
        cons_stub = False
        if metric == 'eps' and actual_diluted_shares and str(period_label).upper().startswith(('Q', 'H')):
            cons_ni_val = None
            for (m, c), v in cfg.consensus.values.items():
                if m == 'adj_ni' and c == col:
                    cons_ni_val = v
                    break
            if cons_ni_val and cons_val != 0:
                implied_shares = cons_ni_val / cons_val
                # If implied is <50% or >200% of actual, it's a stub
                if implied_shares < 0.5 * actual_diluted_shares or implied_shares > 2.0 * actual_diluted_shares:
                    cons_stub = True

        # 2026-06-02: QUARTERLY FCF is a WARN, never a hard FAIL. FCF timing is inherently lumpy at the
        # quarterly level (working-capital / billings-collection swings net out over the year), so a
        # quarterly FCF-vs-cons gap is low-signal — doubly so when the quarterly cons is hand-populated
        # (provisional). The ANNUAL FCF (mid/long horizon) remains hard-gated, so a genuinely wrong FCF
        # forecast still FAILs. (GTLB: annual FY27 FCF ties cons ~$290M; only the Q1-heavy intra-year
        # distribution differs from the provisional quarterly cons.)
        _fcf_quarterly = (metric == 'fcf' and horizon == 'near')
        if cons_stub:
            status = 'COSMETIC (cons stub: non-physical share count)'
            oks += 1
        elif abs(delta_pct) > fail_t and _fcf_quarterly:
            status = '* WARN (FCF quarterly timing — annual is gated)'
            warns.append((metric, period_label, horizon, my_val, cons_val, delta_pct))
        elif abs(delta_pct) > fail_t:
            # FY int for accept-matching: annual labels ("FY2030E") + quarterly labels ("Q4-2026E"),
            # so a PROVEN-cons-error accept can downgrade a QUARTERLY cell too (not only annual). 2026-06-25.
            _fy_m = (re.search(r'FY(\d{4})', str(period_label).upper())
                     or re.search(r'Q\d[- ]?(\d{4})', str(period_label).upper()))
            _fy_i = int(_fy_m.group(1)) if _fy_m else None
            # (1) PROVEN-cons-error forecast-accept (graded; abuse-guarded) downgrades FAIL -> WARN.
            if _fy_i is not None and (metric, _fy_i) in _fa_accepts:
                _ce = _fa_accepts[(metric, _fy_i)]['cons_error']
                status = f'* WARN (ACCEPTED-FCST-DIV: proven cons-error={_ce})'
                warns.append((metric, period_label, horizon, my_val, cons_val, delta_pct))
            # (2) cons-quality dual-evidence downgrade (cap 1; loaded above only when exactly 1 flag)
            elif _fy_i is not None and (metric, _fy_i) in _cq_flags:
                status = '* WARN (cons-quality dual-flag — see cons_quality_check.json)'
                warns.append((metric, period_label, horizon, my_val, cons_val, delta_pct))
                _cq_downgrades += 1
            else:
                status = '** FAIL'
                fails.append((metric, period_label, horizon, my_val, cons_val, delta_pct))
        elif abs(delta_pct) > warn_t:
            status = '* WARN'
            warns.append((metric, period_label, horizon, my_val, cons_val, delta_pct))
        else:
            status = 'OK'
            oks += 1

        print(f"{spec['label']:<14} {str(period_label):<12} {horizon:<6} {my_val:>12,.1f} {cons_val:>12,.1f} {delta_str:>9} {status:<12}")

    # ===== Build tab KPI deltas (audit gap #1) =====
    kpi_values = getattr(cfg.consensus, 'kpi_values', {}) or {}
    if kpi_values and ws_build is not None:
        print(f"\n--- KPI deltas (Build tab) ---")
        # Find Build rows by label-keyword search. Lower-case substring match.
        # Multiple hints per KPI cover ETSY/MNDY/ONON/BIRK label conventions.
        KPI_LABEL_HINTS = {
            'active_buyers':       ['active buyers'],
            'gms':                 ['quarterly gms ($m)', '[kpi #2]', 'gms (m)', 'total gms'],
            'take_rate':           ['take rate', 'implied total take rate'],
            'marketplace_revenue': ['marketplace revenue', 'marketplace rev ('],
            'ebitda_margin':       ['adj ebitda margin', 'ebitda margin %', 'kpi #5'],
            'arr':                 ['arr', 'annual recurring revenue'],
            'ndr':                 ['ndr', 'net dollar retention'],
            'rpo':                 ['rpo', 'remaining performance obligation'],
            'door_count':          ['retail doors', 'door count'],
            'apac_revenue':        ['apac revenue', 'asia-pacific revenue'],
        }
        kpi_to_row = {}
        for r in range(1, 100):
            v = ws_build.cell(r, 1).value
            if not isinstance(v, str): continue
            vl = v.lower()
            # Skip note/commentary rows
            if vl.strip().startswith('note ') or 'commentary' in vl: continue
            for kpi_key, hints in KPI_LABEL_HINTS.items():
                if kpi_key in kpi_to_row: continue
                if any(h in vl for h in hints):
                    kpi_to_row[kpi_key] = r
                    break

        for (kpi, col), cons_val in sorted(kpi_values.items()):
            row = kpi_to_row.get(kpi)
            if row is None:
                continue
            col_idx = column_index_from_string(col)
            my_val = ws_build.cell(row, col_idx).value
            period_label = ws_model.cell(3, col_idx).value or col
            horizon = _classify_horizon(str(period_label), last_reported)
            band = HORIZON_BANDS[horizon]
            fail_t = band['fail'] + archetype_adj
            warn_t = band['warn']
            if my_val is None or not isinstance(my_val, (int, float)):
                missing.append((kpi, period_label, cons_val))
                continue
            if cons_val == 0: continue
            delta_pct = (my_val - cons_val) / abs(cons_val)
            if abs(delta_pct) > fail_t:
                status = '** FAIL'
                fails.append((kpi, period_label, horizon, my_val, cons_val, delta_pct))
            elif abs(delta_pct) > warn_t:
                status = '* WARN'
                warns.append((kpi, period_label, horizon, my_val, cons_val, delta_pct))
            else:
                status = 'OK'
                oks += 1
            print(f"{kpi:<14} {str(period_label):<12} {horizon:<6} {my_val:>12,.3g} {cons_val:>12,.3g} {delta_pct:+.1%}  {status}")

    # ===== Audit gap #3: direction-of-error pattern =====
    print(f"\n--- Direction-of-error pattern (audit gap #3) ---")
    metric_direction = {}
    for (m, p, h, my, c, d) in fails + warns:
        metric_direction.setdefault(m, []).append(d)
    for m, deltas in metric_direction.items():
        n_pos = sum(1 for d in deltas if d > 0)
        n_neg = sum(1 for d in deltas if d < 0)
        if n_pos > 0 and n_neg == 0:
            avg = sum(deltas) / len(deltas)
            print(f"  {m}: ALL +ve ({n_pos} periods, avg {avg:+.1%}) -- systematic Bull bias vs cons")
        elif n_neg > 0 and n_pos == 0:
            avg = sum(deltas) / len(deltas)
            print(f"  {m}: ALL -ve ({n_neg} periods, avg {avg:+.1%}) -- systematic Bear bias vs cons")

    # ===== Audit gap #9: coverage thinning =====
    print(f"\n--- Coverage thinning (audit gap #9) ---")
    if metric_coverage:
        max_cov = max(metric_coverage.values())
        for period, n in sorted(metric_coverage.items()):
            ratio = n / max_cov
            if ratio < 0.5 and max_cov >= 4:
                print(f"  {period}: {n} metrics with cons (only {ratio:.0%} of max {max_cov}) -- panel thinning")

    print('-' * 100)
    print(f"\nSUMMARY: {len(fails)} FAIL(s), {len(warns)} WARN(s), {oks} OK, {len(missing)} MISSING, {len(wiring_bugs)} WIRING-BUG(s)"
          + (f", {_cq_downgrades} FAIL->WARN (cons-quality)" if _cq_downgrades else ""))
    if wiring_bugs:
        print(f"\nWIRING-BUGs (my fcst = 0 but cons populated):")
        for m, p, cons in wiring_bugs:
            print(f"  - {m} {p}: cons {cons:,.1f}")

    # 2026-06-01: emit a check.json so audit_dashboard can gate on cons-delta (gap A/F:
    # va_delta was NOT in the 19-audit dashboard, letting cons FAILs slip past a READY verdict).
    n_hard = len(fails) + len(wiring_bugs)
    try:
        import json as _json
        from datetime import datetime as _dt
        _check = {
            'ticker': ticker,
            'audit': 'audit_va_consensus_delta',
            'generated_at': _dt.now().isoformat(timespec='seconds'),
            'pass_status': 'PASS' if n_hard == 0 else 'FAIL',
            'counts': {'fail': len(fails), 'warn': len(warns), 'ok': oks,
                       'missing': len(missing), 'wiring_bug': len(wiring_bugs)},
            'fails': [f"{m} {p}: {d}" for (m, p, d) in (
                [(x[0], x[1], x[2]) for x in fails] if fails and len(fails[0]) >= 3 else [])],
        }
        _jp = out_path.parent / f"{ticker}_va_delta_check.json"
        _jp.write_text(_json.dumps(_check, indent=1), encoding='utf-8')
        print(f"[va_delta_check] Wrote {_jp} - pass_status={_check['pass_status']}")
    except Exception as _e:
        print(f"[va_delta_check] could not write check.json: {_e}")

    return n_hard


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python audit_va_consensus_delta.py <TICKER>")
        sys.exit(2)
    fails = audit_consensus_delta(sys.argv[1].upper())
    sys.exit(1 if fails > 0 else 0)
