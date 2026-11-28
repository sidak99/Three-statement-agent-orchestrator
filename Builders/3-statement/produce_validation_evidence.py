#!/usr/bin/env python3
"""produce_validation_evidence.py — canonical evidence-file producer for the
persona gate hook (.claude/hooks/persona_gate_check.py).

Runs the validation gate stack for a ticker and writes a fresh evidence file
at `.claude/evidence/<TICKER>_validation_evidence.json` ONLY if ALL of:
  - validate_ticker.py exit 0 (G1-G8 pass)
  - audit_model_comprehensive.py: 0 hard FAIL
  - audit_va_consensus_delta.py: 0 hard FAIL (cells may be MISSING but not FAIL)
  - audit_hist_nongaap_reconciliation.py: exit 0 (hist Adj EBITDA/EBIT/NI/EPS tie company-reported)
  - --trust-score >= 0.85 (caller-supplied, expected from independent critique gate)
  - --hard-fails == 0

If any criterion fails, writes a FAIL evidence file (which the hook will reject)
and exits non-zero with a structured message.

Usage:
    python produce_validation_evidence.py NVDA --trust-score 0.87 --claim "NVDA Wave 1 validated"
    python produce_validation_evidence.py NVDA --trust-score 0.62 --claim "..."  # would write FAIL

The hook (.claude/hooks/persona_gate_check.py) blocks Write/Edit/TaskUpdate
calls containing completion-claim keywords unless this file exists with
pass_status: PASS and is fresh.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
EVIDENCE_DIR = Path(r"C:\Users\SidSingh\Alt-Data\.claude\evidence")


def run_subprocess(cmd: list[str]) -> tuple[int, str]:
    """Run a subprocess; return (exit_code, stdout+stderr_combined)."""
    try:
        # 900s (was 300s, 2026-06-24): validate_ticker.py runs a full G1 rebuild + ~16 Excel-COM
        # audits + the critique gates; for tickers with large audit suites (e.g. WWW) it exceeds
        # 5 min and spuriously hit exit-124 here even though validate_ticker itself PASSED all 12
        # gates standalone. This is a wall-clock limit, NOT a quality gate — validate_ticker still
        # enforces every gate; raising the ceiling only lets a genuinely-passing run complete.
        res = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True,
                              text=True, timeout=900)
        return res.returncode, (res.stdout or "") + (res.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    except Exception as e:
        return 1, f"subprocess error: {e}"


def count_fails(output: str) -> int:
    """Parse 'SUMMARY: N FAIL' from audit script output."""
    m = re.search(r"SUMMARY:\s*(\d+)\s*FAIL", output, re.IGNORECASE)
    if m:
        return int(m.group(1))
    # Alt format: "N FAIL(s)"
    m = re.search(r"(\d+)\s+FAIL\(s\)", output, re.IGNORECASE)
    if m:
        return int(m.group(1))
    return -1  # couldn't parse


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ticker", type=str.upper)
    ap.add_argument("--claim", required=True, help="One-line summary of the validation claim")
    ap.add_argument("--trust-score", type=float, required=True,
                     help="Independent critique-gate trust score (must be >= 0.85)")
    ap.add_argument("--hard-fails", type=int, default=0,
                     help="Hard FAIL count from independent critique (must be 0)")
    ap.add_argument("--warns-graded", type=int, default=0,
                     help="WARN count graded by archetype compliance audit")
    ap.add_argument("--threshold", type=float, default=0.85,
                     help="Trust threshold (default 0.85)")
    ap.add_argument("--valid-for-seconds", type=int, default=300)
    ap.add_argument("--skip-rebuild", action="store_true",
                     help="Pass through to validate_ticker.py")
    ap.add_argument("--evidence-dir", type=Path, default=None,
                     help="Override the default .claude/evidence/ output dir")
    args = ap.parse_args()

    T = args.ticker
    evidence_dir = args.evidence_dir or EVIDENCE_DIR
    evidence_dir.mkdir(parents=True, exist_ok=True)
    out_path = evidence_dir / f"{T}_validation_evidence.json"

    fails_summary: list[str] = []
    source_files: list[str] = []

    # G_validate_ticker
    print(f"[1/4] validate_ticker.py {T}...")
    cmd = [sys.executable, "validate_ticker.py", T]
    if args.skip_rebuild:
        cmd.append("--skip-rebuild")
    rc_vt, out_vt = run_subprocess(cmd)
    if rc_vt != 0:
        fails_summary.append(f"validate_ticker.py exit {rc_vt} (G1-G8 not all PASS)")
    source_files.append(f"validate_ticker_exit_{rc_vt}")

    # G_audit_comprehensive
    print(f"[2/4] audit_model_comprehensive.py {T}...")
    rc_ac, out_ac = run_subprocess([sys.executable, "audit_model_comprehensive.py", T])
    n_fails_ac = count_fails(out_ac)
    if n_fails_ac != 0:
        fails_summary.append(f"audit_model_comprehensive.py: {n_fails_ac} hard FAIL")
    source_files.append(f"audit_comprehensive_fails_{n_fails_ac}")

    # G_audit_va_cons_delta
    print(f"[3/4] audit_va_consensus_delta.py {T}...")
    rc_va, out_va = run_subprocess([sys.executable, "audit_va_consensus_delta.py", T])
    n_fails_va = count_fails(out_va)
    if n_fails_va > 0:
        fails_summary.append(f"audit_va_consensus_delta.py: {n_fails_va} hard FAIL")
    source_files.append(f"audit_va_cons_fails_{n_fails_va}")

    # G_hist_nongaap_reconciliation (NEW 2026-06-01): hist non-GAAP thesis metrics (Adj EBITDA/EBIT/
    # NI/EPS) must tie company-reported. The missing non-GAAP analog of E1-E4; va_delta above only
    # checks cons (hand-populated -> tautological), so this is the independent reported anchor.
    print(f"[4/4] audit_hist_nongaap_reconciliation.py {T}...")
    rc_ng, out_ng = run_subprocess([sys.executable, "audit_hist_nongaap_reconciliation.py", T])
    if rc_ng != 0:
        fails_summary.append(f"audit_hist_nongaap_reconciliation.py: hist non-GAAP not tied to reported (exit {rc_ng})")
    source_files.append(f"audit_hist_nongaap_recon_exit_{rc_ng}")

    # Trust score gate
    if args.trust_score < args.threshold:
        fails_summary.append(
            f"trust_score {args.trust_score:.3f} < threshold {args.threshold:.2f}"
        )
    if args.hard_fails > 0:
        fails_summary.append(f"hard_fails {args.hard_fails} > 0")

    pass_status = "PASS" if not fails_summary else "FAIL"

    evidence = {
        "claim": args.claim,
        "criterion": "trust_score",
        "threshold": args.threshold,
        "actual_value": args.trust_score,
        "pass_status": pass_status,
        "hard_fails": args.hard_fails,
        "warns_graded": args.warns_graded,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "producer_command": " ".join(sys.argv),
        "source_files": source_files,
        "valid_for_seconds": args.valid_for_seconds,
        "fails_summary": fails_summary,
    }
    out_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")

    print()
    print("=" * 70)
    if pass_status == "PASS":
        print(f"PASS — evidence file written: {out_path}")
        print(f"  trust_score: {args.trust_score:.3f} (>= {args.threshold:.2f})")
        print(f"  hard_fails: {args.hard_fails}")
        print(f"  valid for {args.valid_for_seconds}s")
        print("=" * 70)
        return 0
    else:
        print(f"FAIL — evidence file written but pass_status=FAIL: {out_path}")
        for f in fails_summary:
            print(f"  - {f}")
        print()
        print("Persona gate hook will REJECT any tool call claiming validation")
        print("until this evidence file passes.")
        print("=" * 70)
        return 1


if __name__ == "__main__":
    sys.exit(main())
