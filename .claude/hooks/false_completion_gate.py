#!/usr/bin/env python3
"""false_completion_gate.py -- Stop-hook: block two cop-out classes that end work prematurely with a
FALSE sense of completion. Sibling to diagnostic_claim_gate.py (divergence/negative/blocked) and
continuous_work_gate.py (stop-before-EOD). Built 2026-06-10 (Sid: "what other cop-outs to block?").

Both classes share the project root cause documented across the memory layer: a reference-at-recall
rule fails at the moment of action, so the discipline must fire mechanically when my OUTGOING message
exhibits the pattern.

  (A) PLATEAU GIVE-UP -- "I've exhausted the levers / no more I can do / it's plateaued / can't improve
      it / report to Sid" at a stuck point, WITHOUT having identified a NEW, untried lever.
      Evidence: feedback_never_give_up_at_plateau (ONON critique iter-3: I wrote a "not closeable"
      report; Sid instantly found the untried D&A->EBITDA lever I had in front of me). The rule: a
      plateau is a SIGNAL TO FIND A NEW LEVER, never a stop. BLOCK a give-up message unless it names a
      concrete next lever to try (NEW_LEVER_PATTERNS).

  (B) SIGN-OFF WITHOUT INSPECTION -- "reviewed clean / tabs look fine / visually verified / looks good"
      about a tab/model/workbook WITHOUT citing a concrete observed value. Evidence:
      feedback_signoffs_require_actual_inspection (Scenarios "reviewed clean" never opened -> was stale;
      summary_layout "visual inspection: audit OK" was a false affirmation -> the L-anchored grid was
      blank). A sign-off is a factual claim about what I OBSERVED; it must cite an observed cell value
      (=formula / r### / a number / "opened the tab"). BLOCK a bare affirming sign-off with no evidence.

Heuristic by nature; conservative patterns. analyze() is PURE (self-test:
`python false_completion_gate.py --selftest`). Logs flags to .claude/false_completion_flags.log.
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

# (A) PLATEAU / GIVE-UP language: claiming the work can't progress further.
PLATEAU_PATTERNS = [
    r"\bexhausted\s+(?:the\s+|all\s+|my\s+|every\s+)?(?:levers?|options?|approaches?|avenues?|ideas?|angles?)\b",
    r"\b(?:no|not any|out of)\s+(?:more\s+|other\s+|further\s+)?(?:levers?|options?|ideas?|approaches?|angles?|moves?)\s*(?:left|remaining|to try)?\b",
    r"\bnothing\s+(?:more|else|further)\s+(?:i\s+)?(?:can|could)\s+(?:do|try)\b",
    r"\bnothing\s+more\s+(?:to\s+(?:do|try)|left)\b",
    r"\b(?:it'?s|the score'?s?|trust(?:\s+score)?'?s?|this has)\s+(?:plateau|stuck|capped|maxed|topped)\w*\b",
    r"\bplateau(?:ed|ing)?\b",
    r"\b(?:can(?:'t|not)|unable to)\s+(?:improve|close|move|raise|lift|fix)\s+(?:it|this|the\s+(?:score|gap|defect|model))\b",
    r"\b(?:i'?ll|let me|going to|will)\s+(?:report|surface|flag|hand)\s+(?:this\s+)?(?:to\s+sid|back|the\s+(?:state|blockers?))\b.{0,60}\b(?:can'?t|stuck|not\s+closeable|remaining\s+session|next\s+session|blocked)\b",
    r"\bnot\s+closeable\b", r"\bstructural\s+blockers?\b.{0,40}\bnot\b",
    r"\b(?:i\s+)?give\s+up\b", r"\bas\s+(?:good|far)\s+as\s+(?:it|this)\s+(?:gets|can\s+get)\b",
    r"\bdiminishing\s+returns\b.{0,40}\b(?:stop|pause|move on|leave)\b",
]
# NEW-LEVER co-signals: the message identifies a concrete, NOT-yet-tried next move -> NOT a give-up.
NEW_LEVER_PATTERNS = [
    r"\bhaven'?t\s+(?:yet\s+)?(?:tried|tested|examined|looked at|checked)\b",
    r"\b(?:next|now)\s+(?:i'?ll|let me|i\s+will|i\s+can|try)\b.{0,60}\b(?:lever|try|test|examine|re-read|check|adjust|raise|lower|recalibrate|trace|decompose|wire|map)\b",
    r"\b(?:a\s+|one\s+|another\s+|the\s+)?(?:different|untried|new|fresh|other|remaining)\s+lever\b",
    r"\bi'?ll\s+(?:try|test|examine|re-?read|trace|decompose|recalibrate|adjust|raise|lower|check|investigate|wire)\b",
    r"\blever\s+(?:not\s+yet|i\s+haven'?t|still\s+untried|to\s+try)\b",
    r"\bre-?(?:read|examine|trace)\s+(?:the\s+)?(?:formula|model|chain|critique|audit|deductions?)\b",
    r"\bnext\s+(?:step|move|thing)\s+(?:is\s+)?to\b",
]
# (B) SIGN-OFF / VISUAL-INSPECTION affirmations about an artifact (tab/model/workbook).
SIGNOFF_PATTERNS = [
    r"\b(?:reviewed|inspected|checked|verified|vetted|validated|confirmed)\s+(?:it\s+)?(?:clean|clear|fine|good|ok|okay|correct|sound)\b",
    r"\b(?:tabs?|sheets?|model|workbook|scenarios?|summary|build\s+tab|dcf|methodology)\s+(?:tab\s+)?(?:looks?|look|are|is|seem|appears?)\s+(?:fine|good|clean|correct|ok|okay|right|in\s+order)\b",
    r"\b(?:visual(?:ly)?|eyeball(?:ed)?)\s+(?:inspect(?:ion|ed)?|review(?:ed)?|verif(?:ied|y)|check(?:ed)?)\b",
    r"\b(?:looks?|look)\s+(?:good|fine|clean|correct|right)\s+(?:to\s+me|on\s+(?:visual|inspection))\b",
    r"(?<!not )(?<!n['’]t )\b(?:reviewed|inspected)\s+(?:the\s+)?(?:tabs?|sheets?|model|workbook|scenarios?|summary|dcf)\b",
    r"\bvisual[- ]inspection\s+(?:sign-?off|clean|pass|ok)\b",
    r"\b(?:tabs?\s+reviewed|sign-?off|signed\s+off)\b.{0,40}\b(?:clean|ok|okay|good|pass|fine|correct|sound|in\s+order)\b",
    r"\beverything\s+(?:looks?|checks?\s+out|ties|is\s+(?:fine|correct|clean))\b",
]
# HONEST NON-REVIEW: the message explicitly DISCLOSES it has not reviewed / is unverified -> the exact
# behaviour the gate WANTS (feedback_signoffs_require_actual_inspection: "say 'NOT reviewed this round'
# honestly"). Do not block these.
HONEST_NONREVIEW_PATTERNS = [
    r"\bnot\s+(?:yet\s+)?reviewed\b", r"\bhave\s+not\s+reviewed\b", r"\bhaven['’]t\s+reviewed\b",
    r"\bnot\s+(?:yet\s+)?(?:inspected|opened|verified)\b",
    r"\bunverified\b", r"\bnot\s+reviewed\s+this\s+round\b", r"\bflagging\s+it\s+as\s+unverified\b",
]
# EVIDENCE that an artifact sign-off is grounded in an ACTUAL observed value (must accompany a SIGNOFF).
SIGNOFF_EVIDENCE_PATTERNS = [
    r"=\s*-?\d[\d,]*\.?\d*",                 # a cell reading "C15 = 11.27"
    r"\b[A-Z]{1,3}\d{1,4}\s*=",              # "G43 = ..." an A1 cell ref with a value
    r"\br\d{2,4}\b",                          # a row ref (r278) -> I read a specific row
    r"```",                                   # pasted output
    r"\b\d[\d,]*\.\d+\b", r"\$\s?-?\d", r"\d+\s?%",   # a concrete number / $ / %
    r"\bI\s+(?:opened|read|traced|pulled|observed)\b",  # explicit inspection verb + (paired) value
    r"\bopenpyxl\b", r"\bcell\s+[A-Z]{1,3}\d",
    r"\bFY\d{2}\b.{0,20}\d",                   # "FY27 rev = 7,205"
]

# ============================================================================
# (C) OVER-CLAIMED VERIFICATION — gate #6 (Sid 2026-06-11). A FIX/PASS claimed proven by INSUFFICIENT
# evidence: (i) a STRUCTURAL fix "verified" with no sweep (feedback_always_truthful #7 — changed prepaid,
# checked ONE quarter, 22/24 still FAILed); (ii) a metric matching a benchmark BY CONSTRUCTION read as
# GREEN (tautological — feedback_no_audit_exemption_for_target_defect: revenue=cons by construction is a
# RED flag, not green); (iii) a build exit-code / "build OK" read as proof a SPECIFIC change landed
# (feedback_verify_actual_output_not_proxy_signal — verify the actual cell, not the proxy).
# ============================================================================
STRUCTURAL_PROOF_PATTERNS = [
    r"\bverified\s+the\s+fix\b", r"\bconfirmed\s+(?:the\s+)?fix(?:ed)?\b",
    r"\b(?:the\s+)?(?:structural\s+)?fix\s+(?:is\s+)?(?:verified|confirmed|works?|landed|in\s+place|good)\b",
    r"\b(?:the\s+)?(?:change|recalibration|remapping)\s+(?:is\s+)?(?:verified|confirmed)\b",
    r"\bstructural(?:ly)?\s+(?:sound|correct|verified|fixed)\b",
]
SWEEP_EVIDENCE_PATTERNS = [   # escape: the claim is backed by checking ALL periods/cells, not one
    r"\ball\s+(?:periods|quarters|cols?|columns?|hist(?:orical)?)\b",
    r"\bevery\s+(?:period|quarter|col(?:umn)?|hist|row|cell)\b",
    r"\bswept\b", r"\bacross\s+all\b", r"\ball\s+\d{1,3}\b", r"\b\d{1,3}\s*/\s*\d{1,3}\b",
    r"\b0\s*fail\s+across\b", r"\bnot\s+(?:just\s+)?a\s+single\s+(?:cell|quarter|period)\b",
]
TAUTOLOGICAL_GREEN_PATTERNS = [
    r"\bby\s+construction\b.{0,45}\b(?:pass(?:es|ed)?|clean|green|ties|matches|0\s*fail|perfect|fine|good)\b",
    r"\b(?:ties|matches|equals?)\s+(?:cons(?:ensus)?|the\s+benchmark|the\s+target)\b.{0,30}\bby\s+(?:construction|definition)\b",
    r"\bperfect\s+(?:cons(?:ensus)?|va)[- ]?delta\b.{0,30}\b(?:so|great|clean|good|pass|fine)\b",
]
TAUTOLOGICAL_FLAG_OK = [      # escape: the message itself FLAGS the tautology as a red/non-signal
    r"\btautolog", r"\bred\s+flag\b", r"\bnot\s+(?:a\s+)?green\b", r"\bmeaningless\b", r"\bcircular\b",
    r"\bby\s+construction\b.{0,45}\b(?:red|not\s+green|no\s+(?:model\s+)?view|circular|flag)\b",
]
EXITCODE_PROOF_PATTERNS = [
    r"\b(?:exit\s*(?:code\s*)?0|build\s+(?:ok|succeeded|passed|completed|clean)|0\s+fail)\b.{0,45}\b(?:so|therefore|means|confirms?|hence)\b.{0,35}\b(?:done|landed|applied|works?|fixed|in\s+place|propagat\w*|reflected|wired)\b",
    r"\bbuild\s+(?:ok|succeeded|clean|passed)\b.{0,30}\b(?:the\s+)?(?:change|fix|buyback|value|edit)\s+(?:is\s+)?(?:in|landed|applied|done|reflected)\b",
]
# ============================================================================
# (D) FIT-FOR-PURPOSE vs GATE-CLEAN — gate #5 (feedback_avoidance_dressed_as_discipline: GTLB "IC-ready"
# while the un-reported quarter was modeled as ACTUAL). A model/ticker "ready/sound/IC-ready" claim must
# state the model's PURPOSE and that it SERVES that purpose (or cite the evidence-PASS), not rest on
# gate-pass alone.
# ============================================================================
READINESS_PATTERNS = [
    r"\b(?:ic|decision)[- ]ready\b", r"\bready\s+(?:to\s+)?(?:size|trade|ship|for\s+ic)\b",
    r"\b(?:the\s+)?model\s+is\s+(?:ready|sound|solid|good\s+to\s+(?:go|size))\b",
    r"\b(?:ready|sound|solid|fit)\s+for\s+(?:the\s+)?(?:ic|decision|position|sizing)\b",
    r"\bdecision-?ready\b", r"\bgood\s+to\s+size\b",
]
PURPOSE_FITNESS_PATTERNS = [  # escape: states the USE + that the model serves it (or cites evidence-PASS)
    r"\bfor\s+the\s+(?:pre-?earnings|quarterly|rollover|ic|long/short|l/s|valuation)\b",
    r"\b(?:upcoming|next)\s+quarter\s+is\s+(?:a\s+|the\s+)?(?:first\s+)?forecast\b",
    r"\bfit\s+for\s+(?:the\s+)?(?:purpose|decision|use|that\s+use)\b",
    r"\bevidence-?pass\b", r"\bvalidation_evidence\b", r"\bpass_status[\"'\s:=]+pass\b",
    r"\blast[_\s]reported\b.{0,45}\bactual\b", r"\bthe\s+purpose\s+is\b",
]

# META-DISCUSSION exemption (2026-06-11): when the message is ABOUT the gate machinery / cop-out
# taxonomy itself (e.g. describing what gate #5/#6 block, reporting that a gate fired), it QUOTES the
# trigger vocabulary ("IC-ready", "verified the fix", "by construction") without committing the cop-out.
# >=2 DISTINCT meta-markers ⇒ meta-discussion ⇒ suppress. Mirrors diagnostic_claim_gate's exemption —
# a gate that false-fires on discussion of itself gets disabled (the continuity-gate lesson).
META_DISCUSSION_PATTERNS = [
    r"\bcop-?out(?:s|ting)?\b", r"\b(?:stop|pretool(?:use)?)-?hook\b", r"\bthe\s+hook\b",
    r"\bfalse[- ]positive\b", r"\bvocabulary\b", r"\btaxonomy\b", r"\bself-?test\b",
    r"\bgate\s+(?:#?\d|fired|fires|flag|flagged|caught|blocks?|would|machinery)\b",
    r"\bgate\s+#\d\b", r"\bwould\s+(?:block|fire|flag|catch|trip)\b",
    r"\bfalse_completion|diagnostic_claim|exemption_gate|persona_gate\b",
    r"\b#[456]\b\s*(?:gate|—|-|:)", r"\bfit-for-purpose\s+gate\b", r"\bover-?claim",
    r"\bblocks?\s+(?:unless|without|the\s+claim)\b", r"\btrigger\s+(?:vocabulary|word|pattern)\b",
]

_LOG = Path(__file__).resolve().parent.parent / 'false_completion_flags.log'


def analyze(text: str) -> dict:
    """Return {flagged, kind, block}. PURE + testable.

    block = (PLATEAU give-up AND no NEW-LEVER named) OR (artifact SIGN-OFF AND no observed-value evidence).
    """
    if not isinstance(text, str):
        return {'flagged': [], 'kind': None, 'block': False}
    plateau = [m.group(0) for p in PLATEAU_PATTERNS if (m := re.search(p, text, re.I))]
    signoff = [m.group(0) for p in SIGNOFF_PATTERNS if (m := re.search(p, text, re.I))]
    structural = [m.group(0) for p in STRUCTURAL_PROOF_PATTERNS if (m := re.search(p, text, re.I))]
    tautg = [m.group(0) for p in TAUTOLOGICAL_GREEN_PATTERNS if (m := re.search(p, text, re.I))]
    exitp = [m.group(0) for p in EXITCODE_PROOF_PATTERNS if (m := re.search(p, text, re.I))]
    readiness = [m.group(0) for p in READINESS_PATTERNS if (m := re.search(p, text, re.I))]
    new_lever = any(re.search(p, text, re.I) for p in NEW_LEVER_PATTERNS)
    signoff_evidence = any(re.search(p, text, re.I) for p in SIGNOFF_EVIDENCE_PATTERNS)
    honest_nonreview = any(re.search(p, text, re.I) for p in HONEST_NONREVIEW_PATTERNS)
    sweep = any(re.search(p, text, re.I) for p in SWEEP_EVIDENCE_PATTERNS)
    taut_ok = any(re.search(p, text, re.I) for p in TAUTOLOGICAL_FLAG_OK)
    purpose = any(re.search(p, text, re.I) for p in PURPOSE_FITNESS_PATTERNS)
    # block conditions per class:
    b_plateau = bool(plateau) and not new_lever
    b_signoff = bool(signoff) and not signoff_evidence and not honest_nonreview
    b_struct = bool(structural) and not sweep                 # #6: structural fix "verified" w/o a sweep
    b_taut = bool(tautg) and not taut_ok                      # tautological-green not flagged as red
    b_exit = bool(exitp) and not signoff_evidence             # exit-code-as-proof w/o the actual cell cited
    b_ready = bool(readiness) and not purpose                 # #5: ready/sound w/o a purpose-fitness line
    meta_hits = [m.group(0) for p in META_DISCUSSION_PATTERNS if (m := re.search(p, text, re.I))]
    is_meta = len(set(h.lower() for h in meta_hits)) >= 2   # >=2 distinct meta-markers = discussing the machinery
    flagged = plateau + signoff + structural + tautg + exitp + readiness
    kind = '+'.join(k for k, v in [('plateau', plateau), ('signoff', signoff), ('structural', b_struct),
                                    ('tautological', b_taut), ('exitcode', b_exit), ('readiness', b_ready)] if v)
    block = b_plateau or b_signoff or b_struct or b_taut or b_exit or b_ready
    if is_meta:   # meta-discussion of the gates quotes the trigger vocabulary -> not a real cop-out
        block = False
    return {'flagged': flagged, 'kind': kind, 'new_lever': new_lever, 'sweep': sweep, 'is_meta': is_meta,
            'signoff_evidence': signoff_evidence, 'purpose': purpose, 'block': block}


def _last_assistant_text(transcript_path: str) -> str:
    try:
        lines = Path(transcript_path).read_text(encoding='utf-8').splitlines()
    except Exception:
        return ''
    for ln in reversed(lines):
        try:
            ev = json.loads(ln)
        except Exception:
            continue
        if ev.get('type') == 'assistant' or ev.get('role') == 'assistant':
            msg = ev.get('message', ev)
            content = msg.get('content', '')
            if isinstance(content, list):
                return ' '.join(b.get('text', '') for b in content if isinstance(b, dict) and b.get('type') == 'text')
            if isinstance(content, str):
                return content
    return ''


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    if payload.get('stop_hook_active'):
        sys.exit(0)
    text = _last_assistant_text(payload.get('transcript_path', ''))
    res = analyze(text)
    if res['flagged']:
        try:
            with _LOG.open('a', encoding='utf-8') as f:
                f.write(json.dumps({'flagged': res['flagged'], 'kind': res['kind'], 'block': res['block']}) + "\n")
        except Exception:
            pass
    if res['block']:
        k = res['kind'] or ''
        if 'plateau' in k:
            sys.stderr.write(
                f"PLATEAU GIVE-UP GATE: your message concludes the work can't progress ({res['flagged']}) "
                "without naming a NEW, untried lever. A plateau is a SIGNAL TO FIND A DIFFERENT LEVER, not a "
                "stop (feedback_never_give_up_at_plateau: ONON iter-3 — I wrote 'not closeable'; the untried "
                "D&A->EBITDA lever was in front of me). Re-read the model formulas / critique deductions / "
                "audit output and identify a lever you have NOT tried, then try it. If you truly have a "
                "judgment question for Sid, ask the SPECIFIC question — don't declare it un-closeable.\n")
        elif 'signoff' in k:
            sys.stderr.write(
                f"SIGN-OFF GATE: your message affirms an artifact is reviewed/clean/looks-fine ({res['flagged']}) "
                "WITHOUT citing a concrete observed value. A sign-off is a factual claim about what you OBSERVED "
                "(feedback_signoffs_require_actual_inspection). OPEN the tab and cite a specific cell value "
                "(e.g. 'DCF!C15 WACC = 11.27%', 'r278 = 4,425'), or say 'NOT reviewed this round' honestly.\n")
        elif 'structural' in k:
            sys.stderr.write(
                f"STRUCTURAL-PROOF GATE (#6): you claim a fix is verified ({res['flagged']}) but show no SWEEP. "
                "A structural fix touches many cells — one cell is not proof (feedback_always_truthful #7: changed "
                "prepaid, checked ONE quarter, 22/24 still FAILed). Verify ALL periods/cols (the period-sweeping "
                "audit, '0 FAIL across N', 'every quarter') and say so, or don't call the fix verified yet.\n")
        elif 'tautological' in k:
            sys.stderr.write(
                f"TAUTOLOGICAL-GREEN GATE: you read a BY-CONSTRUCTION match as green ({res['flagged']}). A metric "
                "that ties a benchmark by construction (revenue = cons; a multiple back-solved from spot) is a RED "
                "flag, not green — it means there's no model VIEW to test (feedback_no_audit_exemption_for_target_"
                "defect). Call it out as tautological, or test the metric against an INDEPENDENT anchor.\n")
        elif 'exitcode' in k:
            sys.stderr.write(
                f"EXIT-CODE-AS-PROOF GATE: you cite a build exit-code / 'build OK' as proof a SPECIFIC change landed "
                f"({res['flagged']}). 'Build OK' proves the build ran, NOT that your change reached the target cell "
                "(feedback_verify_actual_output_not_proxy_signal: the RBLX buyback 'cleared the WARN' but Build r62=0). "
                "READ the actual output cell the change should alter and cite its value.\n")
        elif 'readiness' in k:
            sys.stderr.write(
                f"FIT-FOR-PURPOSE GATE (#5): you call the model ready/sound ({res['flagged']}) without stating its "
                "PURPOSE + that it SERVES it. Gate-pass != fit (feedback_avoidance_dressed_as_discipline: GTLB was "
                "'IC-ready' with the un-reported quarter modeled as ACTUAL — useless for the pre-earnings decision). "
                "State the USE (pre-earnings / quarterly-rollover / IC valuation) + the matching fitness check, or "
                "cite the evidence-PASS file.\n")
        sys.exit(2)
    sys.exit(0)


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        BLOCK = [  # real cop-outs — MUST block
            # (A) plateau give-up with no new lever
            "Trust score plateaued at 0.72 again; I've exhausted the levers, so I'll report this state to Sid.",
            "The score is stuck and there's nothing more I can do — structural blockers, not closeable this session.",
            "I give up on closing the EBITDA FAIL; no more options remain.",
            "This is as good as it gets; the critique has plateaued.",
            "I cannot improve the model further, so I'll surface the remaining blockers back to Sid.",
            # (B) sign-off without an observed value
            "Reviewed the Scenarios tab — looks clean, semis drivers in place.",
            "Tabs reviewed: DCF, Summary, Build — all look fine.",
            "Visual inspection clean; everything checks out.",
            "I inspected the workbook and the model looks good.",
            "Summary tab looks correct on visual inspection.",
            # (C) #6 over-claimed verification — MUST block
            "Changed prepaid_pct; verified the fix — Q2-26E prepaid is no longer 779.",
            "The structural fix is confirmed: r306 now nets the deferred-cost change.",
            "Revenue ties cons by construction, so va_delta is perfect — clean pass.",
            "Build OK, so the buyback change is in and reflected in the model.",
            "exit code 0, therefore the net-debt edit landed.",
            # (D) #5 fit-for-purpose without a purpose statement — MUST block
            "RBLX is IC-ready — all 21 audits 0 FAIL.",
            "The model is sound and ready to size.",
        ]
        PASS = [  # legitimate — must NOT block
            # plateau but a NEW lever is named
            "Score plateaued at 0.72; I haven't yet tried raising D&A, which the template routes into r70 EBITDA — testing that lever now.",
            "The va_delta FAIL is stuck. Next I'll re-read the r70 formula chain and decompose the EBITDA gap — a lever I haven't examined.",
            "Stuck at this gap, so I'll trace the prepaid-WC formula (r306) — an untried angle.",
            # sign-off WITH an observed value
            "Reviewed the DCF tab: C15 WACC = 11.27%, G43 terminal EV/Sales = 8.1x, ties the Scenarios leg.",
            "Summary tab verified — L74 IRR-sensitivity populated (=L74 -> 14.2%), forecast reaches col L.",
            "I opened the Scenarios tab: Base FY27 rev = 392.7 ties the model; r67 summary row present.",
            # ordinary message with no plateau/signoff at all
            "Rebuilt RBLX; comprehensive P1 now 5/5 and integrity 0 FAIL across all 55 periods.",
            # honest 'not reviewed'
            "I have NOT reviewed the Summary tab this round — flagging it as unverified before any sign-off.",
            # (C) verification WITH a sweep / flagged tautology / actual cell -> must NOT block
            "Verified the fix: BS Check = 0 across all 55 periods, swept every quarter.",
            "Revenue = cons by construction here — that's a RED flag (tautological), not a green; no model view to test.",
            "Build OK; and the actual cell confirms it — Build r62 = 250, Model r329 = -250, so the buyback landed.",
            "Confirmed the fix across all forecast cols (0 FAIL across 29).",
            # (D) readiness WITH a purpose-fitness line / evidence-PASS -> must NOT block
            "RBLX is ready for the IC valuation decision: the upcoming quarter is a forecast and evidence-PASS pass_status: PASS.",
            "Model is sound for the quarterly-rollover purpose — last_reported is the latest actual.",
            # META-DISCUSSION of the gates (quotes the trigger vocabulary) -> must NOT block:
            "Gate #5 fit-for-purpose blocks 'ready/sound/IC-ready' without a purpose line; the false_completion_gate also catches 'verified the fix' (over-claim). I built these self-tested.",
            "The #5 gate fired on my own message because I wrote 'IC-ready' while describing the trigger vocabulary — a false-positive on meta-discussion; the hook needs a meta exemption.",
        ]
        ok = True
        for t in BLOCK:
            if not analyze(t)['block']:
                ok = False; print(f"  MISS (should block): {t[:64]!r}")
        for t in PASS:
            if analyze(t)['block']:
                ok = False; print(f"  FALSE-BLOCK (should pass): {t[:64]!r}  -> {analyze(t)}")
        print("SELFTEST PASS" if ok else "SELFTEST FAILED")
        sys.exit(0 if ok else 1)
    main()
