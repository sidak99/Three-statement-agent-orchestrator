"""Run the self-tests used by the validation preflight (G0)."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOKS = HERE.parent.parent / '.claude' / 'hooks'
TESTS = [
    HERE / 'test_period_dates.py',
    HERE / 'test_audit_gates.py',
    HERE / 'test_detect_maintained.py',
    HERE / 'test_reconcile.py',
    HOOKS / 'test_diagnostic_claim_gate.py',
    HOOKS / 'test_continuous_work_gate.py',
    HOOKS / 'test_approval_gate_check.py',
    HERE / 'test_stage_sequence.py',
    HERE / 'test_cons_quality_flags.py',
    HERE / 'test_validation_evidence.py',
]


def main() -> int:
    failures = 0
    env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}
    for path in TESTS:
        try:
            result = subprocess.run(
                [sys.executable, str(path)], capture_output=True, encoding='utf-8',
                cwd=path.parent, env=env, timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            print(f"[FAIL] {path.name}: {exc}")
            failures += 1
            continue
        tail = (result.stdout + result.stderr).strip().splitlines()
        if result.returncode == 0 and not any(line.lstrip().startswith('SKIP:') for line in tail):
            print(f"[PASS] {path.name}: {tail[-1] if tail else '(no output)'}")
        else:
            failures += 1
            print(f"[FAIL] {path.name} (exit {result.returncode})")
            for line in tail[-8:]:
                print(f"      {line}")
    print(f"\nSELF-TESTS: {len(TESTS) - failures}/{len(TESTS)} passed")
    return int(failures > 0)


if __name__ == '__main__':
    sys.exit(main())
