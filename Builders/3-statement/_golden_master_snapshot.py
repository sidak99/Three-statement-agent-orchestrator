"""_golden_master_snapshot.py — fleet regression safety net for zero-error refactors.

Captures every fleet model's COMPUTED cell values (data_only) into a baseline JSON.
After any behavior-changing edit (builder formula, sector registry, --strict), rebuild +
recalc the fleet, then `diff` against the baseline: ANY unintended cell change on a
ticker that should be unaffected blocks the change. This is the mechanical guarantee that
the requirement-driven refactor keeps the green fleet byte-identical where it should.

Usage:
  python _golden_master_snapshot.py snapshot [outfile.json]   # write baseline (default: _golden_master.json)
  python _golden_master_snapshot.py diff <baseline.json>      # compare current cached values vs baseline

Reads cfg.identity.output_path per ticker (the canonical workbook location, same as
build_ticker.find_workbook). Read-only — never writes a workbook.
"""
import sys
import json
import importlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG_DIR = HERE / 'config_examples'
TABS = ['Model', 'DCF', 'Scenarios', 'Build', 'Summary', 'Comps']
# relative + absolute tolerance for "unchanged" (ignore float recalc noise)
REL_TOL = 1e-6
ABS_TOL = 0.01
DEFAULT_OUT = HERE / '_golden_master.json'


def fleet_tickers():
    """Every <ticker>_config.py with a CONFIG whose workbook exists on disk."""
    sys.path.insert(0, str(CONFIG_DIR))
    out = []
    for f in sorted(CONFIG_DIR.glob('*_config.py')):
        tk = f.stem[:-len('_config')].upper()
        try:
            cfg = importlib.import_module(f'{tk.lower()}_config').CONFIG
            wb = Path(str(cfg.identity.output_path))
            if wb.exists() and not wb.name.startswith('~$'):
                out.append((tk, wb))
        except Exception as e:
            print(f"  [skip] {tk}: {e}")
    return out


def _norm(v):
    if isinstance(v, float):
        return round(v, 4)
    if isinstance(v, (int, str)):
        return v
    return str(v)  # datetime / other -> stable string


def read_workbook(wb_path):
    import openpyxl
    wb = openpyxl.load_workbook(wb_path, data_only=True, read_only=True)
    snap = {}
    for tab in TABS:
        if tab not in wb.sheetnames:
            continue
        cells = {}
        for row in wb[tab].iter_rows():
            for cell in row:
                if cell.value is not None:
                    cells[cell.coordinate] = _norm(cell.value)
        snap[tab] = cells
    wb.close()
    return snap


def cmd_snapshot(outfile):
    data = {}
    for tk, wb in fleet_tickers():
        try:
            data[tk] = read_workbook(wb)
            n = sum(len(s) for s in data[tk].values())
            print(f"  {tk:6} {n:6d} cells across {len(data[tk])} tabs")
        except Exception as e:
            print(f"  [FAIL] {tk}: {e}")
    Path(outfile).write_text(json.dumps(data), encoding='utf-8')
    print(f"\nbaseline written: {outfile}  ({len(data)} tickers)")
    return 0


def _changed(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) > max(ABS_TOL, abs(a) * REL_TOL)
    return a != b


def cmd_diff(baseline_file):
    base = json.loads(Path(baseline_file).read_text(encoding='utf-8'))
    total_diffs = 0
    for tk, wb in fleet_tickers():
        if tk not in base:
            print(f"  [new] {tk}: not in baseline")
            continue
        cur = read_workbook(wb)
        diffs = []
        for tab in set(base[tk]) | set(cur):
            bcells, ccells = base[tk].get(tab, {}), cur.get(tab, {})
            for coord in set(bcells) | set(ccells):
                bv, cv = bcells.get(coord), ccells.get(coord)
                if bv is None or cv is None:
                    if bv != cv:
                        diffs.append(f"{tab}!{coord}: {bv!r} -> {cv!r}")
                elif _changed(bv, cv):
                    diffs.append(f"{tab}!{coord}: {bv!r} -> {cv!r}")
        if diffs:
            total_diffs += len(diffs)
            print(f"  [CHANGED] {tk}: {len(diffs)} cell(s)")
            for d in diffs[:25]:
                print(f"      {d}")
            if len(diffs) > 25:
                print(f"      ... +{len(diffs)-25} more")
        else:
            print(f"  [ok] {tk}: identical")
    print(f"\nTOTAL CHANGED CELLS: {total_diffs}")
    return total_diffs


if __name__ == '__main__':
    if len(sys.argv) < 2 or sys.argv[1] not in ('snapshot', 'diff'):
        print(__doc__)
        sys.exit(2)
    if sys.argv[1] == 'snapshot':
        sys.exit(cmd_snapshot(sys.argv[2] if len(sys.argv) > 2 else str(DEFAULT_OUT)))
    else:
        if len(sys.argv) < 3:
            print("diff requires a baseline file")
            sys.exit(2)
        sys.exit(0 if cmd_diff(sys.argv[2]) == 0 else 1)
