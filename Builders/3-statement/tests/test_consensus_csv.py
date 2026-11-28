"""Exercise the CSV importer, forecast handoff, and validation evidence."""
import io
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook

BUILDER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BUILDER))

import audit_data_coverage
import check_va_freshness
from demo_model_agent import write_historical_inputs
from model_period_layout import consensus_period_columns
from stage4_consensus_csv import coverage_failures, read_csv
from stage4_va_post_process import render_consensus_snippet
from stage5_forecast_curves import build_base_case_revenue, csv_forecast_periods, load_consensus_snippet
from ticker_config import ConsensusData, Identity, TickerConfig, TimeAxis
from validate_ticker import _assess_va_freshness

FIXTURE = BUILDER.parents[1] / 'examples' / 'consensus' / 'demo_consensus.csv'


class ConsensusCsvTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.history = write_historical_inputs(self.directory)
        self.config = TickerConfig(
            identity=Identity('DEMO', 'Example Widgets', 'Consumer brand', canalyst_path=self.history),
            time_axis=TimeAxis(last_reported_period='Q4 FY25', hist_periods_kept=4),
        )

    def test_csv_period_aliases_and_duplicate_protection(self):
        path = self.directory / 'input.csv'
        path.write_text('metric,period,value\nrevenue,Q1 FY2026,1\nrevenue,Q1 FY26,2\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Duplicate estimate'):
            read_csv(path, consensus_period_columns(self.config))

    def test_csv_rejects_bad_values_and_unmapped_periods(self):
        path = self.directory / 'input.csv'
        cases = (
            ('rev,FY26,10', 'Unknown standard metric'),
            ('revenue,FY26,nan', 'finite number'),
            ('revenue,FY40,10', 'outside the configured model layout'),
        )
        for row, message in cases:
            with self.subTest(row=row):
                path.write_text(f'metric,period,value\n{row}\n', encoding='utf-8')
                with self.assertRaisesRegex(ValueError, message):
                    read_csv(path, consensus_period_columns(self.config))

    def test_semiannual_periods_use_active_workbook_columns(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = 'Model'
        sheet.append([])
        for index, label in enumerate(('H1-2024', 'H2-2024', 'H1-2025'), start=2):
            sheet.cell(5, index, label)
        workbook.save(self.history)
        workbook.close()
        self.config.time_axis = TimeAxis(
            reporting_frequency='semi_annual', last_reported_period='H1 FY2025',
            hist_periods_kept=10, forecast_periods=4,
        )
        columns = consensus_period_columns(self.config)
        self.assertEqual(columns['H2 FY25'], 'N')
        self.assertEqual(columns['FY25'], 'BI')
        self.assertNotIn('Q2 FY25', columns)

    def test_annual_periods_use_the_annual_block(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = 'Model'
        sheet.cell(5, 2, 'FY2025')
        workbook.save(self.history)
        workbook.close()
        self.config.time_axis = TimeAxis(
            reporting_frequency='annual', last_reported_period='FY2025', forecast_periods=3,
        )
        columns = consensus_period_columns(self.config)
        self.assertEqual(columns, {'FY25': 'BH', 'FY26': 'BI', 'FY27': 'BJ', 'FY28': 'BK'})

    def test_limited_provider_still_requires_in_horizon_coverage(self):
        columns = consensus_period_columns(self.config)
        spec = {'revenue': {'annual_fys': [-1, 0, 1, 2], 'quarterly_current_fy': True}}
        consensus = ConsensusData(
            values={('revenue', 'BH'): 418, ('revenue', 'BI'): 460},
            coverage_through='BI', period_columns=columns,
            quarterly_not_available='Provider publishes annual estimates only',
        )
        self.assertEqual(coverage_failures(consensus, self.config.time_axis, spec), [])
        del consensus.values[('revenue', 'BI')]
        self.assertIn('Missing revenue consensus for FY26', coverage_failures(consensus, self.config.time_axis, spec))

    def test_csv_snapshot_has_priority_over_visible_alpha_manifest(self):
        self.config.consensus = ConsensusData(input_format='csv', source='CSV provider', snapshot_date='2026-01-10')
        self.config.time_axis.last_reported_print_date = '2026-01-15'
        with (
            patch.object(check_va_freshness, 'load_manifest', return_value={'DEMO': {'pulled_at': '2026-02-01'}}),
            patch.object(check_va_freshness, 'load_events_ledger', return_value={}),
        ):
            ok, _, status = _assess_va_freshness(self.config, 'DEMO')
        self.assertFalse(ok)
        self.assertEqual(status, 'STALE_EVENT')

    def test_legacy_visible_alpha_snippet_still_loads(self):
        text, stats = render_consensus_snippet(
            'DEMO', {'values': [{'metric': 'revenue', 'period': 'Q2 FY26', 'value': 123}]}, 'Q1 FY26',
        )
        path = self.directory / 'legacy.py'
        path.write_text(text, encoding='utf-8')
        self.assertEqual(stats['standard_values'], 1)
        self.assertEqual(load_consensus_snippet('DEMO', path), ({('revenue', 'AF'): 123}, {}))

    def test_import_drives_forecast_and_provenance_audit(self):
        config_examples = self.directory / 'config_examples'
        config_examples.mkdir()
        path = config_examples / 'demo_config.py'
        config_text = f"""from pathlib import Path
from ticker_config import GuidanceData, Identity, TickerConfig, TimeAxis
CONFIG = TickerConfig(
    identity=Identity('DEMO', 'Example Widgets', 'Consumer brand',
                      canalyst_path=Path({str(self.history)!r}),
                      output_path=Path({str(self.directory / 'model.xlsx')!r})),
    time_axis=TimeAxis(last_reported_period='Q4 FY25', hist_periods_kept=4),
    guidance=GuidanceData(values={{('revenue', 'O', 'mid'): 110, ('eps', 'O', 'mid'): 0.42}}),
)
"""
        path.write_text(config_text, encoding='utf-8')
        result = subprocess.run(
            [sys.executable, '-X', 'utf8', str(BUILDER / 'stage4_consensus_csv.py'), 'DEMO',
             '--config', str(path), '--csv', str(FIXTURE), '--source', 'Synthetic provider',
             '--snapshot-date', '2026-01-15'],
            capture_output=True, encoding='utf-8', timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        snippet = self.directory / 'DEMO_stage4_consensus_snippet.py'
        consensus = runpy.run_path(str(snippet))['CONSENSUS']
        self.assertEqual(consensus.values['revenue', 'O'], 110)
        self.assertEqual(consensus.values['revenue', 'BI'], 460)
        self.assertEqual(consensus.kpi_values['units', 'O'], 10.5)
        quarterly, annual = csv_forecast_periods(consensus.period_columns, 'Q4 FY25')
        self.assertEqual((quarterly[0], annual[0]), ('Q1 FY26', 'FY26'))
        revenue = build_base_case_revenue([quarterly[0], annual[0]], {}, consensus.values, 'Q4 FY25', {}, consensus.period_columns)
        self.assertEqual([row['base'] for row in revenue], [110, 460])

        press_release = self.directory / 'guidance.txt'
        press_release.write_text('We expect total revenue between $109 million and $111 million. Adjusted operating income of approximately $20 million.', encoding='utf-8')
        guidance = subprocess.run(
            [sys.executable, '-X', 'utf8', str(BUILDER / 'stage3_guidance.py'), 'DEMO', 'Q1 FY26',
             '--input', str(press_release), '--config', str(path)],
            capture_output=True, encoding='utf-8', timeout=30,
        )
        guide_trace = self.directory / 'DEMO_stage3_guidance_Q1_FY26.md'
        self.assertTrue(guide_trace.exists(), guidance.stdout + guidance.stderr)
        self.assertIn("('revenue', 'O', 'low')", guide_trace.read_text(encoding='utf-8'))

        research = self.directory / 'research.json'
        research.write_text(json.dumps({'guidance_track_record': {'archetype': 'in_line'}}), encoding='utf-8')
        stage5_command = [
            sys.executable, '-X', 'utf8', str(BUILDER / 'stage5_forecast_curves.py'), 'DEMO',
            '--rescaffold', '--canalyst-path', str(self.history), '--research-data', str(research),
            '--out-dir', str(self.directory),
        ]
        stage5 = subprocess.run(stage5_command, capture_output=True, encoding='utf-8', timeout=30)
        self.assertEqual(stage5.returncode, 0, stage5.stdout + stage5.stderr)
        trace = (self.directory / 'DEMO_stage5_trace.md').read_text(encoding='utf-8')
        self.assertIn('Q1 FY26', trace)
        self.assertIn('FY26: Base $460.0 vs cons $460.0', trace)
        check_path = self.directory / 'DEMO_stage4_check.json'
        check = json.loads(check_path.read_text(encoding='utf-8'))
        check['consensus_fingerprint'] = 'old-snapshot'
        check_path.write_text(json.dumps(check), encoding='utf-8')
        stale = subprocess.run(stage5_command, capture_output=True, encoding='utf-8', timeout=30)
        self.assertNotEqual(stale.returncode, 0)
        self.assertIn('differs from the snapshot verified by Stage 4', stale.stderr)

        path.write_text(config_text + f'\nimport runpy\nCONFIG.consensus = runpy.run_path({str(snippet)!r})["CONSENSUS"]\n', encoding='utf-8')
        check = self.directory / 'DEMO_stage4_check.json'
        with patch.object(audit_data_coverage, 'REPO_ROOT', self.directory), redirect_stdout(io.StringIO()):
            self.assertEqual(audit_data_coverage.audit('DEMO'), 0)
            self.assertEqual(json.loads(check.read_text(encoding='utf-8'))['pass_status'], 'PASS')
            artifact = self.directory / 'DEMO_stage4_consensus_input.json'
            artifact.unlink()
            self.assertEqual(audit_data_coverage.audit('DEMO'), 1)
            self.assertEqual(json.loads(check.read_text(encoding='utf-8'))['pass_status'], 'FAIL')


if __name__ == '__main__':
    unittest.main()
