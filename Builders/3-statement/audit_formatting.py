"""Format audit: scan a Model tab and verify number formats + font colors are consistent
with the column-A label intent. Reports anomalies; does NOT modify the file.

Generic version. CLI:
    python audit_formatting.py "C:\\path\\to\\<TICKER>_Model.xlsx"
"""
import argparse
import sys
import openpyxl
from openpyxl.utils import get_column_letter


def label_type(label):
    if not isinstance(label, str) or not label.strip():
        return None
    s = label.strip().lower()
    # A growth / Y-Y / ratio label is a PERCENTAGE even if it mentions EPS (e.g.
    # 'Guidance - Adj EPS growth Y/Y') — check %-indicators BEFORE the EPS-$ rule so an
    # EPS-growth row isn't wrongly required to carry a $ format. 2026-06-15.
    if 'eps' in s and not any(t in s for t in ('y/y', 'q/q', 'yoy', 'qoq', 'growth', '%')):
        return 'EPS'
    if 'y/y' in s or 'q/q' in s or 'yoy' in s or 'qoq' in s:
        if 'bps' in s: return 'BPS'
        if '(#)' in label or '($)' in label: return 'DOLLAR'
        return 'PCT'
    if 'bps' in s or 'basis point' in s: return 'BPS'
    if ' days' in s or s.endswith('days'): return 'DAYS'
    if 'shares' in s and 'price' not in s: return 'SHARES'
    if any(tok in s for tok in ('margin', ' rate', '% of', 'growth')) or '(%)' in s:
        return 'PCT'
    if 'arpu' in s or 'price per' in s: return 'DOLLAR'
    if 'stock price' in s: return 'EPS'
    return None


def fmt_ok(typ, fmt):
    if typ == 'PCT': return '%' in (fmt or '')
    if typ == 'EPS': return '$' in (fmt or '') or 'EPS' in (fmt or '')
    if typ in ('BPS', 'DAYS', 'SHARES', 'DOLLAR'):
        return ('%' not in (fmt or '')) and ('$' not in (fmt or ''))
    return True


DATA_COLS = list(range(11, 55)) + list(range(59, 71))


def audit(path: str, model_tab: str = 'Model') -> int:
    """Run the format audit on the workbook's Model tab. Return total issue count."""
    wb = openpyxl.load_workbook(path, data_only=False)
    if model_tab not in wb.sheetnames:
        print(f"ERROR: tab '{model_tab}' not in workbook ({wb.sheetnames})")
        return 1
    ws = wb[model_tab]

    issues = []
    for r in range(5, 300):
        label = ws.cell(r, 1).value
        typ = label_type(label)
        if typ is None: continue
        for c in DATA_COLS:
            cell = ws.cell(r, c)
            if cell.value is None: continue
            fmt = cell.number_format or ''
            if not fmt_ok(typ, fmt):
                issues.append((r, label, get_column_letter(c), typ, fmt, cell.value))

    print(f"Found {len(issues)} format issues:")
    for r, label, cl, typ, fmt, v in issues[:30]:
        vshort = (v[:30] + '...') if isinstance(v, str) and len(v) > 30 else v
        print(f"  r{r} {cl} [{typ}]: '{label}' fmt='{fmt}' val={vshort}")

    # Also report formulas that should be black but are still blue/red
    print("\n=== Formula cells with non-black/green font ===")
    wrong_color_formulas = []
    for r in range(5, 300):
        label = ws.cell(r, 1).value
        if isinstance(label, str):
            s = label.lower()
            if 'consensus' in s or 'vs cons' in s or 'guidance' in s: continue
            if 'chg' in s and ('(#)' in label or '($)' in label): continue
        for c in DATA_COLS:
            cell = ws.cell(r, c)
            v = cell.value
            if not (isinstance(v, str) and v.startswith('=')): continue
            try:
                rgb = cell.font.color.rgb if cell.font and cell.font.color else None
            except Exception:
                rgb = None
            if isinstance(rgb, str):
                rgb_norm = rgb.upper()[-6:]
                if rgb_norm in ('000000', '008000'):  # black or green - OK
                    continue
                wrong_color_formulas.append((r, label, get_column_letter(c), rgb, v[:40]))

    print(f"  {len(wrong_color_formulas)} formulas with wrong color:")
    for r, label, cl, rgb, vshort in wrong_color_formulas[:20]:
        print(f"  r{r} {cl}: '{label}' font={rgb} val={vshort}")

    return len(issues) + len(wrong_color_formulas)


def _resolve_workbook(arg: str) -> str:
    """Accept a .xlsx PATH or a TICKER (resolved via config.identity.output_path).
    Fixes the dead-gate bug: validate_ticker invokes audits as `python X.py <TICKER>`,
    but this script expected a path -> it used to crash + (pre-guard) score 0 FAIL."""
    from pathlib import Path
    if arg.lower().endswith('.xlsx') and Path(arg).exists():
        return arg
    import importlib
    cfg_dir = Path(__file__).resolve().parent / 'config_examples'
    sys.path.insert(0, str(cfg_dir))
    cfg = importlib.import_module(f'{arg.lower()}_config').CONFIG
    return str(cfg.identity.output_path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('workbook', help='Workbook .xlsx path OR ticker (resolved via config)')
    p.add_argument('--model-tab', default='Model', help="Name of the Model tab (default 'Model')")
    args = p.parse_args()
    total = audit(_resolve_workbook(args.workbook), args.model_tab)
    print(f"SUMMARY: {total} FAIL")   # parseable token for validate_ticker runner (avoids dead-gate-guard false-FAIL)
    sys.exit(0 if total == 0 else 1)


if __name__ == '__main__':
    main()
