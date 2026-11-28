"""Synthetic-fixture self-test for reconcile_canalyst_vs_model.reconcile_core.

Tests the comparison LOGIC against KNOWN inputs (no workbook), so a bug in the reconciler itself is
caught. The dangerous failure here is a coverage hole reading as a pass -> a None on EITHER side MUST
be classified GAP, never OK. Built 2026-06-03 (test-first, per Sid).

Run: python test_reconcile.py   (exit 0 = all pass)
"""
from __future__ import annotations
import sys
from reconcile_canalyst_vs_model import reconcile_core


def _status(obs, **kw):
    return reconcile_core([obs], **kw)[0]['status']


def main():
    results = []

    def check(name, got, exp):
        ok = got == exp
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: got {got} (expected {exp})")
        results.append(ok)

    base = {'concept': 'Total L&E', 'period': 'FY2024', 'statement': 'BS'}

    # 1. exact match -> OK
    check('exact match', _status({**base, 'model': 4884.9, 'canalyst': 4884.9}), 'OK')
    # 2. within abs tol (1.0) -> OK
    check('within abs tol', _status({**base, 'model': 4885.5, 'canalyst': 4884.9}), 'OK')
    # 3. the BIRK break (+355.8 on ~4885) -> DIVERGE
    check('BIRK-style break', _status({**base, 'model': 5240.7, 'canalyst': 4884.9}), 'DIVERGE')
    # 4. within pct tol (0.5% of 10000 = 50) -> OK
    check('within pct tol', _status({**base, 'model': 10040.0, 'canalyst': 10000.0}), 'OK')
    # 5. just beyond pct tol -> DIVERGE
    check('beyond pct tol', _status({**base, 'model': 10060.0, 'canalyst': 10000.0}), 'DIVERGE')
    # 6. canalyst None (not discovered/aligned) -> GAP (NOT OK) -- the critical coverage-hole case
    check('canalyst missing -> GAP', _status({**base, 'model': 4884.9, 'canalyst': None}), 'GAP')
    # 7. model None -> GAP
    check('model missing -> GAP', _status({**base, 'model': None, 'canalyst': 4884.9}), 'GAP')
    # 8. both None -> GAP (never OK)
    check('both None -> GAP', _status({**base, 'model': None, 'canalyst': None}), 'GAP')
    # 9. negative values (e.g. CFF) compare correctly
    check('negative match', _status({**base, 'model': -355.8, 'canalyst': -355.8}), 'OK')
    check('negative diverge', _status({**base, 'model': -355.8, 'canalyst': -200.0}), 'DIVERGE')
    # 10. zero canalyst, small model diff within abs tol
    check('zero canalyst within abs', _status({**base, 'model': 0.5, 'canalyst': 0.0}), 'OK')

    # batch: a coverage hole must not be hidden among OKs
    batch = reconcile_core([
        {**base, 'model': 100.0, 'canalyst': 100.0},
        {**base, 'model': 100.0, 'canalyst': None},     # GAP
        {**base, 'model': 200.0, 'canalyst': 150.0},    # DIVERGE
    ])
    statuses = sorted(f['status'] for f in batch)
    check('batch statuses', statuses, sorted(['OK', 'GAP', 'DIVERGE']))

    if all(results):
        print("\nALL RECONCILE-CORE SELF-TESTS PASS")
        sys.exit(0)
    print("\nRECONCILE-CORE SELF-TEST FAILURE")
    sys.exit(1)


if __name__ == '__main__':
    main()
