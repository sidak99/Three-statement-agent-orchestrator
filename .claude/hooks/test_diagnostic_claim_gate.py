"""Synthetic self-test for diagnostic_claim_gate.analyze (the Stop-hook core).

Asserts: a negative/diagnostic claim WITHOUT shown evidence blocks; the SAME claim WITH primary-data
evidence does not; neutral text never blocks. Includes the three real claims from 2026-06-03 that
direct observation disproved. Run: python test_diagnostic_claim_gate.py  (exit 0 = pass).
"""
import sys
from diagnostic_claim_gate import analyze


def main():
    R = []

    def chk(name, text, expect_block):
        got = analyze(text)['block']
        ok = got == expect_block
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: block={got} (expected {expect_block})")
        R.append(ok)

    # --- should BLOCK: negative/diagnostic claim, no evidence ---
    chk('canalyst-doesnt-balance (no ev)', "The model's imbalance means Canalyst's data doesn't balance for FY2024.", True)
    chk('canalyst-gaap-only (no ev)', "Non-GAAP can't reconcile against Canalyst because Canalyst is GAAP-only.", True)
    chk('unrecoverable (no ev)', "I checked and the wiped workbook is unrecoverable; no backup exists.", True)
    chk('source-artifact (no ev)', "This is an IPO-transition source artifact, not a model defect.", True)
    chk('not-found (no ev)', "The KPI rows are not found in the workbook, so they must be sourced from IR.", True)
    chk('canalyst-lacks (no ev)', "Canalyst lacks a Q1-2027 column.", True)

    # --- should NOT block: same claim WITH shown primary-data evidence ---
    chk('balance claim WITH evidence',
        "Canalyst does not balance? No -- r915 Total Assets = 4,884.9, r954 Total L&SE = 4,884.9, diff = 0.0.", False)
    chk('recovery claim WITH evidence',
        "```\nfind_recovery_copies: 24 copies found\n```\nIt is NOT unrecoverable -- the archive has it.", False)
    chk('verified phrasing',
        "I verified at source that Canalyst has non-GAAP rows: r76 Non-GAAP product gross profit = 920.7.", False)

    # --- should NOT block: neutral / positive text ---
    chk('neutral progress', "Rebuilt SNOW; integrity 0 FAIL, 92 OK. Moving to the forecast curves.", False)
    chk('hypothesis phrasing', "NOT YET VERIFIED -- I need to check whether Canalyst balances; running it now.", False)

    if all(R):
        print("\nALL DIAGNOSTIC-CLAIM-GATE SELF-TESTS PASS")
        sys.exit(0)
    print("\nDIAGNOSTIC-CLAIM-GATE SELF-TEST FAILURE")
    sys.exit(1)


if __name__ == '__main__':
    main()
