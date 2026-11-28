"""audit_critique_quant_claims.py - L6 critique verifier (regex-first).

Defense-in-depth layer L6 — verifies quantitative claims in adversarial-critique
output against the live workbook. Catches the today's-NVDA-critique class:
critique agent hand-calc-ed "FY28 FCF +14.8% vs cons" but the actual model r197
value was +2.7%. The −0.10 deduction based on that mis-calc shouldn't have stuck.

Strategy: regex-first (0 LLM tokens). For structured claims like:
  - "<Metric> <Period> +X.X% vs cons" → look up cells, verify delta
  - "Model r<NNN> at FY<YY> = $X" → look up cell, verify value
Falls back to "claim cannot be regex-verified" for prose claims; those flagged
for analyst manual review.

Usage:
    python audit_critique_quant_claims.py <TICKER> [--critique-file <path>]

If --critique-file omitted, scans Builders/3-statement/critiques/<TICKER>_<DATE>.md
(most recent dated file).

Emits <TICKER>_critique_verification.json with per-claim verification.
"""
from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

REPO = Path(__file__).resolve().parent

# Patterns we can verify deterministically:
# Pattern 1: "<Metric> <FYxx[E]> [+-]X.X% vs cons"
P_PCT_VS_CONS = re.compile(
    r"\b(Revenue|Gross Profit|Adj EBITDA|Adj EBIT|Adj NI|EPS|FCF|GAAP\s*GM)\s+"
    r"(FY\d{2,4}E?|Q\d-?\d{4}E?|H\d-?\d{4}E?)\s+"
    r"([+\-−]\d+\.\d+)%",
    re.IGNORECASE,
)
# Pattern 2: "Model r<NNN> ... = \$<value>(M|B)"
P_CELL_VALUE = re.compile(
    r"\bModel\s+r(\d{2,3})\s+(?:at\s+|FY\d{2,4}E?\s+|=\s*|in\s+)?(?:FY\d{2,4}E?\s*)?[=:]\s*\$?([\d,]+\.?\d*)\s*([BM])?",
    re.IGNORECASE,
)
# Pattern 3: simple "$<value>(B|M) vs cons \$<value>(B|M)" with diff
P_DOLLAR_VS_CONS = re.compile(
    r"\$([\d,]+\.?\d*)\s*([BM])?\s+vs\s+cons\s+\$([\d,]+\.?\d*)\s*([BM])?",
    re.IGNORECASE,
)


def _normalize(num_str: str) -> float:
    """Parse a number with optional commas + M/B suffix to float ($M)."""
    return float(num_str.replace(",", ""))


def _scale(suffix: str | None) -> float:
    if not suffix:
        return 1.0
    return 1000.0 if suffix.upper() == "B" else 1.0


def _find_metric_cell(ws_model, metric: str, period_label: str):
    """Map (metric, period_label) → (row, col) on the Model tab. Returns
    (model_val, cons_val, row) or (None, None, None) if not found."""
    metric_map = {
        "revenue":       (10, 17),
        "gross profit":  (29, 35),
        "adj ebitda":    (70, 77),
        "adj ebit":      (91, 98),
        "adj ni":        (125, 130),
        "eps":           (129, None),
        "fcf":           (197, None),
        "gaap gm":       (32, None),  # GM% row
    }
    key = metric.lower().strip()
    if "gross profit" in key:
        key = "gross profit"
    if "gaap" in key and "gm" in key.replace("a", ""):
        key = "gaap gm"
    if key not in metric_map:
        return None, None, None
    mrow, crow = metric_map[key]

    # Find period col on Model row 3. Periods like "Q2-2027E", "FY2028E", "H1-2026E"
    pn = period_label.replace(" ", "").upper().lstrip("+-").replace("FY", "FY")
    # Normalize FY28E → FY2028E
    fy_m = re.match(r"FY(\d{2,4})E?", pn)
    if fy_m:
        y = fy_m.group(1)
        if len(y) == 2:
            y = f"20{y}"
        pn = f"FY{y}E"
    for c in range(11, 73):
        v = ws_model.cell(3, c).value
        if v is None:
            continue
        vs = str(v).replace(" ", "").upper()
        if vs == pn or vs == pn.rstrip("E"):
            mval = ws_model.cell(mrow, c).value
            cval = ws_model.cell(crow, c).value if crow else None
            return mval, cval, mrow
    return None, None, mrow


def verify_critique(ticker: str, critique_path: Path) -> dict:
    if not critique_path.exists():
        return {"error": f"critique file not found: {critique_path}"}
    text = critique_path.read_text(encoding="utf-8", errors="replace")

    config_mod = importlib.import_module(f"{ticker.lower()}_config")
    cfg = config_mod.CONFIG
    wb_path = Path(str(cfg.identity.output_path))
    if not wb_path.exists():
        return {"error": f"workbook not found: {wb_path}"}
    wb = openpyxl.load_workbook(wb_path, data_only=True)
    ws_model = wb["Model"]

    verifications = []

    # Pattern 1: % vs cons claims
    for m in P_PCT_VS_CONS.finditer(text):
        metric, period, pct_claim = m.group(1), m.group(2), m.group(3)
        # Normalize - / + / unicode minus
        pct_claim_clean = pct_claim.replace("−", "-")
        try:
            claimed_pct = float(pct_claim_clean)
        except ValueError:
            continue
        mval, cval, row = _find_metric_cell(ws_model, metric, period)
        if mval is None or cval is None or not isinstance(mval, (int, float)) or not isinstance(cval, (int, float)):
            verifications.append({
                "claim_type": "pct_vs_cons",
                "metric": metric, "period": period,
                "claimed_pct": claimed_pct,
                "actual_pct": None,
                "status": "UNVERIFIABLE",
                "reason": "cells empty / not numeric (workbook may need Excel evaluation)",
            })
            continue
        if cval == 0:
            continue
        actual_pct = (mval / cval - 1) * 100
        gap = abs(claimed_pct - actual_pct)
        status = "VERIFIED" if gap < 1.0 else "MISMATCH"
        verifications.append({
            "claim_type": "pct_vs_cons",
            "metric": metric, "period": period,
            "claimed_pct": claimed_pct,
            "actual_pct": round(actual_pct, 2),
            "gap_pp": round(gap, 2),
            "status": status,
            "row": row,
            "model_value": round(mval, 1),
            "cons_value": round(cval, 1),
        })

    # Pattern 2: Model r<NNN> = $<value> claims
    for m in P_CELL_VALUE.finditer(text):
        row = int(m.group(1))
        val_str = m.group(2)
        suffix = m.group(3)
        try:
            claimed_val = _normalize(val_str) * _scale(suffix)
        except ValueError:
            continue
        # Verify against ANY period column of the row (quarterly OR annual). A bare "r<N>=<val>"
        # citation carries no period, so match the claimed value against EVERY populated cell in the
        # row and take the best fit: VERIFIED if it ties any period within 5%; MISMATCH only if the
        # row is populated but NO period matches. (Fix 2026-06-23: the prior logic compared only to
        # the latest annual col, so a QUARTERLY citation — e.g. "r125 = 58.54" = a Q1-26 value —
        # false-MISMATCHed the FY31 annual [437.3] and blocked G12c; KTB 2026-06-23.)
        best = None  # (gap_pct, col, cell_val)
        for c in range(3, 75):
            cell_val = ws_model.cell(row, c).value
            if isinstance(cell_val, (int, float)) and cell_val != 0:
                gap_pct = abs(claimed_val - cell_val) / abs(cell_val) * 100
                if best is None or gap_pct < best[0]:
                    best = (gap_pct, c, cell_val)
        if best is not None:
            gap_pct, c, cell_val = best
            status = "VERIFIED" if gap_pct < 5 else "MISMATCH"
            verifications.append({
                "claim_type": "cell_value",
                "row": row, "col": get_column_letter(c),
                "claimed_val": claimed_val,
                "actual_val": round(cell_val, 1),
                "gap_pct": round(gap_pct, 1),
                "status": status,
                "note": ("matched best-fit period col" if status == "VERIFIED"
                         else "claimed value matches NO period of this row"),
            })

    n_verified = sum(1 for v in verifications if v["status"] == "VERIFIED")
    n_mismatch = sum(1 for v in verifications if v["status"] == "MISMATCH")
    n_unverif = sum(1 for v in verifications if v["status"] == "UNVERIFIABLE")

    return {
        "ticker": ticker,
        "audit": "critique_quant_claims",
        "gate_type": "L6_critique_verification",
        "critique_file": str(critique_path),
        "generated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "pass_status": "PASS" if n_mismatch == 0 else "FAIL",
        "counts": {
            "total_claims_extracted": len(verifications),
            "verified": n_verified,
            "mismatches": n_mismatch,
            "unverifiable": n_unverif,
        },
        "verifications": verifications,
        "guidance": (
            f"PASS - {n_verified} quantitative claims verified against live model "
            f"(0 mismatches). {n_unverif} unverifiable (workbook may need Excel eval)."
            if n_mismatch == 0 else
            f"FAIL - {n_mismatch} critique claim(s) MISMATCH live model values. "
            "REJECT the deductions based on these claims. Re-spawn critique with "
            "the verifier's corrected values, OR have the analyst hand-check the "
            "mismatched claims."
        ),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("ticker", type=str.upper)
    ap.add_argument("--critique-file", type=Path, default=None,
                    help="Path to critique .md file. Default: most recent in critiques/<TICKER>_*.md")
    args = ap.parse_args()

    if args.critique_file:
        critique_path = args.critique_file
    else:
        candidates = sorted((REPO / "critiques").glob(f"{args.ticker}_*.md"),
                             key=lambda p: p.stat().st_mtime, reverse=True)
        if not candidates:
            print(f"ERROR: no critique file found in critiques/{args.ticker}_*.md")
            sys.exit(2)
        critique_path = candidates[0]
        print(f"[verifier] Using most recent critique: {critique_path.name}")

    sys.path.insert(0, str(REPO / "config_examples"))
    result = verify_critique(args.ticker, critique_path)
    if "error" in result:
        print(f"ERROR: {result['error']}")
        sys.exit(2)

    # Print summary
    counts = result["counts"]
    print(f"\nCritique quant-claim verifier - {args.ticker}")
    print(f"  Critique: {Path(result['critique_file']).name}")
    print(f"  Extracted: {counts['total_claims_extracted']} claims")
    print(f"  VERIFIED: {counts['verified']}")
    print(f"  MISMATCH: {counts['mismatches']}")
    print(f"  UNVERIFIABLE: {counts['unverifiable']}")
    print(f"  Status: {result['pass_status']}")

    if counts["mismatches"] > 0:
        print("\nMISMATCHES (critique deductions based on these should be REJECTED):")
        for v in result["verifications"]:
            if v["status"] == "MISMATCH":
                print(f"  - {v}")

    # Write artifact
    config_mod = importlib.import_module(f"{args.ticker.lower()}_config")
    out_dir = Path(str(config_mod.CONFIG.identity.output_path)).parent
    out_path = out_dir / f"{args.ticker}_critique_verification.json"
    out_path.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(f"\n[critique_verifier] Wrote {out_path}")

    sys.exit(0 if counts["mismatches"] == 0 else 1)


if __name__ == "__main__":
    main()
