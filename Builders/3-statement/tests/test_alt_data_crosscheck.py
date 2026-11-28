"""Tests for the portable alternative-data cross-check."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import alt_data_crosscheck as alt

EXAMPLE = Path(__file__).resolve().parents[3] / 'examples' / 'alt-data'


class AltDataCrosscheckTests(unittest.TestCase):
    def setUp(self):
        self.config, self.periods = alt.load_config(EXAMPLE / 'retail_config.json')
        self.observations = alt.read_csv(EXAMPLE / 'retail_observations.csv')
        self.as_of = date(2026, 7, 15)

    def cross_check(self):
        result = alt.compare(self.config, self.periods, self.observations, self.as_of)
        return {period['label']: period for period in result['periods']}

    def test_compares_like_period_growth(self):
        results = self.cross_check()
        self.assertAlmostEqual(results['Q2 FY25']['signal_vs_reported_pp'], 2)
        pending = results['Q2 FY26']
        self.assertAlmostEqual(pending['signal_growth_pct'], 20)
        self.assertAlmostEqual(pending['base_case_growth_pct'], 8)
        self.assertAlmostEqual(pending['signal_vs_base_case_pp'], 12)
        self.assertIsNone(pending['reported_growth_pct'])

    def test_partial_period_excludes_later_observations(self):
        current = self.cross_check()['Q3 FY26']
        self.assertEqual(current['coverage'], 'incomplete_period')
        self.assertEqual(current['observations'], 1)
        self.assertEqual(current['signal_total'], 10)
        self.assertIsNone(current['signal_growth_pct'])

    def test_insufficient_prior_coverage_suppresses_growth(self):
        del self.observations[date(2025, 4, 30)]
        results = self.cross_check()
        self.assertEqual(results['Q2 FY25']['coverage'], 'insufficient_observations')
        self.assertIsNone(results['Q2 FY26']['signal_vs_base_case_pp'])

    def test_duplicate_csv_dates_raise(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'observations.csv'
            path.write_text('date,value\n2025-07-01,1\n2025-07-01,2\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Duplicate observation'):
                alt.read_csv(path)

    def test_invalid_period_config_raises(self):
        self.config['periods'][2]['prior_period'] = 'Q3 FY26'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config.json'
            path.write_text(json.dumps(self.config), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'earlier configured period'):
                alt.load_config(path)

    def test_unrecognized_snowflake_identifier_raises(self):
        self.config['snowflake']['value_column'] = 'UNSAFE COLUMN'
        with self.assertRaisesRegex(ValueError, 'standard unquoted names'):
            alt.snowflake_query(self.config, date(2024, 4, 1), self.as_of)

    def test_snowflake_query_uses_bound_parameters_and_named_connection(self):
        sql, params = alt.snowflake_query(self.config, date(2024, 4, 1), self.as_of)
        self.assertIn('FROM IDENTIFIER(?)', sql)
        self.assertNotIn('RETAIL_SPEND', sql)
        self.assertEqual(params, ('RESEARCH.ALT_DATA.RETAIL_SPEND', '2024-04-01', '2026-07-15'))
        snowflake = ModuleType('snowflake')
        snowflake.connector = ModuleType('snowflake.connector')
        snowflake.connector.connect = MagicMock()
        connection = snowflake.connector.connect.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.__iter__.return_value = iter([(date(2026, 6, 30), 48.0)])
        cursor.sfqid = 'synthetic-query-id'
        with patch.dict(sys.modules, {'snowflake': snowflake, 'snowflake.connector': snowflake.connector}):
            observations, query_id = alt.read_snowflake('research', sql, params)
        snowflake.connector.connect.assert_called_once_with(connection_name='research', paramstyle='qmark')
        cursor.execute.assert_called_once_with(sql, params)
        self.assertEqual(observations, {date(2026, 6, 30): 48.0})
        self.assertEqual(query_id, 'synthetic-query-id')


if __name__ == '__main__':
    unittest.main()
