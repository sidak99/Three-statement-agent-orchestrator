"""audit_methodology_freshness.py — detect stale methodology numbers vs live model.

Built 2026-05-21 in response to HUBS critique iterations 3/5/6/9/10/11 all flagging the
SAME failure pattern: methodology .md cites numbers that no longer match the live workbook
because rebuild changed the model but methodology wasn't fully re-synced. 350+ line .md
is too large to hand-resync per iteration without leaving stale references somewhere.

G12 gate per [[feedback-strict-audit-pipeline]]: methodology MUST tie live model within
tolerance on every numerical claim that has a live audit counterpart.

Approach:
  1. Parse methodology markdown tables (look for FY26-FY31 row labels).
  2. For each table row, identify metric by header column (NI, EBITDA, EPS, Revenue, FCF, shares).
  3. Pull live value from Model workbook (r125 NI, r130 cons NI, r70 EBITDA, r194 FCF, r253 shares).
  4. Diff: FAIL if abs(meth - live) / live > tolerance.
  5. Also extract prose claims like "FY31 EPS +10.0%" and "51.633M shares".

Usage:
  python audit_methodology_freshness.py <TICKER>

Exit 0 = PASS (all methodology numbers tie live within tolerance).
Exit 1 = FAIL (drift detected; methodology needs resync).
"""
from __future__ import annotations
import sys
import re

# Force UTF-8 stdout (Windows cp1252 fails on Unicode arrows etc).
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
import importlib.util
from pathlib import Path
from openpyxl import load_workbook

REPO = Path(__file__).resolve().parent

# Tolerance for declaring drift (absolute % difference)
TOL_DOLLAR_PCT = 1.5   # methodology $ amount must tie live within ±1.5%
TOL_PCT_BPS = 50       # methodology % delta must tie live within ±50bps
TOL_SHARE_PCT = 1.0    # methodology share count within ±1.0%


def load_config(ticker: str):
    path = REPO / 'config_examples' / f'{ticker.lower()}_config.py'
    if not path.exists():
        raise FileNotFoundError(f"Config not found: {path}")
    sys.path.insert(0, str(REPO))
    spec = importlib.util.spec_from_file_location(f'{ticker.lower()}_config', path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.CONFIG


def build_live_values(ws, ticker: str, cfg=None) -> dict:
    """Pull live Model tab values for FY26-FY31."""
    # Locate FY cols by label scan
    fy_cols = {}
    for c in range(55, 80):
        label = ws.cell(3, c).value
        if isinstance(label, str) and label.upper().startswith('FY'):
            # E.g., 'FY2026E', 'FY2031E', 'FY2025'
            m = re.match(r'FY(\d{4})E?', label.upper())
            if m:
                fy_cols[int(m.group(1))] = c

    # Also Q1 actual col (typically last quarterly hist col)
    q1_actual_col = None
    for c in range(28, 50):
        label = ws.cell(3, c).value
        if isinstance(label, str) and 'Q1' in label.upper() and '26' in label:
            q1_actual_col = c
            break

    live = {}
    # 2026-06-04: FCF row must match audit_va_consensus_delta's basis logic — r191
    # (FCFF ex-SBC) when cfg.consensus.fcf_basis == 'pre_sbc', else r197 (incl SBC).
    # The old hardcoded 194 is the GUIDANCE row in the C.51 layout (empty for most
    # tickers), which silently disabled every mine-FCF check.
    _fcf_row = 197
    if cfg is not None and getattr(getattr(cfg, 'consensus', None), 'fcf_basis', 'post_sbc') == 'pre_sbc':
        _fcf_row = 191
    # Standard metric rows
    METRIC_ROWS = {
        'revenue': 232,        # data layer revenue (display r10)
        'ebitda': 70,          # Adj EBITDA
        'ebit': 91,            # Adj EBIT
        'ni': 125,             # Adj NI
        'eps': 129,            # Adj EPS Diluted
        'fcf': _fcf_row,       # basis-aware (matches audit_va_consensus_delta)
        'shares': 253,         # Adj WAD
    }
    CONS_ROWS = {
        'revenue': 17,
        'ebitda': 77,
        'ebit': 98,
        'ni': 130,
        'gp': 35,
        # eps + fcf cons deliberately NOT read from workbook rows — layouts vary
        # (ETSY r196 is 'EBITDA to FCF conversion', a ratio). They come from
        # cfg.consensus.values below, the authoritative source.
    }

    for fy, col in fy_cols.items():
        for metric, r in METRIC_ROWS.items():
            v = ws.cell(r, col).value
            if isinstance(v, (int, float)):
                live[f'{metric}_FY{fy}'] = v
        for metric, r in CONS_ROWS.items():
            v = ws.cell(r, col).value
            if isinstance(v, (int, float)):
                live[f'cons_{metric}_FY{fy}'] = v

    # Also load Q-level + H-level data for per-period methodology tables (2026-05-22)
    # Scan all quarterly + semi-annual cols
    for c in range(8, 60):
        label = ws.cell(3, c).value
        if not isinstance(label, str):
            continue
        # Match 'Q1-2026', 'Q2-2026E', 'H1-2026', 'H1-2026E'
        q_m = re.match(r'Q([1-4])-(\d{4})E?', label)
        h_m = re.match(r'H([12])-(\d{4})E?', label)
        if q_m:
            key_prefix = f'Q{q_m.group(1)}_FY{q_m.group(2)}'
        elif h_m:
            key_prefix = f'H{h_m.group(1)}_FY{h_m.group(2)}'
        else:
            continue
        for metric, r in METRIC_ROWS.items():
            v = ws.cell(r, c).value
            if isinstance(v, (int, float)):
                live[f'{metric}_{key_prefix}'] = v
        for metric, r in CONS_ROWS.items():
            v = ws.cell(r, c).value
            if isinstance(v, (int, float)):
                live[f'cons_{metric}_{key_prefix}'] = v

    # 2026-06-04: consensus values from CONFIG (authoritative — the workbook cons cells
    # reference these; workbook row positions vary by sector/layout). Overlays the
    # workbook-derived cons values and fills eps/fcf which have no stable cons row.
    if cfg is not None and getattr(getattr(cfg, 'consensus', None), 'values', None):
        from openpyxl.utils import column_index_from_string
        CONS_METRIC_ALIAS = {'adj_ni': 'ni', 'adj_ebitda': 'ebitda', 'adj_ebit': 'ebit',
                             'gross_profit': 'gp'}
        for (metric, col), v in cfg.consensus.values.items():
            if not isinstance(v, (int, float)):
                continue
            mkey = CONS_METRIC_ALIAS.get(metric, metric)
            try:
                ci = column_index_from_string(col)
            except Exception:
                continue
            label = ws.cell(3, ci).value
            if not isinstance(label, str):
                continue
            lab = label.strip().upper()
            q_m = re.match(r'Q([1-4])-(\d{4})E?', lab)
            h_m = re.match(r'H([12])-(\d{4})E?', lab)
            f_m = re.match(r'FY(\d{4})E?', lab)
            if q_m:
                suffix = f'Q{q_m.group(1)}_FY{q_m.group(2)}'
            elif h_m:
                suffix = f'H{h_m.group(1)}_FY{h_m.group(2)}'
            elif f_m:
                suffix = f'FY{f_m.group(1)}'
            else:
                continue
            live[f'cons_{mkey}_{suffix}'] = v

    # Q1 actual share count
    if q1_actual_col is not None:
        v = ws.cell(253, q1_actual_col).value
        if isinstance(v, (int, float)):
            live['shares_Q1_actual'] = v

    # Live audit summary counts (run audit_va_consensus_delta and parse)
    import subprocess
    try:
        r = subprocess.run(
            ['python', str(REPO / 'audit_va_consensus_delta.py'), ticker],
            capture_output=True, text=True, timeout=60
        )
        # 2026-06-04 bugfix: SUMMARY is no longer the last stdout line (an artifact-write
        # line '[va_delta_check] Wrote ...' was appended after it), which silently disabled
        # every prose count-check fleet-wide ("Checks run: 0"). Scan all lines in reverse.
        for line in (r.stdout or '').splitlines()[::-1]:
            m = re.search(r'SUMMARY:\s*(\d+)\s*FAIL.*?(\d+)\s*WARN.*?(\d+)\s*OK', line)
            if m:
                live['va_cons_FAILs'] = int(m.group(1))
                live['va_cons_WARNs'] = int(m.group(2))
                live['va_cons_OKs'] = int(m.group(3))
                break
    except Exception:
        pass

    # 2026-05-28 (calibration gap fix): also run audit_model_comprehensive and parse
    # its SUMMARY line. Critiques on KTB/WWW/SPOT surfaced briefs claiming "0 FAIL"
    # on comprehensive when the live audit had different counts post-rebuild.
    try:
        r = subprocess.run(
            ['python', str(REPO / 'audit_model_comprehensive.py'), ticker],
            capture_output=True, text=True, timeout=120
        )
        # comprehensive summary line is "SUMMARY: X FAIL, Y OK" (no WARN)
        for line in (r.stdout or '').splitlines()[::-1]:
            m = re.search(r'SUMMARY:\s*(\d+)\s*FAIL.*?(\d+)\s*OK', line)
            if m:
                live['comp_FAILs'] = int(m.group(1))
                live['comp_OKs'] = int(m.group(2))
                break
    except Exception:
        pass

    # 2026-05-28: live DCF C49 implied price + spot price + upside (catches "$72 vs
    # live $163" stale PPS claims like the MNDY critique surfaced).
    if 'DCF' in ws.parent.sheetnames:
        dcf = ws.parent['DCF']
        for tag, r, c in (('dcf_implied_pps', 49, 3), ('dcf_spot', 50, 3), ('dcf_upside', 51, 3)):
            v = dcf.cell(r, c).value
            if isinstance(v, (int, float)):
                live[tag] = v

    return live


def extract_methodology_tables(text: str) -> list[dict]:
    """Parse markdown tables from methodology. Returns list of {fy, metric_value_pairs}."""
    tables = []
    lines = text.split('\n')
    last_heading = ''
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith('#'):
            # Track the nearest preceding section heading (period fallback for
            # metric-as-row tables, e.g. '### FY26 Base position').
            last_heading = line
            i += 1
            continue
        if not (line.startswith('|') and line.endswith('|')):
            i += 1
            continue
        # Possible table start. Look for separator row.
        if i + 1 < len(lines) and re.match(r'^\|[\s\-:|]+\|$', lines[i + 1].strip()):
            # Header row
            headers = [h.strip() for h in line.strip('|').split('|')]
            # Data rows
            j = i + 2
            rows = []
            while j < len(lines) and lines[j].strip().startswith('|'):
                cells = [c.strip() for c in lines[j].strip().strip('|').split('|')]
                if len(cells) == len(headers):
                    rows.append(dict(zip(headers, cells)))
                j += 1
            tables.append({'headers': headers, 'rows': rows, 'start_line': i,
                           'heading': last_heading})
            i = j
        else:
            i += 1
    return tables


def parse_dollar_value(s: str) -> float | None:
    """Parse strings like '$694.1M', '+$2.5M', '-$60M', '$1,439.4M'."""
    if not s:
        return None
    m = re.search(r'([+\-]?)\$?([0-9,]+(?:\.\d+)?)\s*M?', s.replace(',', ''))
    if not m:
        return None
    sign = -1.0 if m.group(1) == '-' else 1.0
    try:
        return sign * float(m.group(2))
    except ValueError:
        return None


def parse_pct_value(s: str) -> float | None:
    """Parse '+2.3%', '-5.8%', '-1.2%', 'WARN'. Returns percentage as decimal (e.g. 2.3 → 2.3)."""
    if not s:
        return None
    m = re.search(r'([+\-]?)([0-9]+(?:\.\d+)?)\s*%', s)
    if not m:
        return None
    sign = -1.0 if m.group(1) == '-' else 1.0
    try:
        return sign * float(m.group(2))
    except ValueError:
        return None


def parse_share_value(s: str) -> float | None:
    """Parse '51.633M', '52.578M', '49.918M'."""
    if not s:
        return None
    m = re.search(r'([0-9]+(?:\.\d+)?)\s*M', s)
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def main():
    if len(sys.argv) < 2:
        print("Usage: python audit_methodology_freshness.py <TICKER>")
        sys.exit(1)
    ticker = sys.argv[1].upper()

    try:
        config = load_config(ticker)
    except Exception as e:
        print(f"FAIL: cannot load config for {ticker}: {e}")
        sys.exit(1)

    output_path = Path(config.identity.output_path)
    meth_path = output_path.parent / f'{ticker}_methodology.md'
    if not meth_path.exists():
        print(f"FAIL: methodology not found at {meth_path}")
        sys.exit(1)

    print("=" * 88)
    print(f"METHODOLOGY FRESHNESS AUDIT -- {ticker}")
    print(f"  Methodology: {meth_path}")
    print(f"  Workbook:    {output_path}")
    print("=" * 88)

    wb = load_workbook(str(output_path), data_only=True)
    ws = wb['Model']
    live = build_live_values(ws, ticker, config)

    meth_text = meth_path.read_text(encoding='utf-8', errors='replace')
    tables = extract_methodology_tables(meth_text)

    fails = []
    warns = []
    checks = 0

    # ---------- Table-based check ----------
    # Map header keywords to (metric, comparison_type)
    METRIC_KEYWORDS = {
        'adj ni': 'ni', 'adj net income': 'ni', 'net income': 'ni',
        'ebitda': 'ebitda', 'adj ebitda': 'ebitda',
        'ebit': 'ebit', 'adj ebit': 'ebit', 'op margin': 'op_margin',
        'revenue': 'revenue',
        'eps': 'eps',
        'fcf': 'fcf', 'adj fcf': 'fcf',
        'shares': 'shares', 'wad': 'shares',
    }

    for t in tables:
        heading_lower = t.get('heading', '').lower()
        # Iteration-log tables deliberately preserve historical numbers — skip.
        if 'iteration log' in heading_lower:
            continue
        # Track-record tables are GUIDE-vs-ACTUAL by nature (guide-mid ≠ live actual by design —
        # that gap IS the beat being documented), so their cells are NOT model claims to drift-check.
        # (2026-06-11: a verified RBLX guide-vs-actual table false-flagged 5 "EBITDA drift" items —
        # the audit read guide-mids 30/35/−43 + actuals 58/18.8 as competing model-EBITDA claims.)
        if 'track record' in heading_lower or 'guide-vs-actual' in heading_lower or 'guide vs actual' in heading_lower:
            continue
        headers = [h.lower() for h in t['headers']]
        # First col is usually FY label
        first_col = headers[0] if headers else ''
        # 2026-06-04: metric-as-row layout support. Docs commonly use
        # '| Quarter | Metric | My | Cons | Δ% |' or '| Line | Guide | Cons | My Base | vs cons |'
        # — the metric lives in a CELL, not the column header, so the header-keyword
        # path parsed nothing ("Checks run: 0" fleet-wide).
        metric_col = None
        for h in t['headers']:
            if h.strip().lower() in ('metric', 'line', 'item'):
                metric_col = h
                break
        # Period fallback from the section heading (e.g. '### FY26 Base position')
        heading_fy = None
        hm = re.search(r'FY(\d{2,4})\b', t.get('heading', ''))
        if hm:
            s = hm.group(1)
            heading_fy = int(s if len(s) == 4 else f'20{s}')
        for row in t['rows']:
            # Find FY or Q1-4 label in first column
            period_label = row.get(t['headers'][0], '')
            # Match FY26, FY2026, Q1-26, Q2-26E, H1-26, etc.
            fy_match = re.search(r'FY(\d{2,4})', period_label)
            q_match = re.search(r'Q([1-4])[-\s](\d{2,4})', period_label)
            h_match = re.search(r'H([12])[-\s](\d{2,4})', period_label)
            if fy_match:
                fy_str = fy_match.group(1)
                fy = int(fy_str if len(fy_str) == 4 else f'20{fy_str}')
                period_kind = 'FY'
                period_q = None
            elif q_match:
                period_kind = 'Q'
                period_q = int(q_match.group(1))
                fy_str = q_match.group(2)
                fy = int(fy_str if len(fy_str) == 4 else f'20{fy_str}')
            elif h_match:
                period_kind = 'H'
                period_q = int(h_match.group(1))
                fy_str = h_match.group(2)
                fy = int(fy_str if len(fy_str) == 4 else f'20{fy_str}')
            elif metric_col and heading_fy:
                # metric-as-row table with the period in the section heading
                period_kind, period_q, fy = 'FY', None, heading_fy
            else:
                continue
            if fy < 2024 or fy > 2032:
                continue

            # metric from the Metric/Line/Item cell (metric-as-row layout)
            row_metric = None
            if metric_col:
                cell_metric = (row.get(metric_col) or '').lower()
                for kw, m in METRIC_KEYWORDS.items():
                    if kw in cell_metric:
                        row_metric = m
                        break

            for col_label, cell_val in row.items():
                if col_label == t['headers'][0] or (metric_col and col_label == metric_col):
                    continue
                col_lower = col_label.lower()
                # Detect metric by header keyword
                metric = None
                for kw, m in METRIC_KEYWORDS.items():
                    if kw in col_lower:
                        metric = m
                        break
                if metric:
                    # header-keyword layout (original path)
                    is_cons = 'cons' in col_lower
                    is_delta_pct = 'δ' in col_lower.lower() or 'gap' in col_lower or 'vs' in col_lower or 'delta' in col_lower
                    if '%' in col_lower or is_delta_pct:
                        is_delta_pct = True
                elif row_metric:
                    # metric-as-row layout: classify the column's ROLE instead
                    metric = row_metric
                    if ('δ' in col_lower or 'delta' in col_lower or 'gap' in col_lower
                            or 'vs' in col_lower or col_lower.strip() in ('δ%', '%')):
                        is_cons, is_delta_pct = False, True
                    elif 'cons' in col_lower:
                        is_cons, is_delta_pct = True, False
                    elif any(k in col_lower for k in ('my', 'mine', 'model')):
                        is_cons, is_delta_pct = False, False
                    else:
                        continue  # Guide / Status / Rationale — no live counterpart
                else:
                    continue

                # Parse value from cell
                if '%' in cell_val or '+' in cell_val or 'bps' in cell_val.lower():
                    meth_val = parse_pct_value(cell_val)
                    val_type = 'pct'
                elif 'M' in cell_val and '$' not in cell_val and metric == 'shares':
                    meth_val = parse_share_value(cell_val)
                    val_type = 'shares'
                else:
                    meth_val = parse_dollar_value(cell_val)
                    val_type = 'dollar'

                if meth_val is None:
                    continue

                # Get live value — use period_kind/period_q to construct correct key
                if period_kind == 'FY':
                    key_suffix = f'FY{fy}'
                elif period_kind == 'Q':
                    key_suffix = f'Q{period_q}_FY{fy}'
                elif period_kind == 'H':
                    key_suffix = f'H{period_q}_FY{fy}'
                else:
                    key_suffix = f'FY{fy}'

                live_key_metric = f'{"cons_" if is_cons else ""}{metric}_{key_suffix}'
                live_val = live.get(live_key_metric)
                if metric == 'shares':
                    live_val = live.get(f'shares_{key_suffix}')

                period_label_display = key_suffix.replace('_FY', '-FY')

                if val_type == 'pct' and is_delta_pct:
                    # Compute live delta pct
                    mine = live.get(f'{metric}_{key_suffix}')
                    cons = live.get(f'cons_{metric}_{key_suffix}')
                    if isinstance(mine, (int, float)) and isinstance(cons, (int, float)) and cons:
                        live_delta_pct = (mine / cons - 1) * 100
                        gap_bps = abs(meth_val - live_delta_pct) * 100  # bps
                        checks += 1
                        if gap_bps > TOL_PCT_BPS:
                            fails.append(
                                f"{period_label_display} {metric.upper()} delta% in table: meth={meth_val:+.1f}% "
                                f"vs live={live_delta_pct:+.1f}% (gap {gap_bps:.0f}bps > {TOL_PCT_BPS})"
                            )
                elif val_type == 'dollar' and live_val:
                    gap_pct = abs(meth_val - live_val) / live_val * 100
                    checks += 1
                    if gap_pct > TOL_DOLLAR_PCT:
                        fails.append(
                            f"{period_label_display} {metric.upper()} {'cons' if is_cons else 'mine'} $: meth=${meth_val:.1f}M "
                            f"vs live=${live_val:.1f}M (gap {gap_pct:.1f}% > {TOL_DOLLAR_PCT}%)"
                        )
                elif val_type == 'shares' and live_val:
                    gap_pct = abs(meth_val - live_val) / live_val * 100
                    checks += 1
                    if gap_pct > TOL_SHARE_PCT:
                        fails.append(
                            f"{period_label_display} shares: meth={meth_val:.3f}M vs live={live_val:.3f}M "
                            f"(gap {gap_pct:.2f}% > {TOL_SHARE_PCT}%)"
                        )

    # ---------- Prose-based checks ----------
    # 1. FAIL/WARN count claims: "X FAILs + Y WARNs" or "X FAILs / Y WARNs"
    # Skip iteration log section (historical entries deliberately preserve old counts).
    if 'va_cons_FAILs' in live and 'va_cons_WARNs' in live:
        # Find iteration log section to exclude
        iter_log_match = re.search(r'(?im)^##\s*Iteration log\b', meth_text)
        iter_log_start = iter_log_match.start() if iter_log_match else len(meth_text)
        scan_text = meth_text[:iter_log_start]
        # 2026-06-04: allow short filler between FAIL and the separator, and ',' as a
        # separator — catches "4 FAIL comp / 19 WARN va_cons" and "0 FAILs, all 22 WARNs".
        # Context guard: only compare claims that are ABOUT va_cons — a "0 FAIL, 2 WARN"
        # describing audit_dcf_scenarios (GTLB line 54) is not va drift. If the ±120-char
        # context names a DIFFERENT audit and never mentions va/cons, skip it.
        OTHER_AUDIT_RE = re.compile(
            r'(?i)dcf_scenarios|model_build_wiring|guidance_sanity|archetype|'
            r'assumption_sanity|stage_sequence|kpi_coverage|segment_tie|audit_summary|'
            r'build_tab_structure|comprehensive|integrity')
        for m in re.finditer(r'(\d+)\s*FAILs?[^/\n]{0,16}?[+/,]\s*(?:all\s*)?(\d+)\s*WARNs?', scan_text):
            # Same-line context only — a multi-audit gates table has va_consensus on the
            # adjacent row, so a wider window would defeat the guard.
            ls = scan_text.rfind('\n', 0, m.start()) + 1
            le = scan_text.find('\n', m.end())
            ctx = scan_text[ls:le if le != -1 else len(scan_text)]
            if OTHER_AUDIT_RE.search(ctx) and not re.search(r'(?i)va[_\s-]|consensus|cons\b', ctx):
                continue
            meth_fails, meth_warns = int(m.group(1)), int(m.group(2))
            checks += 1
            if meth_fails != live['va_cons_FAILs'] or meth_warns != live['va_cons_WARNs']:
                fails.append(
                    f"Claim '{m.group(0)}' but live audit: {live['va_cons_FAILs']} FAIL "
                    f"+ {live['va_cons_WARNs']} WARN"
                )

    # 1b. (2026-05-28 calibration fix) audit_model_comprehensive count claims
    # ("X FAIL / Y OK" or "X FAILs + Y OK" patterns near a 'comprehensive' or 'integrity' label).
    # WWW critique flagged "Methodology claims 0 FAIL CF Check but live = 7 FAIL".
    if 'comp_FAILs' in live and 'comp_OKs' in live:
        scan_text_local = scan_text if 'scan_text' in locals() else meth_text
        # Match "comprehensive...X FAIL...Y OK" — case-insensitive, allow up to 60 chars between
        for m in re.finditer(
            r'(?is)(?:audit_model_comprehensive|comprehensive[\s_-]*audit|integrity)\b.{0,80}?(\d+)\s*FAILs?\s*[+/]\s*(\d+)\s*OK',
            scan_text_local
        ):
            meth_fails, meth_oks = int(m.group(1)), int(m.group(2))
            checks += 1
            if meth_fails != live['comp_FAILs']:
                fails.append(
                    f"Claim 'comprehensive {meth_fails} FAIL / {meth_oks} OK' but live audit: "
                    f"{live['comp_FAILs']} FAIL / {live['comp_OKs']} OK"
                )

    # 2. Share count Q1 actual claims (e.g. "52.578M", "52.6M")
    # Must be at word boundary (no $ prefix) to avoid matching $197.003M as 97.003M shares.
    # Exclude iteration log section (historical claims OK to be stale).
    if 'shares_Q1_actual' in live:
        q1_shares = live['shares_Q1_actual']
        # Require leading whitespace/= (not $ digit) and contextual "share" / "WAD" / "shares" within 30 chars
        # 2026-06-01 bugfix: use scan_text_local (scan_text is only assigned when an iteration-log
        # marker exists; auto-rendered briefs lack it -> UnboundLocalError). scan_text_local falls
        # back to meth_text.
        for m in re.finditer(r'(?:^|[\s=])(\d{2}\.\d{2,3})\s*M\b(?![A-Za-z])', scan_text_local, re.MULTILINE):
            # Look in surrounding +/-30 chars for Q1-26 share context specifically.
            # Other share counts (FY31, etc.) handled by table-based checks.
            start = max(0, m.start() - 30)
            end = min(len(meth_text), m.end() + 30)
            context = meth_text[start:end].lower()
            if 'q1' not in context:
                continue
            if not any(k in context for k in ['share', 'wad', 'diluted', 'q1-26', 'q1 26']):
                continue
            meth_val = float(m.group(1))
            # Sanity: share counts typically 40-100M for tech mid-caps
            if meth_val < 30 or meth_val > 200:
                continue
            gap_pct = abs(meth_val - q1_shares) / q1_shares * 100
            checks += 1
            if gap_pct > TOL_SHARE_PCT:
                fails.append(
                    f"Q1-26 shares prose: meth={meth_val:.3f}M vs live={q1_shares:.3f}M "
                    f"(gap {gap_pct:.2f}%) -- context: '...{meth_text[start:end].strip()[:60]}...'"
                )

    # 3. (2026-06-15) GENERIC prose CELL-CITATION drift — "rNNN <COL> = <value>".
    # The recurring methodology-drift class: a prose bullet cites a specific model cell by
    # row+column (e.g. "r129 BM = 18.17", "r191 BM = 18,365") that goes stale after a config
    # recalibration while the table/count checks pass (UNH 2026-06-15: a stale "r129 BM = 18.17"
    # survived THREE critique cycles because the freshness gate only scanned tables + counts, not
    # prose cell-claims). This scans every "r<row> <LETTERS> = <number>" claim, resolves the
    # column letters to a Model column, reads the live cell, and flags a mismatch. SKIPS
    # before->after history ("18.17 -> 18.26", "was 18.17") and ratio/%-suffixed claims.
    from openpyxl.utils import column_index_from_string as _ci
    _cellclaim = re.compile(r'\br(\d{2,3})\s+([A-Z]{1,2})\s*=\s*\$?(\d[\d,]*\.?\d*)')
    for m in _cellclaim.finditer(meth_text):
        row, col_letters, valstr = int(m.group(1)), m.group(2), m.group(3)
        # skip before->after history: an arrow or "was" adjacent to the claim
        tail = meth_text[m.end():m.end() + 6]
        head = meth_text[max(0, m.start() - 14):m.start()].lower()
        if '->' in tail or '→' in tail or 'was ' in head:
            continue
        # skip %-suffixed (it's a ratio claim, handled elsewhere)
        if meth_text[m.end():m.end() + 2].lstrip().startswith('%'):
            continue
        try:
            ccol = _ci(col_letters)
        except Exception:
            continue
        if ccol > ws.max_column:
            continue
        live_cell = ws.cell(row, ccol).value
        if not isinstance(live_cell, (int, float)):
            continue
        meth_val = float(valstr.replace(',', ''))
        # plausibility: only compare when same order of magnitude (avoid matching a coincidental
        # rNNN COL token against an unrelated number); require live within 0.5x-2x of claimed.
        if live_cell == 0 or not (0.5 <= abs(meth_val) / max(abs(live_cell), 1e-9) <= 2.0):
            continue
        gap_pct = abs(meth_val - live_cell) / max(abs(live_cell), 1e-9) * 100
        checks += 1
        # tight tolerance for an explicit cell citation: 0.3% (catches 18.17 vs 18.267 = 0.53%)
        if gap_pct > 0.3:
            fails.append(
                f"prose cell-claim 'r{row} {col_letters} = {valstr}' but live cell = "
                f"{live_cell:,.3f} (gap {gap_pct:.2f}%) -- context: '...{meth_text[max(0,m.start()-20):m.end()+10].strip()[:70]}...'"
            )

    # ---------- Report ----------
    print(f"\nChecks run: {checks}")
    print(f"Drift items: {len(fails)}")
    print()
    if fails:
        print("FAIL -- methodology drift detected:")
        for f in fails:
            print(f"  - {f}")
        print()
        print("Fix: re-sync methodology to live audit values. Run this audit again until 0 drift.")
        sys.exit(1)
    else:
        print("PASS -- methodology numbers tie live model within tolerance.")
        sys.exit(0)


if __name__ == '__main__':
    main()
