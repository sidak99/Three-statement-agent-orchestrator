"""Generic diff tool: for a ticker, show every GT slot's expected Canalyst row + label
+ the draft's pick (if any) + verdict. Lets us see exactly what the keyword library
is missing for each ticker."""
import sys
import importlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'config_examples'))

from ticker_config import CanalystRowMaps
import openpyxl


def _row(v):
    if isinstance(v, tuple): return v[0]
    if isinstance(v, list): return [t[0] for t in v]
    return v


def load_labels(canalyst_path):
    wb = openpyxl.load_workbook(str(canalyst_path), data_only=True, read_only=True)
    ws = wb['Model']
    labels = [t[0] for t in ws.iter_rows(min_col=1, max_col=1, values_only=True)]
    wb.close()
    return labels


def main():
    ticker = sys.argv[1].upper()
    gt_mod = importlib.import_module(f'{ticker.lower()}_config')
    gt_maps = None
    for attr in [f'{ticker}_ROW_MAPS', 'CONFIG']:
        v = getattr(gt_mod, attr, None)
        if v is None: continue
        if hasattr(v, 'is_rows'): gt_maps = v; break
        if hasattr(v, 'canalyst_row_maps'): gt_maps = v.canalyst_row_maps; break

    g = {'CanalystRowMaps': CanalystRowMaps}
    exec(open(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models\{ticker.lower()}_stage1b_canalyst_maps.py').read(), g)
    draft = g[f'{ticker}_ROW_MAPS']

    # Load Canalyst labels for context
    canalyst_path = gt_mod.IDENTITY.canalyst_path
    labels = load_labels(canalyst_path)

    def _lbl(r):
        if r is None or r == 'None': return ''
        try: return labels[int(r)-1] if int(r) <= len(labels) else ''
        except (TypeError, ValueError): return ''

    print(f'\n=== {ticker} ground-truth-row-by-row diff ===')
    print(f'{"Sec":4s} {"Slot":5s} | {"GT row":12s} -> {"GT label":50s} | {"Draft":5s} -> {"Draft label":45s} | Verdict')
    print('-' * 165)

    sections = [
        ('IS', gt_maps.is_rows, draft.is_rows),
        ('BS', gt_maps.bs_rows, draft.bs_rows),
        ('CF', gt_maps.cf_rows, draft.cf_rows),
    ]
    for sec_name, gt_dict, draft_dict in sections:
        for slot in sorted(gt_dict):
            g_v = _row(gt_dict.get(slot))
            d_v = _row(draft_dict.get(slot))
            if isinstance(g_v, list):
                gt_lbl = f"BUNDLE[{','.join(str(r) for r in g_v)}]: " + ' / '.join(_lbl(r) for r in g_v[:2])
                gt_lbl = gt_lbl[:50]
            else:
                gt_lbl = _lbl(g_v)
            d_lbl = _lbl(d_v) if d_v else '(no match)'

            if d_v is None:
                v = 'MISS-skipped'
            elif g_v == d_v:
                v = 'EXACT'
            elif isinstance(g_v, list) and d_v in g_v:
                v = 'BUNDLE-partial'
            else:
                v = 'WRONG'
            mark = '  ' if v in ('EXACT', 'BUNDLE-partial') else '!!'
            print(f'{mark}{sec_name:2s} r{slot:4d} | {str(g_v):12s} -> {str(gt_lbl)[:50]:50s} | {str(d_v)[:5]:5s} -> {str(d_lbl)[:45]:45s} | {v}')


if __name__ == '__main__':
    main()
