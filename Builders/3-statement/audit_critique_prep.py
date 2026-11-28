"""audit_critique_prep.py — prepares the critique-package context for the LLM agent.

The static compliance gate (audit_archetype_compliance.py) checks STRUCTURAL presence
of methodology sections + WARN-grading. This script prepares the SUBSTANCE-review
context that an LLM Agent will critique from a senior buyside PM lens.

This script does NOT call an LLM directly (no API cost). It outputs a structured
package that the current Claude session (or any session) can read + invoke the
Agent subagent against (zero marginal cost — uses Claude Code subscription).

Usage:
    python audit_critique_prep.py <TICKER>
    # → writes Finance/<TICKER>/Models/<TICKER>_critique_package.md

Then in Claude Code session:
    "Run the critique agent for KTB"
    → I read the package, invoke Agent subagent with critique_prompt.md as prompt, return findings.
"""
from __future__ import annotations
import sys
import subprocess
import os
from pathlib import Path
from datetime import datetime


BUILDER = Path(__file__).resolve().parent
FINANCE_DIR = BUILDER.parent.parent / 'Finance'
CONFIG_DIR = BUILDER / 'config_examples'
TEMPLATES_DIR = BUILDER / 'templates'

# --- COMPLETE-SUITE capture (2026-06-11) -------------------------------------------------
# The critique must grade the SAME audit suite validate_ticker.py runs at G5 — NOT a hand-curated
# subset. A subset let an unreliable critique agent score a model 0.90 by simply not running the
# audits that would have failed it (UTZ 2026-06-11: a 2nd critique on the SAME model scored 0.65
# because it ran archetype_compliance / cp_signoffs / cons_divergence_evidence / fcf_bridge, which
# the 1st skipped). Fix: derive the list LIVE from validate_ticker's AUDIT_SCRIPTS (parsed from the
# source so it can never drift) + a short EXTENDED list of audits not yet in the pipeline. The agent
# is then HANDED the complete manifest and grades it; it does not get to choose what to run.
# audit_critique_coverage.py (G12d) then verifies every FAIL-producing audit was addressed.

# Audits the critique should see that are NOT (yet) in validate_ticker.AUDIT_SCRIPTS.
EXTENDED_AUDITS = [
    'audit_fcf_bridge.py',
    'audit_cons_divergence_evidence.py',
    'audit_forecast_continuity.py',
    'audit_hist_nongaap_reconciliation.py',
    'audit_wc_driver_trend.py',
    'audit_segment_profit_coverage.py',
    'audit_time_axis_actuality.py',
]


def _pipeline_audits() -> list[str]:
    """Parse validate_ticker.py's AUDIT_SCRIPTS list LIVE so the critique suite can never drift
    behind the mechanical gate. Returns '<name>.py' entries. Falls back to a static superset if
    parsing fails (never silently captures a subset)."""
    import re as _re
    vt = BUILDER / 'validate_ticker.py'
    names: list[str] = []
    try:
        txt = vt.read_text(encoding='utf-8', errors='replace')
        m = _re.search(r'AUDIT_SCRIPTS\s*=\s*\[(.*?)\]', txt, _re.DOTALL)
        if m:
            for sm in _re.finditer(r"'([A-Za-z0-9_]+)'", m.group(1)):
                nm = sm.group(1)
                if nm.startswith('audit_') or nm.startswith('assumption_'):
                    names.append(nm + '.py')
    except Exception:
        names = []
    if not names:  # fail-LOUD fallback: a broad superset, never a 8-item subset
        names = ['audit_va_consensus_delta.py', 'audit_model_comprehensive.py',
                 'audit_archetype_compliance.py', 'audit_cp_signoffs.py',
                 'assumption_sanity_check_generic.py', 'audit_dcf_scenarios.py',
                 'audit_guidance_sanity.py', 'audit_sector_driver_coverage.py']
    # de-dup preserving order, then append EXTENDED not already present
    seen = set(); ordered = []
    for n in names + EXTENDED_AUDITS:
        if n not in seen:
            seen.add(n); ordered.append(n)
    return ordered


AUDITS_TO_CAPTURE = _pipeline_audits()


def run_audit(ticker: str, script_name: str) -> str:
    """Run an audit script and capture its output (truncated to last 60 lines)."""
    script = BUILDER / script_name
    if not script.exists():
        return f"(script not found: {script_name})"
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    try:
        r = subprocess.run(
            ['python', str(script), ticker],
            capture_output=True, text=True, cwd=str(BUILDER),
            timeout=120, env=env,
        )
        out = (r.stdout or '') + (r.stderr or '')
        lines = out.split('\n')
        return '\n'.join(lines[-60:])
    except Exception as e:
        return f"(audit run error: {e})"


def read_or_stub(path: Path, name: str) -> str:
    if path.exists():
        return path.read_text(encoding='utf-8', errors='replace')
    return f"(file not found: {name} at {path})"


def main():
    if len(sys.argv) < 2:
        print("Usage: python audit_critique_prep.py <TICKER>")
        sys.exit(2)
    ticker = sys.argv[1].upper()
    now = datetime.now().strftime('%Y-%m-%d %H:%M')

    # Gather materials
    config_path = CONFIG_DIR / f'{ticker.lower()}_config.py'
    methodology_path = FINANCE_DIR / ticker / 'Models' / f'{ticker}_methodology.md'
    critique_prompt_path = TEMPLATES_DIR / 'critique_prompt.md'

    config_text = read_or_stub(config_path, 'config')
    methodology_text = read_or_stub(methodology_path, 'methodology')
    critique_prompt = read_or_stub(critique_prompt_path, 'critique_prompt')

    # Truncate config — full file is large; extract just the docstring + key BuildAssumptions
    config_excerpt = config_text[:8000]  # docstring + first half of config
    if len(config_text) > 8000:
        config_excerpt += '\n\n... [truncated; full at config_examples/' + ticker.lower() + '_config.py]\n'

    # Read coherence flags file (produced by audit_fundamental_coherence.py)
    coherence_flags_path = FINANCE_DIR / ticker / 'Models' / f'{ticker}_coherence_flags.md'
    coherence_text = read_or_stub(coherence_flags_path, 'coherence_flags')

    # Run audits + capture outputs + parse FAIL/WARN counts into a manifest
    import re as _re, json as _json
    audit_outputs = {}
    manifest = {}
    for script in AUDITS_TO_CAPTURE:
        out = run_audit(ticker, script)
        audit_outputs[script] = out
        # Parse the SUMMARY counts (robust to the two common formats:
        #   "SUMMARY: N FAIL(s), M WARN(s)" and "SUMMARY: PASS | N FAIL | M WARN")
        fails = warns = 0
        fm = _re.search(r'(\d+)\s*FAIL', out)
        wm = _re.search(r'(\d+)\s*WARN', out)
        if fm:
            fails = int(fm.group(1))
        if wm:
            warns = int(wm.group(1))
        not_found = '(script not found' in out
        crashed = '(audit run error' in out
        manifest[script] = {
            'fails': fails, 'warns': warns,
            'not_found': not_found, 'crashed': crashed,
            # an audit that crashed/errored is treated as a FAIL-equivalent for coverage purposes
            'must_address': (fails > 0) or crashed,
        }
    manifest_path = FINANCE_DIR / ticker / 'Models' / f'{ticker}_critique_audit_manifest.json'
    try:
        manifest_path.write_text(_json.dumps({
            'ticker': ticker, 'generated': now,
            'n_audits': len(AUDITS_TO_CAPTURE),
            'audits': manifest,
            'must_address': sorted([k for k, v in manifest.items() if v['must_address']]),
        }, indent=2), encoding='utf-8')
    except Exception:
        pass

    # Assemble package
    audit_section = '\n\n'.join([
        f"### {script}\n```\n{output}\n```"
        for script, output in audit_outputs.items()
    ])

    package = f"""# CRITIQUE PACKAGE — {ticker}

**Generated**: {now}
**Purpose**: substance review of methodology rationales by senior-buyside-PM lens.
**Static compliance gate**: must PASS before this critique is meaningful (PASS = structural completeness; this critique = substance quality).

---

## How to run this critique

Paste the contents of this entire file as the prompt to an Agent subagent invocation:

```
Agent.subagent_type = "general-purpose"
Agent.prompt = (contents of this file)
```

The subagent uses your existing Claude Code subscription — no API cost.

---

## CRITIQUE PROMPT (the persona + checklist)

{critique_prompt}

---

## MATERIALS FOR YOUR REVIEW

### Methodology brief

```markdown
{methodology_text}
```

---

### Config excerpt (docstring + BuildAssumptions)

```python
{config_excerpt}
```

---

### Fundamental coherence flags (priority — Sid 2026-05-20 ask)

```markdown
{coherence_text}
```

For EACH coherence flag above, you must demand a fundamental driver from the analyst's methodology. See section 3b of the critique prompt for the interrogation protocol.

---

### Audit outputs (last 60 lines per script)

{audit_section}

---

## REQUESTED OUTPUT FORMAT

Return a structured critique:

### 1. Rationale audit (per material/disqualifying WARN)

For each `RATIONALE:` line in the methodology:
- WARN: <the WARN being explained>
- Rationale verdict: HOLDS UP / WEAK / WRONG
- Reasoning: 1-3 sentences with specific data references

### 2. Archetype application

- Documented archetype: <pulled from methodology>
- Base case position vs cons: <calculated from data>
- Archetype-correctness: PASS / FAIL with reasoning

### 3. Material defects found

List specific issues that should be FIXED, not documented around. Each item:
- Defect: <what's wrong>
- Why it matters: <impact on investment decision>
- Suggested fix: <concrete action>

### 4. Investment-decision impact

"Would you size a long/short position in {ticker} based on this model?"
- YES / NO / WITH_CAVEATS
- Reasoning: 2-3 sentences

### 5. Recommended next actions

1-3 concrete fixes the analyst should make next (priority-ordered).
"""

    out_path = FINANCE_DIR / ticker / 'Models' / f'{ticker}_critique_package.md'
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(package, encoding='utf-8')
    print(f"Critique package written: {out_path}")
    print(f"Size: {len(package):,} chars")
    print(f"\nNext step: invoke an Agent subagent with this file's contents as the prompt.")
    print(f"In Claude Code session, you can paste this directly OR ask me to invoke for you:")
    print(f"  > Run the critique agent for {ticker}")


if __name__ == '__main__':
    main()
