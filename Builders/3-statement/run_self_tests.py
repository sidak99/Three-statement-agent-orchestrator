"""run_self_tests.py — run the audit-suite self-tests. Wired as validate_ticker pre-flight (G0).

These test the GATES THEMSELVES (not the models), to catch the class of bug that shipped on
2026-06-02: a silent suppression path inside an audit producing a false PASS. A gate is only
trustworthy if these are green.

  - test_period_dates     : the shared period-label parser (the Q1-2026->2020 regex bug)
  - test_audit_gates      : synthetic-fixture self-test (inject a known integrity break -> audit must FAIL)
  - test_detect_maintained: synthetic-fixture test of the maintained-vs-fresh classifier (a false 'FRESH'
                            would let a rebuild wipe a maintained model's hand-slotted actuals)

Run: `python run_self_tests.py`  (exits non-zero if any self-test fails).
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_HOOKS = HERE.parent.parent / '.claude' / 'hooks'
# (test_file, cwd) -- most live here; the Stop-hook core test lives in .claude/hooks and runs there.
TESTS = [
    ('test_period_dates.py', HERE),
    ('test_audit_gates.py', HERE),
    ('test_detect_maintained.py', HERE),
    ('test_reconcile.py', HERE),
    ('test_diagnostic_claim_gate.py', _HOOKS),
    ('test_continuous_work_gate.py', _HOOKS),
    ('test_stage_sequence.py', HERE),
    ('test_cons_quality_flags.py', HERE),
]


def main() -> int:
    bad = 0
    for t, cwd in TESTS:
        path = Path(cwd) / t
        if not path.exists():
            print(f"[SKIP] {t}: not found at {path}")
            continue
        r = subprocess.run([sys.executable, str(path)], capture_output=True, text=True, cwd=str(cwd))
        tail = (r.stdout + r.stderr).strip().splitlines()
        status = 'PASS' if r.returncode == 0 else 'FAIL'
        print(f"[{status}] {t}: {tail[-1] if tail else '(no output)'}")
        if r.returncode != 0:
            bad += 1
            for line in tail[-8:]:
                print(f"      {line}")
    print(f"\nSELF-TESTS: {len(TESTS) - bad}/{len(TESTS)} passed")
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
