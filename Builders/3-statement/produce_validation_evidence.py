#!/usr/bin/env python3
"""produce_validation_evidence.py — canonical evidence-file producer for the
persona gate hook (.claude/hooks/persona_gate_check.py).

Runs the validation gate stack for a ticker and writes a fresh evidence file
at `.claude/evidence/<TICKER>_validation_evidence.json` ONLY if ALL of:
  - validate_ticker.py exit 0 (all required gates pass)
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
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from project_paths import BUILDER_DIR, EVIDENCE_DIR

def run_subprocess(cmd: list[str]) -> tuple[int, str]:
    """Run a subprocess; return (exit_code, stdout+stderr_combined)."""
    try:
        # 900s (was 300s, 2026-06-24): validate_ticker.py runs a full G1 rebuild + ~16 Excel-COM
        # audits + the critique gates; for tickers with large audit suites (e.g. WWW) it exceeds
        # 5 min and spuriously hit exit-124 here even though validate_ticker itself PASSED all 12
        # gates standalone. This is a wall-clock limit, NOT a quality gate — validate_ticker still
        # enforces every gate; raising the ceiling only lets a genuinely-passing run complete.
        res = subprocess.run(cmd, cwd=BUILDER_DIR, capture_output=True,
                              encoding="utf-8", timeout=900)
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
    os.environ["PYTHONUTF8"] = "1"
    os.environ["PYTHONIOENCODING"] = "utf-8"

    if not 0 <= args.trust_score <= 1 or not 0 <= args.threshold <= 1:
        ap.error('trust score and threshold must be between 0 and 1')
    if args.hard_fails < 0 or args.warns_graded < 0 or args.valid_for_seconds <= 0:
        ap.error('audit counts must be non-negative and the validity window must be positive')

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
        fails_summary.append(f"validate_ticker.py exit {rc_vt} (validation gates did not pass)")
    source_files.append(f"validate_ticker_exit_{rc_vt}")

    summary_audits = (
        ("audit_model_comprehensive.py", "audit_comprehensive"),
        ("audit_va_consensus_delta.py", "audit_va_cons"),
    )
    for index, (script, evidence_key) in enumerate(summary_audits, start=2):
        print(f"[{index}/4] {script} {T}...")
        return_code, output = run_subprocess([sys.executable, script, T])
        n_fails = count_fails(output)
        if return_code != 0:
            fails_summary.append(f"{script}: exit {return_code}")
        if n_fails < 0:
            fails_summary.append(f"{script}: no readable audit summary")
        elif n_fails:
            fails_summary.append(f"{script}: {n_fails} hard FAIL")
        source_files.append(f"{evidence_key}_fails_{n_fails}")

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
    # Publish a complete JSON document for readers watching the evidence directory.
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=evidence_dir, delete=False) as pending:
        pending_path = Path(pending.name)
        try:
            json.dump(evidence, pending, indent=2)
            pending.close()
            os.replace(pending_path, out_path)
        finally:
            pending.close()
            pending_path.unlink(missing_ok=True)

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
