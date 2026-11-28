#!/usr/bin/env python3
"""exemption_gate_check.py -- PreToolUse LOG+ADVISORY hook (gate #4, Sid 2026-06-11).

Flags an Edit/Write to a ticker config (config_examples/*.py) that ADDS an exemption / tolerance-
loosening / accept / driver-override field -- the move that can SILENCE a failing gate instead of
fixing the work (feedback_no_audit_exemption_for_target_defect): NVDA's `revenue_forecast_driver=
'cons_anchor'` escape hatch added the day the M2 gate shipped; SPOT tolerance-loosening to clear a
real BS break. A fresh gate failing your work is a signal to FIX the work, not parameterize past it.

NON-BLOCKING by design (exit 0 always): blocking config edits is rejected -- it would disrupt
legitimate edits + risk the headless-agent deadlock the approval-gate analysis flagged. Instead this
LOGS every exemption-pattern config edit to .claude/exemption_flags.log (Sid reviews periodically, like
persona_violations.log) + writes a moment-of-action advisory. Litmus to apply when you see the advisory:
"would this exemption let the ORIGINAL defect through too?" If yes, it's an escape hatch, not a fix --
raise it with Sid BEFORE adding it.

analyze(added_text, old_text, file_path) is PURE + testable (`python exemption_gate_check.py --selftest`).
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

# Fields whose ADDITION to a config can silence a failing gate. (accepted_* covers documented pre-IPO/
# restatement accepts too -- those are legit; the advisory just asks you to confirm WHICH kind it is.)
EXEMPTION_PATTERNS = [
    r"\baccepted_[a-z_]+\s*=", r"\baccepted_hist_period_range",   # accepting a FAIL/variance
    r"\b\w*_driver\s*=\s*['\"]",                                  # a driver OVERRIDE (NVDA cons_anchor)
    r"\b\w*forecast_driver\s*=",
    r"\b\w*toler\w*\s*=", r"\b\w*_tol\b\s*=",                     # a tolerance field / loosening
    r"\bexempt\w*\s*=", r"\bwaiv\w*\s*=", r"\bstage_waivers\b",
    r"\b(?:skip|disable|suppress|ignore|bypass|override)_\w+\s*=",
    r"\b\w*_exclude\w*\s*=\s*(?:True|\[)",                        # excluding a check/component
    r"\baccept\w*\s*=\s*(?:True|['\"])",
]
# Patterns whose presence in the ADDED text says "this is a documented, legit exemption" -> downgrade
# the advisory (still logged, but noted as self-justified). The point is to make you WRITE the reason.
LEGIT_MARKERS = [
    r"\bpre-?ipo\b", r"\brestat\w+", r"\bdivestit\w+", r"\bacquisition\b", r"\bclosed\b",
    r"\bdocumented\b", r"\bprimary\s+source\b", r"\b8-?k\b", r"\b10-?[qk]\b", r"\bcovenant\b",
]


def analyze(added_text: str, old_text: str = '', file_path: str = '') -> dict:
    """Return {is_config, flagged, has_reason, advise}. PURE.
    advise = True when a config Edit/Write ADDS an exemption-pattern field (in added but not old)."""
    fp = (file_path or '').replace('\\', '/').lower()
    is_config = ('config_examples/' in fp) and fp.endswith('.py')
    if not is_config or not isinstance(added_text, str):
        return {'is_config': is_config, 'flagged': [], 'has_reason': False, 'advise': False}
    old_text = old_text or ''
    old_lines = set(l.strip() for l in old_text.splitlines())
    flagged = []
    for p in EXEMPTION_PATTERNS:
        for m in re.finditer(p, added_text, re.I):
            # flag a match whose containing LINE is NEW or CHANGED vs old (catches BOTH a newly-added
            # exemption field AND a tolerance value-LOOSENING where the field already existed). A pure
            # reformat (same line in old) is not flagged.
            ls = added_text.rfind('\n', 0, m.start()) + 1
            le = added_text.find('\n', m.end()); le = le if le != -1 else len(added_text)
            line = added_text[ls:le].strip()
            if line not in old_lines:
                flagged.append(m.group(0).strip())
                break
    has_reason = any(re.search(p, added_text, re.I) for p in LEGIT_MARKERS)
    return {'is_config': is_config, 'flagged': sorted(set(flagged)), 'has_reason': has_reason,
            'advise': bool(flagged)}


def _added_and_old(tool_name: str, ti: dict):
    """Extract (added_text, old_text, file_path) from a PreToolUse tool_input."""
    fp = ti.get('file_path', '') or ti.get('path', '')
    if tool_name == 'Write':
        return ti.get('content', '') or '', '', fp
    if tool_name == 'Edit':
        return ti.get('new_string', '') or '', ti.get('old_string', '') or '', fp
    if tool_name == 'MultiEdit':
        edits = ti.get('edits', []) or []
        added = '\n'.join(e.get('new_string', '') or '' for e in edits)
        old = '\n'.join(e.get('old_string', '') or '' for e in edits)
        return added, old, fp
    return '', '', fp


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    tool_name = payload.get('tool_name', '')
    ti = payload.get('tool_input', {}) or {}
    added, old, fp = _added_and_old(tool_name, ti)
    res = analyze(added, old, fp)
    if res['advise']:
        try:
            logp = Path(__file__).resolve().parent.parent / 'exemption_flags.log'
            import datetime
            with logp.open('a', encoding='utf-8') as f:
                f.write(json.dumps({'ts': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                                    'file': fp, 'flagged': res['flagged'],
                                    'has_reason_marker': res['has_reason']}) + "\n")
        except Exception:
            pass
        sys.stderr.write(
            f"EXEMPTION ADVISORY (gate #4, non-blocking): this config edit ADDS an exemption/tolerance/"
            f"driver/accept field ({res['flagged']}). A fresh gate failing your work is a signal to FIX the "
            "work, not parameterize past it (feedback_no_audit_exemption_for_target_defect: NVDA cons_anchor "
            "escape hatch; SPOT tolerance-loosening). LITMUS: 'would this exemption let the ORIGINAL defect "
            "through too?' If yes -> it's an escape hatch; raise it with Sid first. "
            + ("(A documented-reason marker IS present -- confirm it's a real pre-IPO/restatement/closed-event "
               "accept, not a relabel of a live defect.)" if res['has_reason']
               else "(NO documented-reason marker found -- write the named reason + $-evidence, or don't add it.)")
            + "\n")
    sys.exit(0)   # ALWAYS non-blocking


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        C = 'config_examples/nvda_config.py'
        cases = [
            # (added, old, file, expect_advise, name)
            ("    revenue_forecast_driver='cons_anchor',", "", C, True, "nvda-cons-anchor-escape-hatch"),
            ("    accepted_hist_period_range=[{'check':'E2',...}],", "", C, True, "adding-an-accept"),
            ("    integrity_tol=0.0015,", "    integrity_tol=0.0003,", C, True, "loosening-a-tolerance"),
            ("    gross_margin=_curve(0.75,0.78),", "", C, False, "ordinary-curve-edit-no-advise"),
            ("    revenue_forecast_driver='cons_anchor',", "", "build_3statement_model.py", False, "non-config-file-ignored"),
            ("    stage_waivers=[{'stage':'3','reason':'pre-IPO, no guidance','approved_by':'Sid'}],", "", C, True, "waiver-add-advises"),
        ]
        ok = True
        for added, old, fp, exp, name in cases:
            got = analyze(added, old, fp)['advise']
            if got != exp:
                ok = False; print(f"  MISS: {name}: got advise={got}, expected {exp}")
            else:
                print(f"  ok:   {name}: advise={got}")
        # reason-marker detection
        r = analyze("    accepted_hist_period_range=[{'reason':'pre-IPO 2020-21, mkt cap not public'}],", "", C)
        assert r['has_reason'] is True, "pre-IPO reason marker should be detected"
        print("SELFTEST PASS" if ok else "SELFTEST FAILED")
        sys.exit(0 if ok else 1)
    main()
