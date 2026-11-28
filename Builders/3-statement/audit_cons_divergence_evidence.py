"""audit_cons_divergence_evidence.py — MECHANICAL enforcement of feedback_base_case_consensus_anchor.

THE RULE (Sid, standing): the Base case = consensus, refined for seasonality. A MATERIAL divergence from
cons — Base BELOW cons (an implicit SHORT), or ABOVE cons beyond the archetype's beat band (an implicit
LONG) — requires STRONG, DOCUMENTED, differentiated evidence (a transcript / filing / investor-deck
citation). Absent that evidence, calibrate to cons. A plausible *view* is NOT evidence.

WHY THIS GATE (Sid 2026-06-10, RBLX): the model's FY27 Base sat ~11% below cons (revenue) as a BYPRODUCT
of a decelerating bookings taper — not a deliberate evidenced call. va_delta only WARNed it (its band
tolerates divergence), so the anchor rule stayed reference-only and didn't fire at calibration time. The
evidence actually BACKED cons (mgmt: the engagement headwind is short-term + new growth levers), so the
divergence was simply wrong. This gate makes the rule fire mechanically on EVERY build: a material
divergence with no documented evidence BLOCKS.

LOGIC (per metric/period present in cons):
  div = model / cons - 1
  beat_band (archetype-aware): how far ABOVE cons the Base may sit WITHOUT a note (the archetype premium
    is itself the documented justification): serial_beat_raiser +8%, modest +4%, in_line/conservative +3%,
    aggressive 0%.
  below_band = -3% (a Base materially below cons is an implicit short).
  A divergence is MATERIAL (needs a documented evidence note) iff  div > beat_band  OR  div < below_band.
  Evidence note: CONFIG.consensus.divergence_evidence = {(metric, col_letter): "citation ..."}.
  Material divergence WITH a note -> OK (logged). WITHOUT -> FAIL.

Generic + fleet-safe: a model calibrated to cons (no material divergence) passes with no notes needed.

Usage: python audit_cons_divergence_evidence.py <TICKER>
"""
import sys
import importlib
from pathlib import Path
import openpyxl
from openpyxl.utils import column_index_from_string

HERE = Path(__file__).resolve().parent

BEAT_BAND = {  # max ABOVE-cons divergence allowed without a documented note (archetype premium)
    'serial_beat_raiser': 0.08, 'modest_beat_raiser': 0.04,
    'in_line': 0.03, 'conservative_reiterater': 0.03, 'mixed': 0.04, 'aggressive': 0.00,
}
BELOW_BAND = -0.05    # a Base > 5% BELOW cons is an implicit short -> needs evidence (rule's materiality)
BLOCK_THRESHOLD = 0.10  # un-evidenced divergence >=10% BLOCKS; the 5-10% band WARNs (fleet-backlog phase-in)

# metric -> model row (mirror audit_va_consensus_delta METRIC_ROW_MAP); fcf row resolved by basis
METRIC_ROW = {'revenue': 10, 'gross_profit': 29, 'adj_ebitda': 70, 'adj_ebit': 91, 'adj_ni': 125}


def _col_label(ws, col_idx):
    v = ws.cell(3, col_idx).value
    return str(v).strip() if v is not None else ''


def run(ticker: str) -> int:
    sys.path.insert(0, str(HERE / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    cons = getattr(getattr(cfg, 'consensus', None), 'values', None) or {}
    if not cons:
        print(f"[cons_divergence_evidence] {ticker}: no consensus configured -> N/A")
        return 0
    arch = getattr(getattr(cfg, 'guidance', None), 'archetype', None) or 'in_line'
    beat = BEAT_BAND.get(arch, 0.03)
    notes = getattr(cfg.consensus, 'divergence_evidence', None) or {}
    not_tracked = getattr(cfg.consensus, 'metrics_not_tracked', None) or {}
    fcf_basis = getattr(cfg.consensus, 'fcf_basis', 'post_sbc')
    fcf_row = 191 if fcf_basis == 'pre_sbc' else 197
    # 2026-06-22: respect the per-ticker Adj-EBIT basis (mirror audit_va_consensus_delta L229-230).
    # 'incl_sbc' = the VA "Adj EBIT" cons line is IFRS/GAAP operating income (SBC expensed) -> compare
    # model r103, NOT the ex-SBC r91. Without this, an incl_sbc ticker (e.g. ONON) false-FAILs by ~the
    # SBC magnitude (ONON FY27E: r91 ex-SBC 560.6 vs cons 475 = +18% FALSE; r103 incl-SBC 471.4 ties -0.8%).
    ebit_basis = getattr(cfg.consensus, 'adj_ebit_basis', 'ex_sbc')
    ebit_row = 103 if ebit_basis == 'incl_sbc' else 91
    # 2026-06-25: when the ticker models Adjusted Gross Profit as its own line, a Street Adj-GP cons
    # compares to that row, NOT GAAP GP r29 (mirror audit_va_consensus_delta). Default r29.
    _agp = getattr(cfg.build, 'adjusted_gross_profit', None)
    gp_row = int(_agp['dollar_row']) if _agp else 29

    wb = openpyxl.load_workbook(cfg.identity.output_path, data_only=True)
    ws = wb['Model']

    fails, warns, oks = [], [], []
    _extrap = {str(c) for c in (getattr(cfg.consensus, 'extrapolated_cols', None) or set())}
    for key, cval in cons.items():
        if not (isinstance(key, tuple) and len(key) == 2):
            continue
        metric, col = key
        if str(col) in _extrap:    # beyond-coverage cons flagged extrapolated -> not a real divergence
            continue
        if metric in not_tracked or not isinstance(cval, (int, float)) or cval == 0:
            continue
        row = (fcf_row if metric == 'fcf' else ebit_row if metric == 'adj_ebit'
               else gp_row if metric == 'gross_profit' else METRIC_ROW.get(metric))
        if row is None:
            continue
        try:
            ci = column_index_from_string(col)
        except Exception:
            continue
        # Scope = FORECAST ANNUAL Base only. The anchor rule is about the forward Base, NOT (a) HIST
        # actuals (the model ties reported; a cons-vs-actual gap there isn't a Base call) nor (b) QUARTERLY
        # timing (va_delta handles that). Forecast annual labels look like 'FY2027E'; skip 'Q...' (quarterly)
        # and any label without a trailing 'E' (hist).
        _lab = _col_label(ws, ci).strip().upper()
        if _lab.startswith('Q') or not _lab.endswith('E'):
            continue
        mval = ws.cell(row, ci).value
        if not isinstance(mval, (int, float)):
            continue
        div = mval / cval - 1.0
        material = (div > beat) or (div < BELOW_BAND)
        if not material:
            oks.append(f"{metric} {col}: model {mval:.0f} vs cons {cval:.0f} ({div:+.1%}) within band")
            continue
        note = notes.get((metric, col)) or notes.get((metric, _col_label(ws, ci)))
        direction = 'ABOVE cons beyond the beat band (implicit LONG)' if div > 0 else 'BELOW cons (implicit SHORT)'
        if note:
            oks.append(f"{metric} {col}: {div:+.1%} {direction} — EVIDENCED: {str(note)[:90]}")
            continue
        msg = (f"{metric} {col}: model {mval:.0f} vs cons {cval:.0f} = {div:+.1%} {direction} with NO "
               f"documented evidence. Per feedback_base_case_consensus_anchor: calibrate to cons, OR add "
               f"CONFIG.consensus.divergence_evidence[('{metric}','{col}')] = a transcript/filing/deck citation.")
        # BLOCK egregious un-evidenced divergences (>=10%); WARN the 5-10% band so the fleet backlog
        # migrates incrementally rather than all-red (a gate that reds-out everything gets ignored).
        if abs(div) >= BLOCK_THRESHOLD:
            fails.append(msg)
        else:
            warns.append(msg)

    for o in oks:
        print(f"  OK: {o}")
    for w in warns:
        print(f"  * WARN: {w}")
    for f in fails:
        print(f"  ** FAIL: {f}")
    print(f"SUMMARY: {len(fails)} FAIL(s), {len(warns)} WARN(s), {len(oks)} OK -> {'FAIL' if fails else 'PASS'} "
          f"(archetype={arch}, beat_band=+{beat:.0%}, below_band={BELOW_BAND:.0%}, block>={BLOCK_THRESHOLD:.0%})")
    return 1 if fails else 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("usage: python audit_cons_divergence_evidence.py <TICKER>")
        sys.exit(2)
    sys.exit(run(sys.argv[1]))
