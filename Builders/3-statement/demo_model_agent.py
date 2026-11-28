"""Exercise the model agent with invented inputs and keep the generated workbook."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook

from project_paths import BUILDER_DIR, PROJECT_ROOT

TICKER = 'DEMO'


def write_historical_inputs(directory: Path) -> Path:
    path = directory / 'history.xlsx'
    workbook = Workbook()
    model = workbook.active
    model.title = 'Model'
    model['A1'] = 'Example Widgets'
    model['A2'] = 'DEMO US'
    model['A3'] = 'USD'
    model['A5'] = 'USD'
    rows = {
        9: 'Total revenue, mm',
        10: 'GAAP cost of revenue, mm',
        11: 'GAAP operating income, mm',
        12: 'IS Check',
        17: 'Cash Flow Statement',
        18: 'Net cash from operating activities, mm',
        19: 'Ending Cash Balance, mm',
        20: 'CF Check',
        21: 'Balance Sheet Summary',
        22: 'Cash and cash equivalents, mm',
        23: 'Total assets, mm',
        24: 'BS Check',
    }
    for row, label in rows.items():
        model.cell(row, 1, label)
    dates = [(3, 31), (6, 30), (9, 30), (12, 31)]
    for column, (month, day) in enumerate(dates, start=3):
        model.cell(4, column, datetime(2025, month, day))
        model.cell(5, column, f'Q{column - 2}-2025')
        for row, amount in {9: 100, 10: 60, 11: 20, 22: 50, 23: 250, 18: 30, 19: 50}.items():
            model.cell(row, column, amount + column)
    model.cell(4, 7, datetime(2025, 12, 31))
    model.cell(5, 7, 'FY2025')
    for row, amount in {9: 418, 10: 258, 11: 98, 22: 56, 23: 256, 18: 138, 19: 56}.items():
        model.cell(row, 7, amount)
    workbook.save(path)
    workbook.close()
    return path


def write_demo_config(directory: Path) -> None:
    # A minimal shell for exercising the engine. A production template supplies
    # the model's complete labels, layout and business-specific formulas.
    workbook = Workbook()
    workbook.active.title = 'Model'
    workbook.create_sheet('Summary')
    workbook.create_sheet('Pasted_financials')
    workbook.save(directory / 'Model_Template_May_26.xlsx')
    workbook.close()

    (directory / 'demo_config.py').write_text(
        '''from demo_draft_config import CONFIG
from DEMO_stage4_consensus_snippet import CONSENSUS
from ticker_config import BrandSegment, BuildSection, BuildTabPlan, DCFAssumptions, ScenarioCase, Scenarios

CONFIG.consensus = CONSENSUS
CONFIG.identity.sector = 'Consumer brand'
CONFIG.identity.fallback_stock_price = 25.0
# Review the mapped lines before the build, as an analyst would at CP1.
CONFIG.canalyst_row_maps.is_rows.update({232: (9, False), 233: (10, False)})
CONFIG.canalyst_row_maps.bs_rows.update({259: (22, False)})
CONFIG.canalyst_row_maps.validation_rows.update({'gaap_op_income': 11, 'cfo': 18, 'total_assets': 23})
CONFIG.brand_segments = [BrandSegment(
    name='Widgets', canalyst_row=9,
    forecast_yy_curve={f'Q{quarter} FY{year}': 0.06 for year in range(26, 32) for quarter in range(1, 5)},
)]
CONFIG.build_plan = BuildTabPlan(sections=[
    BuildSection(label='Demo revenue assumptions', kpi_keys=[]),
])
CONFIG.dcf = DCFAssumptions(risk_free_rate=0.04, equity_risk_premium=0.05, beta=1.0)
CONFIG.scenarios = Scenarios(
    bull=ScenarioCase(name='Bull', description='Higher growth'),
    base=ScenarioCase(name='Base', description='Baseline growth'),
    bear=ScenarioCase(name='Bear', description='Lower growth'),
)
''',
        encoding='utf-8',
    )


def run_demo(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError(f'Choose an empty output directory: {directory}')
    history = write_historical_inputs(directory)
    reported = directory / 'DEMO_reported_q4_fy25.json'
    reported.write_text(json.dumps({
        'period': 'Q4 FY25',
        'source': 'Synthetic fixture',
        'IS': {'total revenue': 106.0, 'cost of revenue': 66.0},
        'BS': {'cash and cash equivalents': 56.0},
        'CF': {'net cash from operating activities': 36.0},
    }, indent=2), encoding='utf-8')
    subprocess.run(
        [sys.executable, '-X', 'utf8', str(BUILDER_DIR / 'build_ticker_orchestrator.py'),
         TICKER, '--canalyst-path', str(history), '--reported', str(reported),
         '--out-dir', str(directory)],
        cwd=directory, check=True, timeout=120,
    )
    subprocess.run(
        [sys.executable, '-X', 'utf8', str(BUILDER_DIR / 'stage4_consensus_csv.py'),
         TICKER, '--config', str(directory / 'demo_draft_config.py'),
         '--csv', str(PROJECT_ROOT / 'examples' / 'consensus' / 'demo_consensus.csv'),
         '--source', 'Synthetic consensus provider', '--snapshot-date', '2026-01-15'],
        cwd=directory, check=True, timeout=120,
    )
    write_demo_config(directory)
    env = os.environ.copy()
    env['PYTHONPATH'] = os.pathsep.join(filter(None, (str(directory), env.get('PYTHONPATH'))))
    subprocess.run(
        [sys.executable, '-X', 'utf8', str(BUILDER_DIR / 'build_3statement_model.py'), TICKER],
        cwd=directory, env=env, check=True, timeout=120,
    )
    path = directory / 'DEMO_Model_May_26.xlsx'
    workbook = load_workbook(path, read_only=True)
    try:
        required = {'Model', 'Summary', 'Pasted_financials', 'Build', 'DCF', 'Scenarios'}
        missing = required.difference(workbook.sheetnames)
        if missing or workbook['Model']['A1'].value != 'Example Widgets (DEMO)':
            raise RuntimeError(f'Synthetic build produced an unexpected workbook. Missing tabs: {missing}')
        if not str(workbook['Model']['O232'].value).startswith('=Build!'):
            raise RuntimeError('Synthetic build did not link forecast revenue to the Build tab.')
        if workbook['Model']['O17'].value != 110:
            raise RuntimeError('Synthetic build did not place CSV consensus in the Q1 FY26 revenue row.')
        if workbook['Model']['BI17'].value != 460:
            raise RuntimeError('Synthetic build did not place CSV consensus in the FY26 revenue row.')
        if workbook['Model']['K232'].data_type != 'f':
            raise RuntimeError('Synthetic build did not link historical revenue on the Model tab.')
    finally:
        workbook.close()
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir', type=Path, required=True, help='Empty directory for the demo artifacts')
    args = parser.parse_args()
    try:
        path = run_demo(args.out_dir.resolve())
    except (ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'Demo failed: {exc}\n')
    print(f'Synthetic workbook created at {path}')


if __name__ == '__main__':
    main()
