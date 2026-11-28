"""audit_build_tab_structure.py — L3 structural audit for the Build tab.

Defense-in-depth layer L3 (per MODEL_BUILD_DEFENSE_IN_DEPTH.md). Catches the NVDA
defect class surfaced 2026-05-29: forecast assumption cells not in red font + not
in dedicated assumption lines + audit_format_colors.py didn't cover Build tab
forecast-input convention.

Checks (per Sid's documented format convention in audit_format_colors.py header):
  1. STRUCTURE — each forecast assumption has its own dedicated row with a label
     in col A. No inline-multiple-assumptions per row.
  2. FORECAST-INPUT COLOR — hardcoded numeric cells in forecast cols on assumption
     rows MUST be RED (#C00000 or 00FF0000 close range). This is THE convention.
  3. FORMULA COLOR — cells containing '=' formulas (computation rows) MUST be
     BLACK (#000000) — not red, not blue.
  4. HEADER BOLD — section-header rows (named "Cost % of revenue", "Balance
     sheet drivers", "Capital allocation", etc.) MUST be bold.
  5. ORPHAN CHECK — every assumption row (red-input row) MUST have a label that
     a Model-tab wire function references (via label_rows lookup in
     consumer_brand wire function).

Emits <TICKER>_build_structure_check.json + exits non-zero on FAIL.

Usage: python audit_build_tab_structure.py <TICKER>
"""
from __future__ import annotations

import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

REPO = Path(__file__).resolve().parent

# Accept multiple RED variants (Excel stores RGB slightly differently per save path)
RED_VARIANTS = {'C00000', 'FFC00000', 'FF0000', 'FFFF0000', 'CC0000', 'FFCC0000'}
BLACK_VARIANTS = {'000000', 'FF000000'}
BLUE_VARIANTS = {'0000FF', 'FF0000FF'}
GREEN_VARIANTS = {'008000', 'FF008000'}
ORANGE_VARIANTS = {'FFC000', 'FFFFC000'}


def _color_hex(cell):
    try:
        c = cell.font.color
        if c is None:
            return None
        rgb = c.rgb
        if isinstance(rgb, str):
            return rgb.upper()
    except Exception:
        pass
    return None


def _is_red(color):
    if color is None:
        return False
    return color[-6:] in {c[-6:] for c in RED_VARIANTS}


def _is_black(color):
    if color is None:
        return True  # default font is black per openpyxl
    return color[-6:] in {c[-6:] for c in BLACK_VARIANTS}


def _is_orange(color):
    if color is None:
        return False
    return color[-6:] in {c[-6:] for c in ORANGE_VARIANTS}


def _is_green(color):
    if color is None:
        return False
    return color[-6:] in {c[-6:] for c in GREEN_VARIANTS}


def _find_first_forecast_col(wb_values, cfg=None) -> int | None:
    """First forecast col detection. Two strategies:
      1. Config-driven: first_fcst = 10 + hist_periods_kept + 1 (robust — works for
         all tickers regardless of how period labels are formatted in row 3).
      2. Fallback: scan Model row 3 for first label containing 'E' (legacy).
    """
    if cfg is not None:
        try:
            hist_kept = cfg.time_axis.hist_periods_kept or 21
            return 10 + hist_kept + 1
        except Exception:
            pass
    ws = wb_values['Model']
    for c in range(11, 55):
        v = ws.cell(3, c).value
        if v and isinstance(v, str) and 'E' in v:
            return c
    return None


def audit(ticker: str) -> int:
    config_path = REPO / 'config_examples' / f'{ticker.lower()}_config.py'
    if not config_path.exists():
        print(f"[FAIL] config_examples/{ticker.lower()}_config.py not found")
        return 1
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(REPO / 'config_examples'))
    cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    cfg = cfg_mod.CONFIG
    wb_path = Path(str(cfg.identity.output_path))
    if not wb_path.exists():
        print(f"[FAIL] workbook not found: {wb_path}")
        return 1

    # Dual load — data_only=True for evaluated labels; data_only=False for fonts + formulas
    wb_v = openpyxl.load_workbook(wb_path, data_only=True)
    wb_f = openpyxl.load_workbook(wb_path, data_only=False)

    if 'Build' not in wb_f.sheetnames:
        print(f"[SKIP] no Build tab in {wb_path}")
        return 0

    first_fcst = _find_first_forecast_col(wb_v, cfg=cfg)
    if first_fcst is None:
        print(f"[FAIL] could not find first forecast col in Model row 3")
        return 1

    print(f"\n{'=' * 80}")
    print(f"BUILD TAB STRUCTURE AUDIT — {ticker}")
    print(f"  Workbook: {wb_path.name}")
    print(f"  First forecast col: {get_column_letter(first_fcst)} ({wb_v['Model'].cell(3, first_fcst).value})")
    print(f"{'=' * 80}\n")

    ws_b_v = wb_v['Build']
    ws_b_f = wb_f['Build']
    max_row = ws_b_f.max_row or 0

    fails = []
    warns = []
    oks = 0

    # 1. STRUCTURE + 2. FORECAST-INPUT COLOR + 3. FORMULA COLOR
    n_red_inputs = 0
    n_black_formulas = 0
    n_misformatted_inputs = []  # hardcoded number but NOT red
    n_misformatted_formulas = []  # formula but NOT black

    for r in range(1, min(max_row + 1, 200)):
        label = ws_b_v.cell(r, 1).value
        if not isinstance(label, str):
            continue
        vl = label.lower().strip()
        # Skip note/commentary rows
        if vl.startswith('note ') or vl.startswith('note:') or 'commentary' in vl:
            continue
        # Skip rows with no value in first forecast col
        cell_f = ws_b_f.cell(r, first_fcst)
        cell_v = ws_b_v.cell(r, first_fcst)
        sval = cell_v.value
        sformula = cell_f.value
        if sval is None or sval == '':
            continue
        color = _color_hex(cell_f)

        # Skip consensus / guidance rows — covered by audit_format_colors.py
        if 'consensus' in vl or 'guidance' in vl or 'vs cons' in vl or 'firm vs cons' in vl:
            continue

        # Header rows (rows in col-A that have a darker fill — section bands) are
        # bolded label-only rows; usually have None or text in forecast cols. Skip
        # if the forecast cell contains text (not a number/formula).
        if isinstance(sval, str):
            continue

        is_formula = isinstance(sformula, str) and sformula.startswith('=')
        is_hardcoded_number = isinstance(sval, (int, float)) and not is_formula

        if is_hardcoded_number:
            # This is a forecast INPUT — must be RED
            if _is_red(color):
                n_red_inputs += 1
                oks += 1
            else:
                n_misformatted_inputs.append({
                    'row': r, 'label': label[:60], 'col': get_column_letter(first_fcst),
                    'value': sval, 'actual_color': color or 'default(black)',
                    'expected': 'RED (#C00000)',
                })
        elif is_formula:
            # Computation cell — must be BLACK (or GREEN if cross-tab link)
            if _is_black(color) or _is_green(color):
                n_black_formulas += 1
                oks += 1
            elif _is_red(color):
                # Formula marked red is wrong (red = INPUT convention)
                n_misformatted_formulas.append({
                    'row': r, 'label': label[:60], 'col': get_column_letter(first_fcst),
                    'formula': str(sformula)[:50], 'actual_color': color,
                    'expected': 'BLACK (formula in computation row, not red INPUT)',
                })

    if n_misformatted_inputs:
        fails.append({
            'check': 'forecast_inputs_must_be_red',
            'description': 'Hardcoded numeric cells in forecast cols on Build tab must be RED (#C00000).',
            'n_violations': len(n_misformatted_inputs),
            'examples': n_misformatted_inputs[:8],
        })
    if n_misformatted_formulas:
        warns.append({
            'check': 'formula_cells_must_be_black',
            'description': 'Formula cells on Build tab must be BLACK (or GREEN for cross-tab refs), not RED.',
            'n_violations': len(n_misformatted_formulas),
            'examples': n_misformatted_formulas[:8],
        })

    # 3b. INLINE ASSUMPTION RATE CHECK — the NVDA defect class.
    # Forecast formulas like `=AB41*(1+1.02851)` have a hardcoded YoY growth rate
    # INSIDE the formula. The growth rate (1.02851 = 102.85% YoY) should live in a
    # DEDICATED assumption row with red font so the analyst can tweak it without
    # editing the formula. Per Sid 2026-05-29 critique gap.
    import re
    # Patterns that signal an inline literal numeric assumption rate:
    #   *(1+0.05) or *(1+1.02)   -- YoY growth multiplier
    #   *(0.95) or /0.95          -- mix shift / margin literal
    #   +0.05                     -- additive growth literal
    # Whitelist: standard date math /91, /90, /365, *4, *12, *91 (period normalization);
    # /100 (basis point ÷), /1000000 ($M to $)
    WHITELIST_DENOM = {'91', '90', '365', '4', '12', '100', '1000', '1000000'}
    INLINE_RATE_RE = re.compile(r'\*\s*\(\s*1\s*\+\s*([0-9]*\.?[0-9]+)\s*\)|\*\s*\(\s*([0-9]*\.?[0-9]+)\s*\)|\+\s*([0-9]*\.?[0-9]+)(?=\s*[\)\,]|$)')
    inline_violations = []
    for r in range(1, min(max_row + 1, 200)):
        label = ws_b_v.cell(r, 1).value
        if not isinstance(label, str):
            continue
        vl = label.lower().strip()
        if 'consensus' in vl or 'guidance' in vl or 'memo' in vl:
            continue
        for c in range(first_fcst, min(first_fcst + 24, ws_b_f.max_column + 1)):
            cell_f = ws_b_f.cell(r, c)
            sformula = cell_f.value
            if not isinstance(sformula, str) or not sformula.startswith('='):
                continue
            for m in INLINE_RATE_RE.finditer(sformula):
                rate_str = m.group(1) or m.group(2) or m.group(3)
                if rate_str is None:
                    continue
                if rate_str in WHITELIST_DENOM:
                    continue
                # Skip obviously not-a-rate literals (whole numbers > 5)
                try:
                    rate_val = float(rate_str)
                except ValueError:
                    continue
                if rate_val >= 5 and rate_val != round(rate_val * 100) / 100:
                    continue  # likely $M figure
                if rate_val == 0 or rate_val == 1:
                    continue  # identity
                inline_violations.append({
                    'row': r, 'label': label[:60], 'col': get_column_letter(c),
                    'formula': str(sformula)[:60], 'inline_rate': rate_str,
                    'recommendation': f'Move rate {rate_str} to a dedicated assumption row with RED font',
                })
                break  # one violation per row is enough
            if any(v['row'] == r for v in inline_violations):
                break  # one violation per row across cols
    if inline_violations:
        fails.append({
            'check': 'no_inline_assumption_rates',
            'description': ('Forecast formulas must not contain hardcoded literal rates '
                             '(e.g. `=AB41*(1+1.02851)`). Each assumption rate must be in '
                             'a dedicated RED-formatted assumption row, with the computation '
                             'row referencing that assumption cell.'),
            'n_violations': len(inline_violations),
            'examples': inline_violations[:12],
        })

    # 4. HEADER BOLD CHECK
    # Section header rows have col-A bold + a dark blue fill typically; we check
    # that named header rows ("Cost % of revenue", "Balance sheet drivers", etc.)
    # have bold col-A formatting.
    HEADER_PATTERNS = ['cost %', 'balance sheet drivers', 'capital allocation',
                        'kpi', 'revenue build', 'fcf margin', 'segment',
                        'channel revenue', 'geographic']
    header_violations = []
    for r in range(1, min(max_row + 1, 200)):
        label = ws_b_v.cell(r, 1).value
        if not isinstance(label, str):
            continue
        vl = label.lower().strip()
        is_header = any(p in vl for p in HEADER_PATTERNS)
        if is_header:
            font = ws_b_f.cell(r, 1).font
            if not font.bold:
                header_violations.append({'row': r, 'label': label[:60]})
            else:
                oks += 1
    if header_violations:
        warns.append({
            'check': 'header_rows_must_be_bold',
            'description': 'Build tab section header rows must have col-A bold formatting.',
            'n_violations': len(header_violations),
            'examples': header_violations[:8],
        })

    # 5. ORPHAN CHECK — every red-input row label should be referenced by the
    # wire function. For now, this is a sanity check: count rows with red inputs
    # and emit them so the analyst can verify each is intended.
    # (A deeper check would grep `sector_kpis/*.py` build_ref('label_key', ...) calls
    # — deferred to v2.)

    # 6. ORPHANED-INPUT-BY-REFERENCE (2026-06-26, LIME r8 defect) — a RED hardcoded forecast INPUT that
    # is referenced by NO formula anywhere in Build or Model is a DEAD input: e.g. the old Y/Y growth
    # driver left behind when revenue was switched to a fundamental product engine (r7 = fleet x RVD x
    # days no longer references the r8 Y/Y input). It misleads the analyst as a live lever and can
    # contradict its own hist cells (which are calculated). The existing red-input check (2) PASSES it
    # because it only verifies the colour, not that anything consumes it. WARN-tier (fleet-safe).
    import re as _re
    _cellref = _re.compile(r"(?<![A-Za-z0-9_!])\$?[A-Z]{1,3}\$?(\d{1,4})")
    _ref_build_rows = set()
    for _r in range(1, max_row + 1):                      # Build-internal references
        for _c in range(2, 60):
            _v = ws_b_f.cell(_r, _c).value
            if isinstance(_v, str) and _v.startswith('='):
                for _m in _cellref.finditer(_v):
                    _ref_build_rows.add(int(_m.group(1)))
    _ws_m_f = wb_f['Model'] if 'Model' in wb_f.sheetnames else None
    if _ws_m_f:                                           # Model -> Build! references
        for _r in range(1, (_ws_m_f.max_row or 0) + 1):
            for _c in range(2, 75):
                _v = _ws_m_f.cell(_r, _c).value
                if isinstance(_v, str) and 'Build!' in _v:
                    for _m in _re.finditer(r'Build!\$?[A-Z]{1,3}\$?(\d{1,4})', _v):
                        _ref_build_rows.add(int(_m.group(1)))
    orphans = []
    for r in range(1, min(max_row + 1, 200)):
        label = ws_b_v.cell(r, 1).value
        if not isinstance(label, str) or not label.strip():
            continue
        cf = ws_b_f.cell(r, first_fcst); cv = ws_b_v.cell(r, first_fcst)
        is_hc = isinstance(cv.value, (int, float)) and not (isinstance(cf.value, str) and cf.value.startswith('='))
        if not (is_hc and _is_red(_color_hex(cf))):
            continue
        if r in _ref_build_rows:
            continue
        orphans.append({'row': r, 'label': label.strip()[:55], 'col': get_column_letter(first_fcst),
                        'value': cv.value})
    if orphans:
        warns.append({
            'check': 'orphaned_red_input',
            'description': 'RED hardcoded forecast INPUT referenced by NO formula in Build or Model — a '
                           'dead/leftover input (e.g. an old driver left behind when the forecast mechanism '
                           'changed). Convert to a derived formula or remove.',
            'n_violations': len(orphans), 'examples': orphans[:8],
        })

    # 7. DATA-UNDER-UNLABELED-COLUMN (2026-06-26, LIME SAM block) — a populated Build DATA cell in a
    # column whose Build row-3 period header is EMPTY = orphaned data under a blank-headed column (the
    # SAM/penetration block was written at annual cols the Build tab never labelled). WARN-tier.
    unlabeled_cols = []
    for c in range(first_fcst, 72):
        if ws_b_v.cell(3, c).value not in (None, ''):
            continue                                       # column has a header — fine
        for r in range(1, min(max_row + 1, 200)):
            v = ws_b_v.cell(r, c).value
            lbl = ws_b_v.cell(r, 1).value
            if isinstance(v, (int, float)) and isinstance(lbl, str) and lbl.strip():
                unlabeled_cols.append({'col': get_column_letter(c), 'first_data_row': r, 'label': lbl.strip()[:45]})
                break
    if unlabeled_cols:
        warns.append({
            'check': 'data_under_unlabeled_column',
            'description': 'Build forecast DATA cells sit in a column with NO row-3 period header — '
                           'orphaned data under a blank-headed column. Add the FY/period header.',
            'n_violations': len(unlabeled_cols), 'examples': unlabeled_cols[:8],
        })

    pass_status = 'PASS' if not fails else 'FAIL'
    any_warn = len(warns) > 0

    print(f"Forecast-input cells (red): {n_red_inputs}")
    print(f"Formula cells (black/green): {n_black_formulas}")
    print(f"Misformatted inputs (not red): {len(n_misformatted_inputs)} {'<-- FAIL' if n_misformatted_inputs else ''}")
    print(f"Misformatted formulas (red on formula): {len(n_misformatted_formulas)} {'<-- WARN' if n_misformatted_formulas else ''}")
    print(f"Inline assumption rates in formulas: {len(inline_violations)} {'<-- FAIL' if inline_violations else ''}")
    print(f"Headers not bold: {len(header_violations)} {'<-- WARN' if header_violations else ''}")
    print(f"\nSUMMARY: {pass_status} | OKs: {oks} | FAILs: {len(fails)} | WARNs: {len(warns)}")

    if fails:
        print("\nFAIL detail (first 8 violations):")
        for f in fails:
            print(f"  Check: {f['check']} - {f['n_violations']} violations")
            for ex in f['examples'][:5]:
                if 'inline_rate' in ex:
                    print(f"    r{ex['row']} '{ex['label']}' col {ex['col']}: {ex['formula']} (inline rate {ex['inline_rate']})")
                else:
                    print(f"    r{ex['row']} '{ex['label']}' col {ex['col']}: value={ex.get('value')} color={ex.get('actual_color')} (expected {ex.get('expected')})")

    # Emit check artifact
    check_doc = {
        'ticker': ticker,
        'audit': 'build_tab_structure',
        'gate_type': 'L3_tab_structural',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'workbook': str(wb_path),
        'first_forecast_col': get_column_letter(first_fcst),
        'pass_status': pass_status,
        'any_warn': any_warn,
        'counts': {
            'red_inputs': n_red_inputs,
            'black_formulas': n_black_formulas,
            'misformatted_inputs': len(n_misformatted_inputs),
            'misformatted_formulas': len(n_misformatted_formulas),
            'inline_assumption_rates': len(inline_violations),
            'headers_not_bold': len(header_violations),
            'oks': oks,
            'fails': len(fails),
            'warns': len(warns),
        },
        'fails': fails,
        'warns': warns,
        'guidance': (
            f'PASS — Build tab structure conventions met ({n_red_inputs} red inputs, '
            f'{n_black_formulas} black formulas).'
            if pass_status == 'PASS' else
            f'FAIL — {len(n_misformatted_inputs)} forecast-input cells not in red font. '
            'Run build_3statement_model.py to refresh + verify the build script writes RED '
            'on forecast inputs. If persistent, the build script needs to set font.color '
            '= 00C00000 on hardcoded forecast cells.'
        ),
    }
    out_path = wb_path.parent / f'{ticker}_build_structure_check.json'
    out_path.write_text(json.dumps(check_doc, indent=2, default=str), encoding='utf-8')
    print(f"\n[build_structure_check] Wrote {out_path} — pass_status={pass_status}")

    return 0 if pass_status == 'PASS' else 1


def main():
    if len(sys.argv) < 2:
        print("Usage: python audit_build_tab_structure.py <TICKER>")
        sys.exit(2)
    sys.exit(audit(sys.argv[1].upper()))


if __name__ == '__main__':
    main()
