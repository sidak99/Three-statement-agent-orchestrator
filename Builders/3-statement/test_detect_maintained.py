"""Synthetic-fixture self-test for detect_maintained_model.detect_manual_cols.

Tests the detection LOGIC against KNOWN inputs (no real workbook), so a bug in the classifier itself
is caught -- a false 'FRESH' is the dangerous failure (a rebuild then wipes a maintained model).
Built 2026-06-03 after the first detector version shipped with bugs (TypeError + garbage frontiers);
per the "test the code you write against known inputs" rule (cf. test_audit_gates.py).

Run: python test_detect_maintained.py   (exit 0 = all pass, 1 = a case failed)
"""
from __future__ import annotations
import sys
from detect_maintained_model import detect_manual_cols, KEY_ROWS, _MIN_LITERALS

PF = '=Pasted_financials!Z37'   # a hist Canalyst-link formula
FC = '=IF(AND(ISNUMBER(Build!AE15)),Build!AE15,AA232*1.1)'  # a forecast formula


def _getters(formula_cells: dict, labels: dict):
    """formula_cells: {(row,col): value-or-formula}; labels: {col: period-label}."""
    return (lambda r, c: formula_cells.get((r, c)),
            lambda r, c: labels.get(c) if r == 3 else None)


def _case(name, formula_cells, labels, expect_periods):
    gf, gl = _getters(formula_cells, labels)
    got = sorted(mc['period'] for mc in detect_manual_cols(gf, gl, cols=range(11, 40)))
    exp = sorted(expect_periods)
    ok = got == exp
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: detected {got} (expected {exp})")
    return ok


def main():
    results = []

    # 1. MAINTAINED: col 31 has revenue + SBC as hardcoded literals (a hand-slotted actual).
    fc = {(232, c): PF for c in range(11, 31)}            # hist cols: PF links
    fc.update({(159, c): PF for c in range(11, 31)})
    fc.update({(232, 31): 1234.5, (159, 31): 433.657})   # the manual slot (>=2 literals)
    fc.update({(232, c): FC for c in range(32, 40)})      # later forecast cols: formulas
    labels = {c: f'Q{((c-11)%4)+1}-202{(c-11)//4}' for c in range(11, 40)}
    labels[31] = 'Q1-2027'
    results.append(_case('maintained slot (rev+SBC literal)', fc, labels, ['Q1-2027']))

    # 2. FRESH: every driver row is a formula/PF-link.
    fc2 = {(232, c): (PF if c <= 30 else FC) for c in range(11, 40)}
    fc2.update({(159, c): (PF if c <= 30 else FC) for c in range(11, 40)})
    results.append(_case('fresh (all formulas)', fc2, labels, []))

    # 3. BELOW THRESHOLD: only ONE literal driver row -> not flagged.
    fc3 = dict(fc2); fc3[(232, 31)] = 9999.0   # single literal
    results.append(_case('single literal (below threshold)', fc3, labels, []))

    # 4. LITERAL ZEROS: zeros are not real actuals -> not flagged.
    fc4 = dict(fc2); fc4[(232, 31)] = 0; fc4[(159, 31)] = 0
    results.append(_case('literal zeros (ignored)', fc4, labels, []))

    # 5. NO LABEL: a literal in a column with no period label is ignored (trailing junk col).
    fc5 = {(232, 35): 100.0, (159, 35): 50.0}
    labels5 = {c: labels[c] for c in range(11, 35)}   # col 35 has no label
    results.append(_case('literal in unlabeled col (ignored)', fc5, labels5, []))

    # 6. TWO manual slots (e.g. two quarters hand-added).
    fc6 = dict(fc2); fc6[(232, 31)] = 1.0; fc6[(159, 31)] = 2.0; fc6[(91, 32)] = 3.0; fc6[(125, 32)] = 4.0
    labels6 = dict(labels); labels6[32] = 'Q2-2027'
    results.append(_case('two manual slots', fc6, labels6, ['Q1-2027', 'Q2-2027']))

    print(f"\n  threshold _MIN_LITERALS={_MIN_LITERALS}, KEY_ROWS={list(KEY_ROWS.values())}")
    if all(results):
        print("ALL DETECT-MAINTAINED SELF-TESTS PASS")
        sys.exit(0)
    print("DETECT-MAINTAINED SELF-TEST FAILURE")
    sys.exit(1)


if __name__ == '__main__':
    main()
