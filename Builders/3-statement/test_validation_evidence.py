"""Regression tests for fail-closed evidence production."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import produce_validation_evidence as evidence


class ValidationEvidenceTests(unittest.TestCase):
    def produce(self, consensus_result: tuple[int, str], trust: str = '0.87') -> tuple[int, dict]:
        with tempfile.TemporaryDirectory() as directory:
            args = [
                'produce_validation_evidence.py', 'TEST', '--claim', 'Synthetic validation',
                '--trust-score', trust, '--evidence-dir', directory,
            ]
            audit_results = [(0, ''), (0, 'SUMMARY: 0 FAIL'), consensus_result, (0, '')]
            with (
                patch.object(sys, 'argv', args),
                patch.object(evidence, 'run_subprocess', side_effect=audit_results),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                code = evidence.main()
            document = json.loads((Path(directory) / 'TEST_validation_evidence.json').read_text())
            return code, document

    def test_passing_audits_write_pass(self):
        code, document = self.produce((0, 'SUMMARY: 0 FAIL(s)'))
        self.assertEqual((code, document['pass_status']), (0, 'PASS'))

    def test_consensus_failure_cannot_be_masked_by_clean_summary(self):
        code, document = self.produce((1, 'SUMMARY: 0 FAIL(s), 2 WIRING-BUG(s)'))
        self.assertEqual((code, document['pass_status']), (1, 'FAIL'))

    def test_missing_or_timed_out_audit_cannot_pass(self):
        for result in ((0, 'no summary'), (124, 'timed out')):
            with self.subTest(result=result):
                code, document = self.produce(result)
                self.assertEqual((code, document['pass_status']), (1, 'FAIL'))

    def test_insufficient_trust_cannot_pass(self):
        code, document = self.produce((0, 'SUMMARY: 0 FAIL(s)'), trust='0.60')
        self.assertEqual((code, document['pass_status']), (1, 'FAIL'))


if __name__ == '__main__':
    unittest.main()
