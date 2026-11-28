"""test_stage_sequence.py — wrapper so run_self_tests.py (G0) covers the stage-sequence gate.

The real cases live in audit_stage_sequence._self_test() (deterministic, pure evaluate()).
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from audit_stage_sequence import _self_test

if __name__ == '__main__':
    sys.exit(0 if _self_test() else 1)
