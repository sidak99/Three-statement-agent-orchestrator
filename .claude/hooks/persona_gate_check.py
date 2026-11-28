"""PreToolUse hook: refuse Write / Edit / TaskUpdate calls that make
completion claims without a paired, fresh evidence file.

Persona-violation pattern this guards against: marking work "VALIDATED" /
"SHIPPED" / "ALL CHECKS PASS" / etc when the validation criterion (trust
score, audit pass, critique gate) was never actually run, or ran with FAILs
that got rationalized away.

Rule: if the tool-call content (or task subject/description) contains one of
the narrow CLAIM keywords listed below, a fresh (<5 min) evidence file with
`pass_status: PASS` must exist alongside or in `.claude/evidence/`. Otherwise
the tool call is blocked (exit 2) and the violation is logged.

Evidence file schema (canonical):
{
  "claim":          "NVDA Wave 1 validated to trust >= 0.85",   # one-line summary
  "criterion":      "trust_score",                              # what was measured
  "threshold":      0.85,                                       # target
  "actual_value":   0.87,                                       # measured
  "pass_status":    "PASS" | "FAIL",
  "hard_fails":     0,                                          # critical-gate FAILs
  "warns_graded":   12,                                         # WARN review count
  "timestamp":      "2026-05-26T15:42:33Z",                     # ISO-8601 UTC
  "producer_command": "validate_ticker.py NVDA",
  "source_files":   ["NVDA_audit_comprehensive.log", "NVDA_critique_iter_3.md"],
  "valid_for_seconds": 300
}

The hook reads the PreToolUse JSON payload on stdin and exits 0 to permit /
2 to block. Block messages are printed to stderr so Claude sees them.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
VIOLATIONS_LOG = HERE.parent / "persona_violations.log"
EVIDENCE_DIR = HERE.parent / "evidence"

# Files that legitimately reference the claim keywords as DOCUMENTATION of the
# gate itself (vs. CLAIMS about real validation). These are exempt from the
# hook block. Keep this list very short — every entry is an escape hatch.
EXEMPT_PATH_SUFFIXES = (
    "persona_gate_check.py",        # the hook itself
    "produce_validation_evidence.py",  # the producer script
    "persona_violations.log",       # the log file
    "CLAUDE.md",                    # project instructions documenting the gate
    "EVIDENCE_SCHEMA.md",           # schema reference doc (if/when created)
)
EXEMPT_PATH_SUBSTRINGS = (
    "persona_gate",                 # any memory/doc file about the gate itself
    "persona_violation",            # any memory/doc file documenting violations
)

# ---------------------------------------------------------------------------
# Narrow keyword list — phrases that constitute a strong completion claim.
# Case-sensitive for ALL-CAPS forms (those are the loudest claims); lowercase
# additions are listed alongside.
# ---------------------------------------------------------------------------
CLAIM_KEYWORDS_EXACT = [
    "VALIDATED",
    "SHIPPED",
    "ALL CHECKS PASS",
    "ALL CHECKS PASSED",
    "Validated",
    "Shipped",
    "🎉",
]
# Pattern-based: phrases that mean "done" in context
CLAIM_PATTERNS = [
    re.compile(r"production[\s-]?ready", re.IGNORECASE),
    re.compile(r"ready\s+for\s+production", re.IGNORECASE),
    re.compile(r"fully\s+tested", re.IGNORECASE),
    re.compile(r"verified\s+working", re.IGNORECASE),
    re.compile(r"\b(?:stage\s+\d+|wave\s+\d+|build|model|ticker)\s+complete\b", re.IGNORECASE),
    re.compile(r"\b(?:end-to-end|e2e)\s+complete\b", re.IGNORECASE),
    re.compile(r"\bvalidated\s+(?:cleanly|successfully|to\s+\d+)", re.IGNORECASE),
]

# TaskUpdate completion-of-validation-task patterns (subject/description must pair w/ evidence)
TASK_VALIDATION_PATTERNS = [
    re.compile(r"\bStage\s+7\b", re.IGNORECASE),
    re.compile(r"\baudit\b", re.IGNORECASE),
    re.compile(r"\bvalidate\b", re.IGNORECASE),
    re.compile(r"\bfinalize\b", re.IGNORECASE),
    re.compile(r"\bG12\b", re.IGNORECASE),
    re.compile(r"\bcritique\b", re.IGNORECASE),
    re.compile(r"\btrust\s+score\b", re.IGNORECASE),
]


def matches_claim(content: str) -> str | None:
    """Return the first claim keyword/pattern that matches the content, or None."""
    for kw in CLAIM_KEYWORDS_EXACT:
        if kw in content:
            return kw
    for pat in CLAIM_PATTERNS:
        m = pat.search(content)
        if m:
            return m.group(0)
    return None


def find_evidence_files(target_path: Path | None, content: str) -> list[Path]:
    """Search likely locations for evidence files paired with this claim.

    Looks in (highest priority first):
      1. Inline reference: `# Evidence: <path>` in the content
      2. Same dir as target_path: <basename>_evidence.json or *_evidence.json
      3. .claude/evidence/<basename>_evidence.json
      4. .claude/evidence/*_evidence.json (most recent first)
    """
    candidates: list[Path] = []

    # 1. Inline reference
    inline_match = re.search(r"#\s*Evidence:\s*([^\s\n]+)", content)
    if inline_match:
        candidates.append(Path(inline_match.group(1)))

    # 2. Target dir siblings
    if target_path:
        target_dir = target_path.parent
        if target_dir.exists():
            basename = target_path.stem
            # Try basename + _evidence.json
            for suffix in [f"{basename}_evidence.json", f"{basename.lower()}_evidence.json"]:
                p = target_dir / suffix
                if p.exists():
                    candidates.append(p)
            # All _evidence.json in same dir
            candidates.extend(sorted(target_dir.glob("*_evidence.json"),
                                       key=lambda p: p.stat().st_mtime, reverse=True))

    # 3. Central .claude/evidence/ dir
    if EVIDENCE_DIR.exists():
        if target_path:
            basename = target_path.stem
            p = EVIDENCE_DIR / f"{basename}_evidence.json"
            if p.exists():
                candidates.append(p)
        candidates.extend(sorted(EVIDENCE_DIR.glob("*_evidence.json"),
                                  key=lambda p: p.stat().st_mtime, reverse=True))

    # Dedupe preserving order
    seen = set()
    out = []
    for c in candidates:
        c_resolved = c.resolve()
        if c_resolved in seen:
            continue
        seen.add(c_resolved)
        out.append(c)
    return out


def validate_evidence(evidence_path: Path) -> tuple[bool, str]:
    """Return (is_valid, reason). Valid = pass_status PASS + fresh + schema OK."""
    if not evidence_path.exists():
        return False, f"evidence file not found: {evidence_path}"
    try:
        data = json.loads(evidence_path.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"evidence file unparseable JSON: {e}"

    required_fields = ["claim", "criterion", "threshold", "actual_value",
                        "pass_status", "timestamp", "producer_command"]
    missing = [f for f in required_fields if f not in data]
    if missing:
        return False, f"evidence missing required fields: {missing}"

    if data.get("pass_status") != "PASS":
        return False, f"evidence pass_status != PASS (got {data.get('pass_status')!r})"

    # Freshness check
    valid_for = int(data.get("valid_for_seconds", 300))
    try:
        ts_str = data["timestamp"].rstrip("Z")
        ts = datetime.fromisoformat(ts_str).replace(tzinfo=timezone.utc)
    except Exception:
        return False, f"evidence timestamp unparseable: {data.get('timestamp')!r}"
    age_sec = (datetime.now(timezone.utc) - ts).total_seconds()
    if age_sec > valid_for:
        return False, f"evidence stale: {age_sec:.0f}s old (limit {valid_for}s)"

    # Hard-fails check
    if int(data.get("hard_fails", 0)) > 0:
        return False, f"evidence has {data['hard_fails']} hard FAILs (must be 0)"

    return True, f"OK: {data.get('claim')!r} at {data['timestamp']}"


def log_violation(tool: str, claim: str, content_snippet: str, reason: str):
    """Append a structured line to persona_violations.log."""
    VIOLATIONS_LOG.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()
    snippet = content_snippet.replace("\n", "\\n")[:200]
    line = f"{ts}\t{tool}\tclaim={claim!r}\treason={reason!r}\tsnippet={snippet!r}\n"
    with VIOLATIONS_LOG.open("a", encoding="utf-8") as f:
        f.write(line)


def check_write_or_edit(payload: dict) -> int:
    """Return 0 to permit, 2 to block."""
    tool_input = payload.get("tool_input", {})
    # Write tool: content + file_path; Edit tool: new_string + file_path
    if "content" in tool_input:
        content = tool_input.get("content", "")
    else:
        content = tool_input.get("new_string", "") or ""
    file_path = tool_input.get("file_path")
    target = Path(file_path) if file_path else None

    # Exempt meta-documentation paths
    if target is not None:
        target_norm = str(target).replace("\\", "/")
        for suffix in EXEMPT_PATH_SUFFIXES:
            if target_norm.endswith("/" + suffix) or target_norm.endswith(suffix):
                return 0
        target_basename = target_norm.rsplit("/", 1)[-1].lower()
        for substr in EXEMPT_PATH_SUBSTRINGS:
            if substr in target_basename:
                return 0

    # ----- LAYER 3 (added 2026-05-29): EVIDENCE: row enforcement on methodology
    # briefs AND critique outputs. When the target is:
    #   (a) a *_methodology.md file with [material]/[disqualifying] WARN markers, OR
    #   (b) a critiques/*.md file with rationalization keywords ("not blocking",
    #       "doesn't affect forward", "definitional gap", "deferred to next" — see
    #       critique_prompt.md §3c list)
    # require an `EVIDENCE:` row within the surrounding bullet/block. Forces
    # specific cell-citation discipline on both methodology + critique outputs.
    if target is not None:
        tname = str(target).replace("\\", "/").lower()
        is_methodology = tname.endswith("_methodology.md")
        is_critique = "/critiques/" in tname and tname.endswith(".md")
        if is_methodology or is_critique:
            # Find each [material] / [disqualifying] marker; check that within the
            # next 12 lines OR until the next bullet-start, an `EVIDENCE:` line
            # appears. Bullets are lines starting with `- ` or `* `.
            lines = content.split("\n")
            # Methodology triggers on [material] / [disqualifying] markers.
            # Critique triggers on rationalization keywords from §3c.
            material_re = re.compile(r"\[(material|disqualifying)\]", re.IGNORECASE)
            rationalization_re = re.compile(
                r"\b(not\s+blocking|doesn[''']?t\s+affect\s+forward|definitional\s+gap|"
                r"deferred\s+to\s+next|cosmetic\s+carryforward|intra[- ]year\s+noise|"
                r"long[- ]tail\s+staleness|edge\s+of\s+band|known\s+limitation)\b",
                re.IGNORECASE,
            )
            trigger_re = material_re if is_methodology else rationalization_re
            bullet_starts = [i for i, ln in enumerate(lines) if ln.lstrip().startswith(("- ", "* "))]
            evidence_re = re.compile(r"\bEVIDENCE\s*:", re.IGNORECASE)
            l3_violations = []
            for i, ln in enumerate(lines):
                if not trigger_re.search(ln):
                    continue
                # Find end of this bullet block = next bullet OR i+12
                next_bullet = next((b for b in bullet_starts if b > i), len(lines))
                block_end = min(i + 12, next_bullet, len(lines))
                block_text = "\n".join(lines[i:block_end])
                if not evidence_re.search(block_text):
                    l3_violations.append({
                        "line": i + 1,
                        "marker": trigger_re.search(ln).group(0),
                        "snippet": ln[:80],
                    })
            if l3_violations:
                # Block — same exit semantics as keyword block
                violations_md = "\n".join(
                    f"  - line {v['line']}: {v['marker']} marker without EVIDENCE: row → {v['snippet']}"
                    for v in l3_violations[:5]
                )
                log_violation(payload.get("tool_name", "Write/Edit"),
                              "L3-no-evidence-on-material-warn", content,
                              f"{len(l3_violations)} material/disqualifying markers lack EVIDENCE: rows")
                print(
                    f"\nPERSONA GATE BLOCK (Layer 3 — methodology EVIDENCE enforcement)\n"
                    f"================================================================\n"
                    f"Target: {target}\n"
                    f"Found {len(l3_violations)} [material]/[disqualifying] WARN marker(s) "
                    f"without paired EVIDENCE: row within the surrounding bullet block:\n"
                    f"{violations_md}\n\n"
                    f"To unblock: add an `EVIDENCE:` line under each material/disqualifying "
                    f"WARN citing specific cell values, audit row references, or quantified $/% "
                    f"impact. Format: `  EVIDENCE: <cite>`. Per [[feedback-grade-every-warn]].\n",
                    file=sys.stderr,
                )
                return 2

    claim = matches_claim(content)
    if not claim:
        return 0  # No claim, permit

    # Claim detected — require evidence
    evidence_files = find_evidence_files(target, content)
    for ef in evidence_files:
        ok, reason = validate_evidence(ef)
        if ok:
            return 0  # Found valid evidence, permit

    # Block
    reasons_tried = []
    if not evidence_files:
        reasons_tried.append("no evidence file found in target dir or .claude/evidence/")
    else:
        for ef in evidence_files[:3]:
            ok, r = validate_evidence(ef)
            reasons_tried.append(f"{ef.name}: {r}")
    log_violation(payload.get("tool_name", "Write/Edit"), claim, content,
                   "; ".join(reasons_tried))
    print(
        f"\nPERSONA GATE BLOCK\n"
        f"==================\n"
        f"Content contains completion-claim keyword: {claim!r}\n"
        f"Target: {target}\n"
        f"No valid evidence file found. Tried:\n"
        + "\n".join(f"  - {r}" for r in reasons_tried)
        + f"\n\nTo unblock: produce a fresh `<TICKER>_validation_evidence.json` (or"
            f" equivalent) in the target dir or in .claude/evidence/ with:\n"
            f"  - pass_status: PASS\n"
            f"  - hard_fails: 0\n"
            f"  - timestamp within last 5 min (default valid_for_seconds = 300)\n"
            f"  - schema: claim, criterion, threshold, actual_value, pass_status,\n"
            f"            timestamp, producer_command, source_files\n"
            f"Or rephrase the claim to remove the strong-claim keyword.\n",
        file=sys.stderr,
    )
    return 2


def check_task_update(payload: dict) -> int:
    """Block TaskUpdate status=completed on validation-related tasks without evidence."""
    tool_input = payload.get("tool_input", {})
    status = tool_input.get("status")
    if status != "completed":
        return 0  # Only block completion claims

    # Look at the task subject if available (TaskUpdate doesn't include subject;
    # we inspect via task_id context if present, else permit but log).
    # The payload may contain a `task` block with subject/description.
    task_block = payload.get("task") or payload.get("context", {}).get("task") or {}
    subject = str(task_block.get("subject", ""))
    description = str(task_block.get("description", ""))
    activeForm = str(task_block.get("activeForm", ""))
    combined = " | ".join([subject, description, activeForm])

    # If task subject doesn't match validation patterns, permit
    matches = any(pat.search(combined) for pat in TASK_VALIDATION_PATTERNS)
    if not matches and combined.strip():
        return 0

    # Either matches a validation pattern OR we have no context — be strict
    # only when matches OR when subject is empty (defensive default to permit).
    if not matches:
        return 0

    # Validation task; require evidence
    evidence_files = find_evidence_files(None, combined)
    for ef in evidence_files:
        ok, reason = validate_evidence(ef)
        if ok:
            return 0

    log_violation("TaskUpdate", "status=completed on validation task", combined,
                   "no fresh evidence file in .claude/evidence/")
    print(
        f"\nPERSONA GATE BLOCK\n"
        f"==================\n"
        f"TaskUpdate status=completed on task that requires evidence:\n"
        f"  Subject: {subject!r}\n"
        f"  Reason: task content matches validation pattern (Stage 7 / audit / validate / finalize / G12 / critique)\n"
        f"No valid evidence file found in .claude/evidence/.\n"
        f"\n"
        f"To unblock: produce a fresh evidence file (schema in .claude/hooks/persona_gate_check.py)\n"
        f"and place in .claude/evidence/. Or change task subject to remove validation pattern.\n",
        file=sys.stderr,
    )
    return 2


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except Exception:
        return 0  # Malformed payload — fail open

    tool = payload.get("tool_name", "")
    if tool in ("Write", "Edit"):
        return check_write_or_edit(payload)
    if tool == "TaskUpdate":
        return check_task_update(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
