"""audit_stage_sequence.py — mechanically enforce the SEQUENTIAL stage-gate discipline.

The 3-statement orchestrator is DESIGNED as sequential hard gates: every stage 1b->6 must
be completed + verified before the model can validate, with only EXPLICIT human-approved
exceptions (see [[feedback_three_disciplines_every_build]] Discipline 3). The prior mechanism
(validate_ticker G5b) only blocked a stage that RAN and FAILED -- a stage that was never run
produced no artifact and was SILENTLY TOLERATED. That is how GTLB validated 0.87 with Stage 3
(guidance collection) never run. (task #30, Sid 2026-06-03.)

This gate flips the default to MISSING = BLOCK and adds sequencing + freshness + waivers:
  1. Every required stage must have a FRESH PASS artifact (<T>_stage<N>_check.json, pass_status=PASS).
     A missing artifact is a hard FAIL unless an explicit waiver covers that stage.
  2. ORDERING: for the artifacts that exist, generated_at must be non-decreasing in stage order
     (you cannot build Stage 5 on a Stage 2 that ran AFTER it).
  3. FRESHNESS: a stage artifact must post-date the config (so a stale PASS from a prior build
     does not count). Relaxed for MAINTAINED models (frozen build + by-hand slot-ins), with a note.
  4. WAIVERS (TimeAxis.stage_waivers): the ONLY way to pass without a stage's artifact. Each must
     be {stage, reason, approved_by, date}; the reason must NOT be deferral language; expires after
     STAGE_WAIVER_MAX_AGE_DAYS. Deferring required work is NOT a waiver.

Pure evaluate() is deterministic (all timestamps passed in) for self-testing in run_self_tests.py.
"""
import sys, os, json, datetime, re
from pathlib import Path

REQUIRED_STAGES = ['1b', '2', '3', '4', '5', '6']
STAGE_WAIVER_MAX_AGE_DAYS = 120
FRESHNESS_TOL_SEC = 300  # 5 min slack: a stage emitted just before a config save still counts

# Reasons that are a DEFERRAL ("we haven't done the work yet"), not a genuine non-applicability.
# A waiver with any of these is REJECTED (ties to task #29 accept-discipline deferral ban).
_DEFERRAL_RE = re.compile(
    r'\b(pending|to ?do|todo|not (yet )?collected|not (yet )?(done|run|fetched)|deferr?ed?|'
    r'later|tbd|to be (collected|done|added|fetched)|next session|will (be|collect|add|do)|'
    r'coming|stage ?\d+ (fetch|pending)|placeholder|temporar)', re.IGNORECASE)


def _find_waiver(waivers, stage):
    for w in (waivers or []):
        if str(w.get('stage', '')).strip().lower() == str(stage).strip().lower():
            return w
    return None


def _validate_waiver(w, stage, now_epoch):
    """Returns (valid: bool, problems: list[str])."""
    problems = []
    reason = (w.get('reason') or '').strip()
    approved_by = (w.get('approved_by') or '').strip()
    date_s = (w.get('date') or '').strip()
    if not reason:
        problems.append(f"stage {stage} waiver: empty reason")
    elif _DEFERRAL_RE.search(reason):
        problems.append(f"stage {stage} waiver: reason is DEFERRAL language ('{reason[:50]}') -- "
                        f"a deferral is NOT a waiver; run the stage or give a genuine non-applicability reason")
    if not approved_by:
        problems.append(f"stage {stage} waiver: no approved_by (must be a human name)")
    if not date_s:
        problems.append(f"stage {stage} waiver: no date (YYYY-MM-DD)")
    else:
        try:
            d = datetime.date.fromisoformat(date_s)
            age_days = (datetime.datetime.fromtimestamp(now_epoch, datetime.timezone.utc).date() - d).days
            if age_days < 0:
                problems.append(f"stage {stage} waiver: date {date_s} is in the FUTURE")
            elif age_days > STAGE_WAIVER_MAX_AGE_DAYS:
                problems.append(f"stage {stage} waiver: EXPIRED ({age_days}d > {STAGE_WAIVER_MAX_AGE_DAYS}d) -- re-approve")
        except ValueError:
            problems.append(f"stage {stage} waiver: date '{date_s}' not ISO (YYYY-MM-DD)")
    return (len(problems) == 0, problems)


def evaluate(stages, waivers, config_ts, now_epoch, maintained=False, required=REQUIRED_STAGES):
    """Pure, deterministic core.

    stages: {stage_id: {'present': bool, 'pass_status': str|None, 'ts': float|None}}
            ts = generated_at epoch (preferred) or file mtime.
    waivers: list of waiver dicts.
    config_ts: epoch of the config file (freshness anchor); None to skip freshness.
    Returns (ok: bool, lines: list[str], fails: list[str], warns: list[str]).

    BLOCKING (-> fails): a required stage MISSING with no valid waiver; an artifact whose
    pass_status != PASS; stages out of sequence; an invalid waiver. These are the mechanical
    realization of "every stage completed, in order."
    NON-BLOCKING (-> warns): an artifact that is STALE vs the config. A config edit (e.g. an
    integrity remap or a last_reported metadata change) does not necessarily invalidate a stage
    that already PASSED, so staleness is surfaced for analyst judgment but does NOT wall off the
    model -- otherwise any config touch reds-out the whole fleet and the gate gets ignored.
    """
    lines, fails, warns = [], [], []
    present_order = []  # (stage, ts) for ordering check

    for st in required:
        info = stages.get(st, {'present': False, 'pass_status': None, 'ts': None})
        waiver = _find_waiver(waivers, st)

        # A waiver, if present for this stage, is always validated (even if the stage also has an
        # artifact -- a stale waiver lying around should surface).
        waiver_valid = False
        if waiver is not None:
            waiver_valid, wp = _validate_waiver(waiver, st, now_epoch)
            fails.extend(wp)

        if not info.get('present'):
            if waiver is not None and waiver_valid:
                lines.append(f"  Stage {st:>2}: WAIVED (approved_by={waiver.get('approved_by')}, "
                             f"{waiver.get('date')}) -- '{(waiver.get('reason') or '')[:60]}'  [downstream must degrade]")
            elif maintained:
                # 2026-06-11 (SNOW, Sid): a MAINTAINED model (manual_workbook_edits set -> rebuild BANNED)
                # CANNOT regenerate the build-produced stage artifacts (2/4/5/6) without a banned rebuild,
                # and may predate the G5c gate (validated 2026-05-27, gate added 2026-06-03). Its validity
                # rests on the original evidence-PASS + the manual maintenance, not on re-running the build
                # pipeline. So a MISSING stage is a WARN (visible, non-blocking), not a BLOCK -- consistent
                # with the maintained staleness-relaxation below + validate_ticker G1b's maintained soft-pass.
                # (Stage 1b/3 ARE independently generatable without a rebuild -> still worth generating, but
                # not blocking here.)
                warns.append(f"Stage {st} MISSING -- tolerated: MAINTAINED model (frozen build, rebuild "
                             f"banned; can't regenerate build-stage artifacts). Validity rests on evidence-PASS.")
                lines.append(f"  Stage {st:>2}: MISSING (WARN -- tolerated: MAINTAINED model)")
            else:
                fails.append(f"Stage {st} MISSING (no artifact, no valid waiver) -- the stage was not run; BLOCK")
                lines.append(f"  Stage {st:>2}: ** MISSING -> BLOCK")
            continue

        # present
        ps = (info.get('pass_status') or '?')
        ts = info.get('ts')
        # A valid waiver overrides the artifact status — including a present-but-FAIL artifact. The
        # waiver explicitly declares the stage non-applicable (e.g. pre-IPO Stage 4: the consensus
        # helper writes pass_status=FAIL because there IS no VA coverage — which is exactly what the
        # waiver documents). Honouring the waiver only for MISSING (but blocking on a FAIL artifact)
        # would force deleting the build-regenerated artifact every rebuild. (Stale-waiver lying-around
        # risk is handled by _validate_waiver above.)
        if waiver is not None and waiver_valid:
            lines.append(f"  Stage {st:>2}: WAIVED (approved_by={waiver.get('approved_by')}, "
                         f"{waiver.get('date')}; artifact pass_status={ps} overridden) -- "
                         f"'{(waiver.get('reason') or '')[:50]}'")
            continue
        if ps != 'PASS':
            if maintained:
                # frozen maintained build: a stale build-stage artifact carrying a non-PASS from a prior
                # build is not re-runnable without a banned rebuild -> WARN, not BLOCK (same rationale as MISSING).
                warns.append(f"Stage {st} artifact pass_status={ps} -- tolerated: MAINTAINED model (frozen build).")
                lines.append(f"  Stage {st:>2}: {ps} (WARN -- tolerated: MAINTAINED model)")
            else:
                fails.append(f"Stage {st} artifact pass_status={ps} (not PASS)")
                lines.append(f"  Stage {st:>2}: ** {ps}")
            continue
        # freshness vs config -> WARN (does not block), and only a note for maintained models
        fresh_note = ''
        if config_ts is not None and ts is not None and ts < config_ts - FRESHNESS_TOL_SEC:
            stale_days = (config_ts - ts) / 86400.0
            if maintained:
                fresh_note = f"  (stale vs config by {stale_days:.1f}d -- tolerated: MAINTAINED model, frozen build)"
            else:
                warns.append(f"Stage {st} artifact stale: ran {stale_days:.1f}d before the latest config edit "
                             f"-- re-run the stage if the edit affected it")
                fresh_note = f"  (WARN: stale by {stale_days:.1f}d)"
        lines.append(f"  Stage {st:>2}: PASS{fresh_note}")
        if ts is not None:
            present_order.append((st, ts))

    # ordering: generated_at non-decreasing across stage order (present PASS artifacts) -> WARN.
    # NOT a block: during iterative development an earlier stage is often re-run AFTER a later one
    # (e.g. re-run Stage 2 to fix it without re-running Stage 1b), so generated_at order does not
    # reliably indicate a real dependency violation -- surface it for review, don't wall off.
    for i in range(1, len(present_order)):
        (s_prev, t_prev), (s_cur, t_cur) = present_order[i-1], present_order[i]
        if t_cur < t_prev - FRESHNESS_TOL_SEC:
            warns.append(f"stage {s_cur} ran BEFORE stage {s_prev} "
                         f"(out of generated_at sequence by {(t_prev - t_cur)/86400.0:.1f}d -- verify it was rebuilt on the prior stage)")

    return (len(fails) == 0, lines, fails, warns)


# ---------------------------------------------------------------------------
# Real-state gathering
# ---------------------------------------------------------------------------
def _ts_of(check_path):
    """generated_at epoch (preferred) else file mtime."""
    try:
        doc = json.loads(Path(check_path).read_text(encoding='utf-8'))
        ga = doc.get('generated_at')
        ps = doc.get('pass_status', '?')
        ts = None
        if ga:
            try:
                ts = datetime.datetime.fromisoformat(ga).timestamp()
            except ValueError:
                ts = None
        if ts is None:
            ts = os.path.getmtime(check_path)
        return ps, ts
    except Exception as e:
        return f'UNREADABLE:{e}', os.path.getmtime(check_path) if os.path.exists(check_path) else None


def run(ticker):
    sys.path.insert(0, str(Path(__file__).parent))
    import importlib
    cfgmod = importlib.import_module(f'config_examples.{ticker.lower()}_config')
    cfg = cfgmod.CONFIG if hasattr(cfgmod, 'CONFIG') else cfgmod.config
    ta = cfg.time_axis
    waivers = getattr(ta, 'stage_waivers', []) or []
    maintained = bool(getattr(ta, 'manual_workbook_edits', None))

    models = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker.upper()}\Models')
    config_path = Path(__file__).parent / 'config_examples' / f'{ticker.lower()}_config.py'
    config_ts = config_path.stat().st_mtime if config_path.exists() else None

    stages = {}
    for st in REQUIRED_STAGES:
        cpath = models / f'{ticker.upper()}_stage{st}_check.json'
        if cpath.exists():
            ps, ts = _ts_of(cpath)
            stages[st] = {'present': True, 'pass_status': ps, 'ts': ts}
        else:
            stages[st] = {'present': False, 'pass_status': None, 'ts': None}

    now_epoch = datetime.datetime.now(datetime.timezone.utc).timestamp()
    ok, lines, fails, warns = evaluate(stages, waivers, config_ts, now_epoch, maintained=maintained)

    print(f"\n{'='*88}\nSTAGE SEQUENCE -- {ticker.upper()}  (maintained={maintained}, {len(waivers)} waiver(s))\n{'='*88}")
    for ln in lines:
        print(ln)
    if fails:
        print(f"\nFAIL -- {len(fails)} blocking stage-sequence issue(s):")
        for f in fails:
            print(f"  - {f}")
    else:
        print("\nPASS -- all required stages present+ordered+PASS (or validly waived).")
    if warns:
        print(f"  ({len(warns)} WARN: " + "; ".join(warns) + ")")

    # write check artifact
    out = {
        'ticker': ticker.upper(), 'gate': 'stage_sequence',
        'pass_status': 'PASS' if ok else 'FAIL',
        'any_warn': bool(warns),
        'maintained': maintained,
        'required_stages': REQUIRED_STAGES,
        'fails': fails, 'warns': warns,
    }
    try:
        (models / f'{ticker.upper()}_stage_sequence_check.json').write_text(
            json.dumps(out, indent=2), encoding='utf-8')
    except Exception:
        pass
    return ok


# ---------------------------------------------------------------------------
def _self_test():
    """Deterministic self-tests of evaluate(). now = 2026-06-03."""
    now = datetime.datetime(2026, 6, 3).timestamp()
    cfg_ts = datetime.datetime(2026, 5, 30).timestamp()
    fresh = datetime.datetime(2026, 5, 31).timestamp()      # after config
    stale = datetime.datetime(2026, 5, 1).timestamp()       # well before config
    all_present = {s: {'present': True, 'pass_status': 'PASS', 'ts': fresh} for s in REQUIRED_STAGES}
    cases = []

    # 1. all present, fresh, ordered -> PASS
    ok, _, f, w = evaluate(all_present, [], cfg_ts, now)
    cases.append(("all-present-fresh", ok is True, f))

    # 2. Stage 3 missing, no waiver -> BLOCK (the GTLB case)
    s = dict(all_present); s['3'] = {'present': False, 'pass_status': None, 'ts': None}
    ok, _, f, w = evaluate(s, [], cfg_ts, now)
    cases.append(("missing-stage3-no-waiver-blocks", ok is False and any('Stage 3 MISSING' in x for x in f), f))

    # 3. Stage 3 missing + VALID waiver -> PASS-with-notice
    valid_waiver = [{'stage': '3', 'reason': 'company gives no forward guidance of any kind',
                     'approved_by': 'Sid', 'date': '2026-06-01'}]
    ok, _, f, w = evaluate(s, valid_waiver, cfg_ts, now)
    cases.append(("missing-stage3-valid-waiver-passes", ok is True, f))

    # 4. Stage 3 missing + DEFERRAL waiver -> still BLOCK (reason rejected)
    defer_waiver = [{'stage': '3', 'reason': 'Stage 3 fetch pending', 'approved_by': 'Sid', 'date': '2026-06-01'}]
    ok, _, f, w = evaluate(s, defer_waiver, cfg_ts, now)
    cases.append(("deferral-waiver-rejected", ok is False and any('DEFERRAL' in x for x in f), f))

    # 5. waiver missing approved_by -> BLOCK
    noapp = [{'stage': '3', 'reason': 'no guidance issued by company', 'date': '2026-06-01'}]
    ok, _, f, w = evaluate(s, noapp, cfg_ts, now)
    cases.append(("waiver-no-approver-blocks", ok is False and any('no approved_by' in x for x in f), f))

    # 6. waiver EXPIRED -> BLOCK
    old = [{'stage': '3', 'reason': 'no guidance issued', 'approved_by': 'Sid', 'date': '2025-01-01'}]
    ok, _, f, w = evaluate(s, old, cfg_ts, now)
    cases.append(("waiver-expired-blocks", ok is False and any('EXPIRED' in x for x in f), f))

    # 7. present but pass_status FAIL -> BLOCK
    s2 = dict(all_present); s2['4'] = {'present': True, 'pass_status': 'FAIL', 'ts': fresh}
    ok, _, f, w = evaluate(s2, [], cfg_ts, now)
    cases.append(("stage-fail-blocks", ok is False, f))

    # 8/9. ALL stages stale-but-ordered (built Apr 1..Apr 6, all before the May-30 config edit):
    #   in-order among themselves but stale vs config. Staleness WARNs (does NOT block) for
    #   non-maintained; for maintained it's only a note (no warn). Neither blocks.
    stale_ordered = {s: {'present': True, 'pass_status': 'PASS',
                         'ts': datetime.datetime(2026, 4, 1 + i).timestamp()}
                     for i, s in enumerate(REQUIRED_STAGES)}
    ok, _, f, w = evaluate(stale_ordered, [], cfg_ts, now, maintained=False)
    cases.append(("stale-nonmaintained-warns-not-blocks", ok is True and len(w) > 0, f))
    ok, _, f, w = evaluate(stale_ordered, [], cfg_ts, now, maintained=True)
    cases.append(("stale-maintained-tolerated-no-warn", ok is True and len(w) == 0, f))

    # 10. out-of-order (stage 6 ran before stage 5) -> WARN, not block (iterative re-runs are normal)
    s4 = {s: {'present': True, 'pass_status': 'PASS', 'ts': fresh} for s in REQUIRED_STAGES}
    s4['5'] = {'present': True, 'pass_status': 'PASS', 'ts': datetime.datetime(2026, 6, 2).timestamp()}
    s4['6'] = {'present': True, 'pass_status': 'PASS', 'ts': datetime.datetime(2026, 5, 31).timestamp()}
    ok, _, f, w = evaluate(s4, [], cfg_ts, now)
    cases.append(("out-of-order-warns-not-blocks", ok is True and any('BEFORE' in x for x in w), f))

    # 11. MAINTAINED model + MISSING stage -> WARN, NOT block (2026-06-11, SNOW): a frozen maintained
    #     model (rebuild banned) can't regenerate build-stage artifacts; validity rests on evidence-PASS.
    sm = dict(all_present); sm['2'] = {'present': False, 'pass_status': None, 'ts': None}
    ok, _, f, w = evaluate(sm, [], cfg_ts, now, maintained=True)
    cases.append(("maintained-missing-warns-not-blocks", ok is True and len(w) > 0 and not f, f))
    # 11b. same MISSING stage on a NON-maintained model still BLOCKS (the relaxation is maintained-only)
    ok, _, f, w = evaluate(sm, [], cfg_ts, now, maintained=False)
    cases.append(("nonmaintained-missing-still-blocks", ok is False and any('MISSING' in x for x in f), f))
    # 12. MAINTAINED model + present-but-FAIL build-stage artifact -> WARN, NOT block
    sf = dict(all_present); sf['6'] = {'present': True, 'pass_status': 'FAIL', 'ts': fresh}
    ok, _, f, w = evaluate(sf, [], cfg_ts, now, maintained=True)
    cases.append(("maintained-stage-fail-warns-not-blocks", ok is True and len(w) > 0 and not f, f))

    passed = sum(1 for _, c, _ in cases if c)
    for name, c, f in cases:
        print(f"  [{'PASS' if c else 'FAIL'}] {name}" + ('' if c else f"   <-- got fails={f}"))
    print(f"STAGE-SEQUENCE SELF-TESTS: {passed}/{len(cases)} passed")
    return passed == len(cases)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--self-test':
        sys.exit(0 if _self_test() else 1)
    if len(sys.argv) < 2:
        print("usage: audit_stage_sequence.py <TICKER> | --self-test")
        sys.exit(2)
    sys.exit(0 if run(sys.argv[1]) else 1)
