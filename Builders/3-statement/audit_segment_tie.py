"""Audit #13: segment Adj EBITDA + corporate overhead ties to consolidated Adj EBITDA.

Per [[feedback-segment-to-consolidated-tie]]: for any ticker with segment EBITDA forecasts
(brand_segments OR geography_segments with ebitda_canalyst_row set), the Build tab segment
EBITDA section sum + corporate overhead row must reconcile to Model r70 (Adj EBITDA) at
every forecast period.

FAIL if |sum + corp - consolidated| / |consolidated| > 2%
WARN if 1-2%
PASS if <1%

Usage: python audit_segment_tie.py <TICKER>
"""
from __future__ import annotations
import sys
from pathlib import Path
import importlib
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


def audit(ticker: str) -> int:
    config_path = Path(__file__).resolve().parent / 'config_examples'
    sys.path.insert(0, str(config_path))             # config_examples wins for {ticker}_config
    sys.path.append(str(Path(__file__).resolve().parent))   # builder on path for `import sector_kpis`
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG

    # Sector with ASC 280 reportable segments (rev + GAAP operating income): tie segment OI +
    # All-Other to the sector's consolidated profit row (SECTOR_SEMANTICS, Semis -> Model r103).
    if getattr(cfg, 'reportable_segments', None):
        return _audit_reportable_oi(ticker, cfg)

    # Check if ticker has segment EBITDA
    all_segs = (cfg.brand_segments or []) + (cfg.geography_segments or []) + (cfg.channel_segments or [])
    has_segment_ebitda = any(getattr(s, 'ebitda_canalyst_row', 0) for s in all_segs)
    if not has_segment_ebitda:
        print(f"{ticker}: No segment EBITDA configured. Audit #13 skipped.")
        return 0

    out_path = Path(str(cfg.identity.output_path))
    wb = load_workbook(out_path, data_only=True)
    ws_b = wb['Build']
    ws_m = wb['Model']

    # Find the Build segment EBITDA section: rows labelled "<segment> Adj EBITDA (<unit>)"
    # + "Total segment Adj EBITDA" + "Corporate / unallocated overhead"
    segment_rows = []   # list of (segment_name, row)
    total_row = None
    corp_row = None
    for r in range(1, 100):
        v = ws_b.cell(r, 1).value
        if not isinstance(v, str): continue
        vl = v.lower().strip()
        if 'adj ebitda' in vl and 'margin' not in vl and 'total' not in vl and 'corporate' not in vl and 'consensus' not in vl and 'guidance' not in vl:
            # Looks like a segment EBITDA row
            seg_name = v.split(' Adj')[0].strip()
            segment_rows.append((seg_name, r))
        elif 'total segment adj ebitda' in vl:
            total_row = r
        elif 'corporate' in vl and 'overhead' in vl:
            corp_row = r

    if not segment_rows or total_row is None:
        print(f"{ticker}: Could not locate Build segment EBITDA section.")
        return 0

    # Find active period cols by reading row 3 in Model tab
    period_cols = []
    for c in range(11, 55):
        v = ws_m.cell(3, c).value
        if v and 'E' in str(v):  # forecast cols only
            period_cols.append(c)

    fails = []; warns = []; oks = 0

    print(f"\n{'='*92}\nSEGMENT-TO-CONSOLIDATED TIE AUDIT (#13) -- {ticker}\n{'='*92}")
    print(f"  Segments found: {[s[0] for s in segment_rows]}")
    print(f"  Total row: r{total_row}  Corp overhead row: r{corp_row}")
    print()
    print(f"{'Period':<14} {'Sum segments':>14} {'Corp overhead':>16} {'Bottom-up':>14} {'Model r70':>14} {'Delta':>10} {'Status':<8}")
    print('-' * 92)

    for c in period_cols:
        period_label = ws_m.cell(3, c).value
        seg_sum = sum(ws_b.cell(r, c).value or 0 for _, r in segment_rows)
        corp = ws_b.cell(corp_row, c).value or 0 if corp_row else 0
        bottom_up = seg_sum + corp
        consolidated = ws_m.cell(70, c).value
        if consolidated is None or consolidated == 0:
            continue
        delta_pct = (bottom_up - consolidated) / abs(consolidated)
        if abs(delta_pct) > 0.02:
            status = '** FAIL'
            fails.append((period_label, bottom_up, consolidated, delta_pct))
        elif abs(delta_pct) > 0.01:
            status = '* WARN'
            warns.append((period_label, bottom_up, consolidated, delta_pct))
        else:
            status = 'OK'
            oks += 1
        print(f"{str(period_label):<14} {seg_sum:>14,.0f} {corp:>16,.0f} {bottom_up:>14,.0f} {consolidated:>14,.0f} {delta_pct:>+9.2%} {status}")

    print('-' * 92)
    print(f"\nSUMMARY: {len(fails)} FAIL(s), {len(warns)} WARN(s), {oks} OK")
    return len(fails)


def _audit_reportable_oi(ticker: str, cfg) -> int:
    """Reportable-segment OI tie: Σ(segment operating income) + All Other = Model r<tie>,
    where <tie> = SECTOR_SEMANTICS['segment_tie_target_row'] (Semis -> r103, GAAP EBIT incl SBC).
    Validates on history (segment OI + All-Other are independent Canalyst links) and on forecast
    (All-Other is a plug → ties by construction)."""
    import sector_kpis
    sem = sector_kpis.get_sector_semantics(cfg.identity.sector)
    tie_row = sem['segment_tie_target_row']
    metric = sem['segment_metric_name'].lower()        # 'operating income'

    out_path = Path(str(cfg.identity.output_path))
    wb = load_workbook(out_path, data_only=True)
    ws_b = wb['Build']; ws_m = wb['Model']

    seg_names = [s.name.lower() for s in cfg.reportable_segments]
    seg_oi_rows = []; all_other_row = None
    for r in range(1, ws_b.max_row + 1):
        v = ws_b.cell(r, 1).value
        if not isinstance(v, str):
            continue
        vl = v.lower().strip()
        if metric not in vl or 'margin' in vl or 'total' in vl:
            continue
        if vl.startswith('all other') and metric in vl:
            all_other_row = r
        elif any(vl.startswith(nm) for nm in seg_names):
            seg_oi_rows.append(r)

    if not seg_oi_rows:
        print(f"{ticker}: reportable_segments configured but no segment {metric} rows found on Build tab.")
        return 1

    # Period cols: every Model col 11-60 with a label AND segment OI present (hist + forecast).
    period_cols = []
    for c in range(11, 61):
        if ws_m.cell(3, c).value and any(isinstance(ws_b.cell(r, c).value, (int, float)) for r in seg_oi_rows):
            period_cols.append(c)

    # Periods explicitly accepted in config (documented one-time data quirks, e.g. Arm charge).
    accepted_periods = {e.get('period') for e in (getattr(cfg.time_axis, 'accepted_hist_fails', None) or [])}

    fails = []; warns = []; oks = 0; accepted = []
    print(f"\n{'='*96}\nSEGMENT-OI -> CONSOLIDATED TIE AUDIT (#13, reportable segments) -- {ticker}\n{'='*96}")
    print(f"  Segment OI rows: {seg_oi_rows}  All-Other row: {all_other_row}  Tie target: Model r{tie_row}")
    print(f"{'Period':<14} {'Sum seg OI':>14} {'All Other':>12} {'Bottom-up':>14} {'Model r'+str(tie_row):>14} {'Delta':>10} {'Status':<10}")
    print('-' * 96)
    for c in period_cols:
        lbl = ws_m.cell(3, c).value
        seg_sum = sum(ws_b.cell(r, c).value or 0 for r in seg_oi_rows)
        allo = (ws_b.cell(all_other_row, c).value or 0) if all_other_row else 0
        bottom_up = seg_sum + allo
        consol = ws_m.cell(tie_row, c).value
        if consol is None or consol == 0:
            continue
        d = (bottom_up - consol) / abs(consol)
        if abs(d) > 0.02 and str(lbl) in accepted_periods:
            status = 'ACCEPTED'; accepted.append((lbl, d))   # documented one-time hist quirk
        elif abs(d) > 0.02:
            status = '** FAIL'; fails.append((lbl, d))
        elif abs(d) > 0.01:
            status = '* WARN'; warns.append((lbl, d))
        else:
            status = 'OK'; oks += 1
        print(f"{str(lbl):<14} {seg_sum:>14,.0f} {allo:>12,.0f} {bottom_up:>14,.0f} {consol:>14,.0f} {d:>+9.2%} {status}")
    print('-' * 96)
    print(f"\nSUMMARY: {len(fails)} FAIL(s), {len(warns)} WARN(s), {len(accepted)} ACCEPTED, {oks} OK")
    if accepted:
        print("  ACCEPTED (documented in config.accepted_hist_fails): " + ', '.join(str(p) for p, _ in accepted))
    return len(fails)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python audit_segment_tie.py <TICKER>"); sys.exit(2)
    sys.exit(1 if audit(sys.argv[1].upper()) > 0 else 0)
