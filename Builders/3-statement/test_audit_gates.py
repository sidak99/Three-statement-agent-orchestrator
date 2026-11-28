"""Verify that the comprehensive audit catches synthetic integrity defects."""
import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import Workbook

HERE = Path(__file__).resolve().parent
TICKER = '_AUDITTEST'
ANNUAL_COLUMN = 59


def write_model(path: Path, *, broken: bool) -> None:
    workbook = Workbook()
    model = workbook.active
    model.title = 'Model'
    model.cell(3, ANNUAL_COLUMN, 'FY2025')
    model.cell(246, ANNUAL_COLUMN, 20 if broken else 70)
    model.cell(348, ANNUAL_COLUMN, 50 if broken else 0)
    model.cell(273, ANNUAL_COLUMN, 0 if broken else 500)
    model.cell(374, ANNUAL_COLUMN, 500 if broken else 0)
    workbook.save(path)
    workbook.close()


def run_audit(directory: Path) -> tuple[int, set[str]]:
    env = os.environ.copy()
    prior_pythonpath = env.get('PYTHONPATH')
    env['PYTHONPATH'] = os.pathsep.join(filter(None, (str(directory), prior_pythonpath)))
    result = subprocess.run(
        [sys.executable, str(HERE / 'audit_model_comprehensive.py'), TICKER],
        cwd=HERE,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    output = result.stdout + result.stderr
    if not re.search(r'SUMMARY:\s*\d+\s*FAIL', output):
        raise AssertionError(f'Audit did not complete (exit {result.returncode}):\n{output[-3000:]}')
    return result.returncode, set(re.findall(r'\*\* FAIL\s+(\w+)', output))


def main() -> None:
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        model = directory / 'model.xlsx'
        config = directory / f'{TICKER.lower()}_config.py'
        config.write_text(
            'from datetime import date\n'
            'from pathlib import Path\n'
            'from ticker_config import Identity, TimeAxis, TickerConfig\n'
            'CONFIG = TickerConfig(\n'
            "    identity=Identity('_AUDITTEST', 'Synthetic Audit', 'Other',\n"
            "                      output_path=Path(__file__).with_name('model.xlsx')),\n"
            "    time_axis=TimeAxis(pre_ipo_date='2024-01-01'),\n"
            ')\n',
            encoding='utf-8',
        )
        expected = {'E2', 'Z1'}
        write_model(model, broken=False)
        _, control = run_audit(directory)
        assert not (expected & control), f'Control unexpectedly failed integrity checks: {control}'
        write_model(model, broken=True)
        exit_code, broken = run_audit(directory)
        assert exit_code != 0, 'Broken workbook exited with success'
        assert expected <= broken, f'Expected audit failures {expected}, observed {broken}'
    print('PASS: comprehensive audit detects injected GAAP EBT and unwired balance sheet defects.')


if __name__ == '__main__':
    main()
