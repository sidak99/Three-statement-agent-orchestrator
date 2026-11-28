"""audit_segment_profit_coverage.py — REQUIREMENT-DRIVEN segment operating-profit coverage gate.

Generic, company-agnostic (NO `if ticker ==`). Closes the hole that let MZTI ship with a
consolidated top-down margin while it discloses two reportable segments with materially
different operating margins (Retail ~21% vs Foodservice ~12%).

The rule [[feedback_segment_margin_build]] + [[feedback_segment_to_consolidated_tie]] says:
when a company discloses segment-level operating profit/margin, the model MUST build operating
profit bottom-up per segment (segment revenue x segment margin + corporate overhead), not plug a
single consolidated cogs%/ga%. The existing `audit_segment_tie` (#13) only VALIDATES a segment
profit build that already exists — it SKIPS silently when none is configured, so it cannot catch
the OMISSION. This gate is the missing assertion: if the disclosure is present (in the model's
Pasted_financials) but the config declares no segment-profit build, FAIL.

Detection (generic label scan of Pasted_financials):
  - >=2 distinct reportable segments each with a "<segment> operating income" row, AND
  - their operating margins differ by >= MATERIAL_SPREAD_BPS (default 300bps).
Config "has a segment-profit build" if ANY of:
  - cfg.reportable_segments populated (ASC-280 path, tied by audit_segment_tie), OR
  - any brand/geography/channel segment has ebitda_canalyst_row, ebitda_margin_canalyst_row,
    or a non-empty ebitda_margin_forecast_curve.

  material spread + NO build  -> FAIL
  >=2 segs, build present       -> OK
  >=2 segs, spread < threshold OR margins unparseable, no build -> WARN (single margin defensible)
  <2 disclosed segments         -> N/A

Usage: python audit_segment_profit_coverage.py <TICKER>
Prints `SUMMARY: N FAIL(s)` so validate_ticker's runner parses it; exits 1 when N>0.
"""
import sys
import re
import importlib
from pathlib import Path
from openpyxl import load_workbook

MATERIAL_SPREAD_BPS = 300   # segment op-margin spread above which a single consolidated margin is wrong

# Exclude consolidated/aggregate rows AND reporting-BASIS lines ("GAAP/Non-GAAP/Adjusted/Company
# reported/Guidance operating income|margin") that are NOT reportable segments — otherwise a
# GAAP-vs-non-GAAP margin gap would be mistaken for a segment-margin spread (false positive).
_EXCLUDE = ('total', 'consolidated', 'y/y', 'change in', 'all other', 'corporate', 'segment results',
            'segmented results', 'reportable', 'gaap', 'adjusted', 'reported', 'guidance', 'company',
            'pro forma', 'low -', 'high -', 'mid -', 'street', 'consensus', 'core ', 'underlying')
_INC = re.compile(r'^(.*?)\s+operating income\b', re.I)
_MGN = re.compile(r'^(.*?)\s+operating margin\b', re.I)


def _last_num(cells):
    vals = [c for c in cells if isinstance(c, (int, float))]
    return vals[-1] if vals else None


def _config_has_segment_profit_build(cfg) -> list:
    """Return the list of config signals that indicate a per-segment operating-profit build."""
    signals = []
    if getattr(cfg, 'reportable_segments', None):
        signals.append('reportable_segments')
    segs = (getattr(cfg, 'brand_segments', None) or []) + \
           (getattr(cfg, 'geography_segments', None) or []) + \
           (getattr(cfg, 'channel_segments', None) or [])
    for s in segs:
        if getattr(s, 'ebitda_canalyst_row', 0) or getattr(s, 'ebitda_margin_canalyst_row', 0) \
                or getattr(s, 'ebitda_margin_forecast_curve', None):
            signals.append(f'segment "{getattr(s, "name", "?")}" Adj-EBITDA build')
        # GAAP operating-income segment build (segment_oi_up) — MZTI 2026-06-09.
        if getattr(s, 'oi_canalyst_row', 0) or getattr(s, 'oi_margin_canalyst_row', 0) \
                or getattr(s, 'oi_margin_forecast_curve', None):
            signals.append(f'segment "{getattr(s, "name", "?")}" operating-income build')
    return signals


def _disclosed_segments(out_path: Path):
    """Generic label scan of Pasted_financials → {segment: margin} and {segment: op_income}."""
    wb = load_workbook(out_path, read_only=True, data_only=True)
    if 'Pasted_financials' not in wb.sheetnames:
        return {}, {}
    ws = wb['Pasted_financials']
    inc, mgn = {}, {}
    for row in ws.iter_rows(min_col=1, max_col=40, values_only=True):
        lab = row[0] if isinstance(row[0], str) else (row[1] if isinstance(row[1], str) else '')
        if not lab:
            continue
        ll = lab.lower().strip()
        if any(x in ll for x in _EXCLUDE):
            continue
        mm = _MGN.match(ll)
        if mm:
            mgn.setdefault(mm.group(1).strip(), _last_num(row[2:]))
            continue
        mi = _INC.match(ll)
        if mi and 'margin' not in ll:
            inc.setdefault(mi.group(1).strip(), _last_num(row[2:]))
    wb.close()
    return inc, mgn


def audit(ticker: str) -> int:
    config_path = Path(__file__).resolve().parent / 'config_examples'
    sys.path.insert(0, str(config_path))
    sys.path.append(str(Path(__file__).resolve().parent))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG

    print(f"\n{'='*88}\nSEGMENT OPERATING-PROFIT COVERAGE -- {ticker}\n{'='*88}")

    out_path = Path(str(cfg.identity.output_path))
    if not out_path.exists():
        print(f"  [N/A] model workbook not found ({out_path.name}); build first.")
        print(f"\nSUMMARY: 0 FAIL(s)")
        return 0

    inc, mgn = _disclosed_segments(out_path)
    segs = [s for s in inc if inc[s] is not None]
    print(f"  Disclosed reportable segments (Pasted_financials): {segs or 'none'}")

    if len(segs) < 2:
        print(f"  [N/A] fewer than 2 reportable segments disclosed — single consolidated margin is fine.")
        print(f"\nSUMMARY: 0 FAIL(s)")
        return 0

    # margin spread (normalise: stored as 0.21 or 21.0)
    def _norm(v):
        return v * 100 if (v is not None and abs(v) <= 1.5) else v
    margins = {s: _norm(mgn.get(s)) for s in segs if mgn.get(s) is not None}
    spread_bps = None
    if len(margins) >= 2:
        spread_bps = (max(margins.values()) - min(margins.values())) * 100
        print(f"  Segment operating margins: " +
              ", ".join(f"{s} {margins[s]:.1f}%" for s in margins) +
              f"  -> spread {spread_bps:.0f}bps")

    build_signals = _config_has_segment_profit_build(cfg)
    if build_signals:
        print(f"  [OK] config declares a per-segment operating-profit build via: {', '.join(build_signals)}")
        print(f"\nSUMMARY: 0 FAIL(s)")
        return 0

    # No segment-profit build configured.
    if spread_bps is not None and spread_bps >= MATERIAL_SPREAD_BPS:
        print(f"\nSUMMARY: 1 FAIL(s)")
        print(f"  ** FAIL: {len(segs)} reportable segments disclosed with operating margins spanning "
              f"{spread_bps:.0f}bps (>= {MATERIAL_SPREAD_BPS}bps), but the config builds NO per-segment "
              f"operating profit — margins are plugged top-down (single cogs%/ga%), hiding the mix. "
              f"Add reportable_segments OR per-segment ebitda_margin_forecast_curve and tie via "
              f"audit_segment_tie (per feedback_segment_margin_build). (MZTI-class defect.)")
        return 1

    # >=2 segments but margins close / unparseable — single margin defensible, but flag.
    print(f"\nSUMMARY: 0 FAIL(s)")
    print(f"  * WARN: {len(segs)} segments disclosed but margin spread "
          f"{'<%dbps' % MATERIAL_SPREAD_BPS if spread_bps is not None else 'unparseable'} — a single "
          f"consolidated margin is defensible; consider a segment build if the spread widens.")
    return 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("usage: python audit_segment_profit_coverage.py <TICKER>")
        sys.exit(2)
    sys.exit(1 if audit(sys.argv[1].upper()) > 0 else 0)
