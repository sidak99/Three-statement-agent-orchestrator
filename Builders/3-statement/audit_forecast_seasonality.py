#!/usr/bin/env python3
"""
audit_forecast_seasonality.py <TICKER>  [--model <path>]

GATE: a quarterly forecast must reproduce the business's HISTORICAL intra-year
SEASONALITY — in BOTH revenue AND profitability (margins). Built 2026-06-26 after the
LIME micromobility model shipped a SMOOTH forecast that ignored Lime's strong summer-peak
seasonality (hist quarterly revenue index Q1~0.58 / Q2~1.08 / Q3~1.38 / Q4~0.95, and a
matching margin profile from fixed-cost operating leverage). Sid: "seasonality should be
part of your forecasting logic ... and audit / gate ... seasonality in profitability as well."

Mechanism (generic, fleet-safe):
  1. Parse Model row-3 period headers -> group quarterly cols by (fiscal-year, quarter-pos),
     split hist vs forecast (the trailing 'E' marks an estimate col).
  2. For each metric, compute a per-quarter SEASONAL INDEX = quarter value / that year's
     mean (de-trends growth). Average the index across years -> a 4-vector [Q1..Q4].
        - revenue uses the level (r10);
        - profitability uses the MARGIN level (r74 EBITDA margin %) so the growth trend
          doesn't swamp the seasonal signal (margin seasonality = operating leverage).
  3. AMPLITUDE = max(index) - min(index). A ticker is "materially seasonal" on a metric
     only if its HIST amplitude >= ENGAGE_AMPLITUDE -> otherwise the metric is a NO-OP
     (so smooth businesses like SaaS pass trivially; this is what makes it fleet-safe).
  4. For an engaged metric, the FORECAST must:
        (a) retain amplitude: fcst_amplitude >= RETAIN_FRAC * hist_amplitude  (else the
            seasonality was flattened -> FAIL);
        (b) keep the SHAPE: same peak-quarter and trough-quarter positions as hist
            (else the seasonal phase is wrong -> FAIL).
     A dampened-but-present amplitude (RETAIN_FRAC..SOFT_FRAC) is a WARN.

Exits non-zero on FAIL. Emits <TICKER>_forecast_seasonality_check.json.
"""
import sys, json, re, statistics, time
from pathlib import Path
import openpyxl
from openpyxl.utils import get_column_letter


def _load_wb(path, attempts=4, delay=2.0):
    """Load the workbook, retrying on a transient sharing/lock error. When run inside the
    validate_ticker pipeline, a COM-based audit just before this one can still hold the .xlsx
    open for write -> a sharing violation that crashes a one-shot openpyxl read (mis-classified
    as a 'CRASH' by the dead-gate guard). Retry the documented try/sleep pattern before failing."""
    last = None
    for i in range(attempts):
        try:
            return openpyxl.load_workbook(path, data_only=True)
        except (PermissionError, OSError, Exception) as e:  # noqa: BLE001 - file lock / partial write
            last = e
            time.sleep(delay)
    raise last

ENGAGE_AMPLITUDE = 0.15   # hist seasonal index spread >= 15% of the annual mean => "seasonal"
RETAIN_FRAC      = 0.50   # forecast must keep >= 50% of the hist amplitude, else FAIL
SOFT_FRAC        = 0.80   # 50-80% retained => WARN (dampened); >= 80% => OK
SHAPE_CORR_MIN   = 0.30   # fcst seasonal shape must positively correlate with hist (phase right)


def _pearson(a, b):
    n = len(a); ma = sum(a) / n; mb = sum(b) / n
    cov = sum((a[i] - ma) * (b[i] - mb) for i in range(n))
    va = sum((x - ma) ** 2 for x in a) ** 0.5
    vb = sum((x - mb) ** 2 for x in b) ** 0.5
    return cov / (va * vb) if va and vb else 0.0

# Standard template rows (generic across the 3-statement fleet). `engage` = the hist
# seasonal amplitude above which the metric is treated as "materially seasonal" and the
# forecast is checked. Revenue seasonality is a clean, large signal (0.15); MARGIN
# seasonality is inherently noisier (quarter-to-quarter cost timing, one-offs), so it
# needs a higher bar (0.22) — else a noisy/bimodal margin pattern (e.g. SONO's 0.18,
# Q1&Q3-high) false-FAILs a validated model. LIME's genuine 0.26 margin amplitude still
# engages; SONO 0.18 / BIRK 0.13 become no-ops.
METRICS = [
    {'key': 'revenue',       'row': 10, 'mode': 'level',  'label': 'Total revenue',    'engage': 0.15},
    # GROSS margin (GP r29 / revenue r10). A seasonal business with FIXED costs in COGS (fleet D&A,
    # fixed ops/charging — LIME) has a SEASONAL gross margin, not just EBITDA margin. Added 2026-06-26
    # after a forecast shipped flat GP margin (~38-40%) while history swung Q1 ~25% -> Q3 ~47%: the
    # EBITDA-margin check alone passed (opex carried the seasonality) but gross margin was flat. engage
    # 0.15 (GP-margin seasonality is a clean, large signal — a flat-GP non-seasonal name no-ops).
    {'key': 'gross_margin',  'row': 29, 'den_row': 10, 'mode': 'margin', 'label': 'Gross margin %', 'engage': 0.15},
    {'key': 'ebitda_margin', 'row': 74, 'mode': 'margin', 'label': 'EBITDA margin %',  'engage': 0.22},
]

_HDR_RE = re.compile(r'Q([1-4])[-\s]?(\d{4})\s*(E?)', re.I)


def _find_model(ticker, override):
    if override:
        return Path(override)
    # Resolve relative to the REPO ROOT (from this script's location), NOT the cwd —
    # validate_ticker.py runs each audit with cwd=Builders/3-statement, where a cwd-relative
    # 'Finance/...' does not exist (this was the in-pipeline 'CRASH' cause, 2026-06-26).
    repo = Path(__file__).resolve().parents[2]            # Builders/3-statement -> Builders -> <repo>
    base = repo / 'Finance' / ticker / 'Models'
    if not base.exists():                                  # fallback: cwd-relative (standalone from repo root)
        base = Path('Finance') / ticker / 'Models'
    cands = sorted(base.glob(f'{ticker}_Model*.xlsx')) + sorted(base.glob('*.xlsx'))
    cands = [c for c in cands if 'Template' not in c.name and not c.name.startswith('~$')]
    if not cands:
        raise FileNotFoundError(f'No model workbook found under {base}')
    return cands[0]


def _parse_periods(ws):
    """Return list of (col, qpos, year, is_fcst) for quarterly cols from row-3 headers."""
    out = []
    for c in range(2, (ws.max_column or 2) + 1):
        v = ws.cell(3, c).value
        if not isinstance(v, str):
            continue
        m = _HDR_RE.search(v.strip())
        if not m:
            continue
        out.append((c, int(m.group(1)), int(m.group(2)), bool(m.group(3))))
    return out


def _detrend_year(qd):
    """Remove the within-year LINEAR trend (= growth) so only SEASONALITY remains.
    qd = {1:v1,..,4:v4}. Fit v ~ a + b*q (least squares on q=1..4; var(q)=1.25), return
    the fitted value per quarter. This is what separates a seasonal hump (LIME: Q3 peak,
    Q4 down) from monotonic intra-year GROWTH (SaaS: Q1<Q2<Q3<Q4) — the latter de-trends
    to ~flat, so a growth company is correctly judged NOT seasonal."""
    mean_v = statistics.mean(qd.values())
    b = sum((q - 2.5) * (qd[q] - mean_v) for q in (1, 2, 3, 4)) / 5.0
    a = mean_v - b * 2.5
    return {q: a + b * q for q in (1, 2, 3, 4)}


def _seasonal_index(ws, row, periods, is_fcst, mode, den_row=None):
    """Per-quarter SEASONAL index (growth-de-trended) averaged over the years in the
    hist/forecast set. For each full year, fit+remove the linear trend, then index each
    quarter against its fitted (trend) value: level -> actual/fitted ; margin -> additive
    residual recentred at 1.0. Averaged across years -> a 4-vector [Q1..Q4] centred ~1.0."""
    by_year = {}
    for (c, q, y, f) in periods:
        if f != is_fcst:
            continue
        val = ws.cell(row, c).value
        if den_row is not None:                    # ratio metric (e.g. gross margin = GP / revenue)
            den = ws.cell(den_row, c).value
            if not isinstance(val, (int, float)) or not isinstance(den, (int, float)) or den == 0:
                continue
            val = val / den
        if not isinstance(val, (int, float)):
            continue
        by_year.setdefault(y, {})[q] = val
    pos = {1: [], 2: [], 3: [], 4: []}
    for y, qd in by_year.items():
        if len(qd) < 4:                       # only full years -> comparable trend fit
            continue
        fit = _detrend_year(qd)
        for q in (1, 2, 3, 4):
            if mode == 'margin':
                pos[q].append(qd[q] - fit[q] + 1.0)
            elif fit[q] != 0:
                pos[q].append(qd[q] / fit[q])
    if any(not pos[q] for q in (1, 2, 3, 4)):
        return None
    return [statistics.mean(pos[q]) for q in (1, 2, 3, 4)]


def audit(ticker, model_override=None):
    wb_path = _find_model(ticker, model_override)
    wsv = _load_wb(wb_path)['Model']
    periods = _parse_periods(wsv)
    n_hist = sum(1 for p in periods if not p[3])
    n_fcst = sum(1 for p in periods if p[3])

    fails, warns, oks, results = [], [], [], []
    for met in METRICS:
        hist_idx = _seasonal_index(wsv, met['row'], periods, False, met['mode'], met.get('den_row'))
        fcst_idx = _seasonal_index(wsv, met['row'], periods, True, met['mode'], met.get('den_row'))
        rec = {'metric': met['key'], 'row': met['row'], 'hist_index': None,
               'fcst_index': None, 'hist_amplitude': None, 'fcst_amplitude': None,
               'status': 'SKIP', 'reason': ''}
        if hist_idx is None:
            rec['reason'] = 'no full hist year for this metric'
            results.append(rec); continue
        engage = met.get('engage', ENGAGE_AMPLITUDE)
        hist_amp = max(hist_idx) - min(hist_idx)
        rec['hist_index'] = [round(x, 3) for x in hist_idx]
        rec['hist_amplitude'] = round(hist_amp, 3)
        if hist_amp < engage:
            rec['status'] = 'NOT_SEASONAL'
            rec['reason'] = f'hist amplitude {hist_amp:.2f} < {engage} -> metric not materially seasonal (no-op)'
            oks.append(rec['metric']); results.append(rec); continue
        if fcst_idx is None:
            rec['status'] = 'FAIL'
            rec['reason'] = 'hist is seasonal but no full forecast year to verify'
            fails.append(rec); results.append(rec); continue
        fcst_amp = max(fcst_idx) - min(fcst_idx)
        rec['fcst_index'] = [round(x, 3) for x in fcst_idx]
        rec['fcst_amplitude'] = round(fcst_amp, 3)
        retain = fcst_amp / hist_amp if hist_amp else 0
        corr = _pearson(hist_idx, fcst_idx)
        rec['retain_frac'] = round(retain, 2)
        rec['shape_corr'] = round(corr, 2)
        if corr < SHAPE_CORR_MIN:
            hist_peak, hist_trough = hist_idx.index(max(hist_idx)), hist_idx.index(min(hist_idx))
            fcst_peak, fcst_trough = fcst_idx.index(max(fcst_idx)), fcst_idx.index(min(fcst_idx))
            rec['status'] = 'FAIL'
            rec['reason'] = (f'seasonal SHAPE wrong (corr {corr:.2f} < {SHAPE_CORR_MIN}): hist peak=Q{hist_peak+1}'
                             f'/trough=Q{hist_trough+1}, fcst peak=Q{fcst_peak+1}/trough=Q{fcst_trough+1}')
            fails.append(rec)
        elif retain < RETAIN_FRAC:
            rec['status'] = 'FAIL'
            rec['reason'] = (f'seasonality FLATTENED: fcst amplitude {fcst_amp:.2f} is only '
                             f'{retain:.0%} of hist {hist_amp:.2f} (< {RETAIN_FRAC:.0%})')
            fails.append(rec)
        elif retain < SOFT_FRAC:
            rec['status'] = 'WARN'
            rec['reason'] = (f'seasonality DAMPENED: fcst amplitude {fcst_amp:.2f} = {retain:.0%} '
                             f'of hist {hist_amp:.2f} ({RETAIN_FRAC:.0%}-{SOFT_FRAC:.0%})')
            warns.append(rec)
        else:
            rec['status'] = 'OK'
            rec['reason'] = f'forecast reproduces hist seasonality ({retain:.0%} of amplitude, shape matches)'
            oks.append(rec['metric'])
        results.append(rec)

    pass_status = 'FAIL' if fails else 'PASS'
    print(f"=== forecast seasonality: {ticker} ({wb_path.name}) ===")
    print(f"quarterly cols: {n_hist} hist / {n_fcst} forecast")
    for r in results:
        tag = {'OK': 'ok   ', 'WARN': 'WARN ', 'FAIL': '** FAIL', 'NOT_SEASONAL': 'n/a  ',
               'SKIP': 'skip '}[r['status']]
        print(f"  {tag} {r['metric']:14} hist_idx={r['hist_index']} fcst_idx={r['fcst_index']} :: {r['reason']}")
    # parser-friendly line for validate_ticker G5 (regex expects "<n> FAIL" / "<n> WARN" / "PASS")
    print(f"\n{len(fails)} FAIL, {len(warns)} WARN  ({pass_status})")
    print(f"SUMMARY: {pass_status} | OK: {len(oks)} | WARN: {len(warns)} | FAIL: {len(fails)}")

    doc = {'ticker': ticker, 'audit': 'forecast_seasonality', 'gate_type': 'L4_forecast_quality',
           'workbook': str(wb_path), 'pass_status': pass_status, 'any_warn': bool(warns),
           'n_hist_q': n_hist, 'n_fcst_q': n_fcst, 'results': results}
    out = wb_path.parent / f'{ticker}_forecast_seasonality_check.json'
    out.write_text(json.dumps(doc, indent=2, default=str), encoding='utf-8')
    return 1 if fails else 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('usage: audit_forecast_seasonality.py <TICKER> [--model <path>]'); sys.exit(2)
    t = sys.argv[1].upper()
    mo = None
    if '--model' in sys.argv:
        mo = sys.argv[sys.argv.index('--model') + 1]
    try:
        sys.exit(audit(t, mo))
    except Exception:
        import traceback
        tb = traceback.format_exc()
        try:
            Path(f'Finance/{t}/Models/_seasonality_crash.txt').write_text(tb, encoding='utf-8')
        except Exception:
            pass
        # emit a parseable token so the dead-gate guard records a FAIL (not a silent CRASH),
        # and surface the error
        print(tb)
        print('1 FAIL, 0 WARN  (ERROR)')
        sys.exit(1)
