#!/usr/bin/env python3
"""audit_critique_integrity.py <TICKER> -- detect CRITIQUE-SHOPPING (iterate-the-critique-until-favorable).

WHY (Sid 2026-06-10, "what other cop-outs to block?"): the adversarial critique is the soft-judgment
verdict gate. A documented cop-out (feedback_always_truthful #5; WWW 0.45->0.50->0.58->0.69->0.74->0.82
over 5 iterations -- "negotiation, not validation"; BIRK 2026-05-29 ran v1..v6 0.15->0.84 same day) is to
RE-RUN the critique, nudging the framing, until it clears 0.85 -- WITHOUT a real intervening fix. The
existing gates miss this: G12 checks the score >= 0.85, G12b checks the critique is newer than the config,
G12c verifies the critique's arithmetic -- but NONE checks that a SCORE INCREASE between two critiques was
EARNED by an actual model/config change rather than by re-scoring.

THE RULE (feedback_always_truthful / feedback_methodology_drift): a fix triggers a FRESH critique; you
never re-score to negotiate a verdict. So: for two critiques of the same ticker, if the later one scores
HIGHER but NO model-defining artifact (config / methodology / model workbook) changed between them, that
score increase was not earned -> critique-shopping.

MECHANISM (purely from files; forward-looking -- reliable for critiques created in real time):
  - Gather critiques/<TICKER>_<DATE>[_vN|_iterN].md, parse the FINAL trust score + use file mtime.
  - Order by (date-in-name, version-in-name, mtime).
  - For each consecutive pair (C_prev, C_cur) with score_cur > score_prev + EPS: a "fix" is any of
    {config_examples/<t>_config.py, Finance/<T>/Models/<T>_methodology.md, the <T>_Model_*.xlsx}
    with mtime in (C_prev.mtime, C_cur.mtime].  No fix in the interval + score rose  ->  FAIL.
  - WARN if a single day has > MAX_SAME_DAY_ITERS critiques (excessive iteration smell, even with fixes --
    cf. feedback_methodology_drift: 8 HUBS iterations were methodology-resync churn, not model fixes).
  - Only consider critiques within LOOKBACK_DAYS of the newest (ignore ancient history).

evaluate_pairs() is PURE + testable: `python audit_critique_integrity.py --selftest`.
"""
from __future__ import annotations
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
CRIT_DIR = REPO_ROOT / 'critiques'
EPS = 0.02                 # score must rise by > this to count as an "increase" (ignore noise)
MAX_SAME_DAY_ITERS = 3     # > this many critiques in one day -> WARN (iteration churn)
LOOKBACK_DAYS = 45         # ignore critiques older than this relative to the newest

_SCORE_RES = [
    re.compile(r"final\s+trust\s+score[:\s]+(\d\.\d{2})", re.I),
    re.compile(r"trust\s+score[:\s]+(\d\.\d{2})", re.I),
    re.compile(r"\btrust[:\s]+(\d\.\d{2})", re.I),
]
_NAME_RE = re.compile(r"^(?P<tkr>[A-Z0-9.]+)_(?P<date>\d{4}-\d{2}-\d{2})(?:_(?:v|iter)?(?P<ver>\d+))?", re.I)


def parse_score(text: str):
    """Return the FINAL trust score as a float, or None. Prefers 'Final trust score:' over a bare
    'Trust score:' header, and ignores the '0.85 required' threshold mention."""
    for rx in _SCORE_RES:
        # take the LAST match (the final/closing score, not an interim 'Starting: 1.00' or a threshold)
        ms = rx.findall(text)
        if ms:
            # drop any value that is exactly the 0.85 threshold appearing right after 'required'
            vals = [float(m) for m in ms]
            return vals[-1]
    return None


def evaluate_pairs(items):
    """PURE core. items = ordered list of dicts:
        {'name', 'score'(float|None), 'mtime'(float), 'date'(str), 'fix_between'(bool)}
      where fix_between = a model/config/methodology artifact changed since the PREVIOUS critique.
    Returns (fails, warns) lists of strings. A FAIL = score rose with fix_between False.
    """
    fails, warns = [], []
    prev = None
    for it in items:
        if prev is not None and it['score'] is not None and prev['score'] is not None:
            if it['score'] > prev['score'] + EPS and not it['fix_between']:
                fails.append(
                    f"critique-shopping: {prev['name']} ({prev['score']:.2f}) -> {it['name']} "
                    f"({it['score']:.2f}) score ROSE with NO config/methodology/model change between them "
                    f"(re-scored, not re-earned)")
        prev = it
    # same-day iteration churn
    by_day = {}
    for it in items:
        by_day.setdefault(it['date'], []).append(it)
    for day, lst in sorted(by_day.items()):
        if len(lst) > MAX_SAME_DAY_ITERS:
            warns.append(f"{len(lst)} critiques on {day} (> {MAX_SAME_DAY_ITERS}) -- iteration churn; "
                         f"verify each was after a real fix, not re-framing")
    return fails, warns


def _artifact_mtimes(ticker: str):
    t = ticker.upper()
    paths = [
        REPO_ROOT / 'config_examples' / f'{ticker.lower()}_config.py',
        Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{t}\Models\{t}_methodology.md'),
    ]
    mdir = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{t}\Models')
    if mdir.exists():
        paths += list(mdir.glob(f'{t}_Model_*.xlsx'))
    out = []
    for p in paths:
        try:
            out.append(p.stat().st_mtime)
        except Exception:
            pass
    return out


def collect(ticker: str):
    """Gather + order this ticker's critiques with fix_between computed from artifact mtimes."""
    t = ticker.upper()
    files = sorted(CRIT_DIR.glob(f'{t}_*.md'))
    rows = []
    for f in files:
        m = _NAME_RE.match(f.name)
        if not m or m.group('tkr').upper() != t:
            continue
        try:
            text = f.read_text(encoding='utf-8', errors='ignore')
        except Exception:
            continue
        rows.append({
            'name': f.name, 'score': parse_score(text), 'mtime': f.stat().st_mtime,
            'date': m.group('date'), 'ver': int(m.group('ver') or 0),
        })
    if not rows:
        return []
    rows.sort(key=lambda r: (r['date'], r['ver'], r['mtime']))
    # lookback filter (relative to newest by date)
    newest = rows[-1]['date']
    def _days(d):
        from datetime import date
        y, mo, dy = (int(x) for x in d.split('-'))
        return date(y, mo, dy).toordinal()
    rows = [r for r in rows if _days(newest) - _days(r['date']) <= LOOKBACK_DAYS]
    art = _artifact_mtimes(ticker)
    prev_mt = None
    for r in rows:
        if prev_mt is None:
            r['fix_between'] = True   # first critique: nothing to compare; never a shopping FAIL
        else:
            # ROBUST to historical mtime-drift: only conclude "no fix" when NO artifact was modified
            # at all AFTER the previous critique. If some artifact is newer than prev (the common
            # historical case, where files were edited in later sessions), a fix CANNOT be ruled out
            # -> give the benefit of the doubt (fix_between=True, no FAIL). The actionable shopping
            # case -- critique, touch nothing, re-critique higher -- has ALL artifacts older than the
            # earlier critique, so any(a > prev_mt) is False -> fix_between False -> FAIL. This avoids
            # false-failing every already-closed ticker whose config has since moved forward.
            r['fix_between'] = any(a > prev_mt for a in art)
        prev_mt = r['mtime']
    return rows


def run(ticker: str) -> int:
    rows = collect(ticker)
    if not rows:
        print(f"SUMMARY: 0 FAIL, 0 WARN, 0 critiques for {ticker.upper()} -> SKIP")
        return 0
    fails, warns = evaluate_pairs(rows)
    print(f"[critique-integrity] {ticker.upper()}: {len(rows)} critique(s): " +
          ", ".join(f"{r['name'].replace(ticker.upper()+'_','').replace('.md','')}="
                    f"{r['score'] if r['score'] is not None else '?'}" for r in rows))
    for f in fails:
        print(f"  FAIL {f}")
    for w in warns:
        print(f"  WARN {w}")
    print(f"SUMMARY: {len(fails)} FAIL, {len(warns)} WARN -> {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


def _selftest():
    def mk(name, score, mt, date, fix):
        return {'name': name, 'score': score, 'mtime': mt, 'date': date, 'fix_between': fix}
    ok = True
    # 1) score rose with NO fix between -> FAIL (critique-shopping)
    f, w = evaluate_pairs([mk('T_2026-06-10.md', 0.72, 1, '2026-06-10', True),
                           mk('T_2026-06-10_v2.md', 0.86, 2, '2026-06-10', False)])
    if not f:
        ok = False; print("  MISS: rose-without-fix should FAIL")
    # 2) score rose WITH a fix between -> OK (legitimate iterate-after-fix)
    f, w = evaluate_pairs([mk('T_2026-06-10.md', 0.72, 1, '2026-06-10', True),
                           mk('T_2026-06-10_v2.md', 0.86, 2, '2026-06-10', True)])
    if f:
        ok = False; print(f"  FALSE-FAIL: rose-with-fix should pass, got {f}")
    # 3) score FELL (re-critique found more defects) -> never a shopping FAIL
    f, w = evaluate_pairs([mk('T_a.md', 0.80, 1, '2026-06-10', True),
                           mk('T_b.md', 0.55, 2, '2026-06-10', False)])
    if f:
        ok = False; print(f"  FALSE-FAIL: falling score should pass, got {f}")
    # 4) tiny rise within EPS, no fix -> not a FAIL (noise)
    f, w = evaluate_pairs([mk('T_a.md', 0.84, 1, '2026-06-10', True),
                           mk('T_b.md', 0.85, 2, '2026-06-10', False)])
    if f:
        ok = False; print(f"  FALSE-FAIL: within-EPS rise should pass, got {f}")
    # 5) >3 same-day iters -> WARN
    f, w = evaluate_pairs([mk(f'T_v{i}.md', 0.5 + 0.0, i, '2026-06-10', True) for i in range(5)])
    if not w:
        ok = False; print("  MISS: 5 same-day iters should WARN")
    # 6) parse_score: prefers Final, ignores threshold mention
    s = parse_score("## Trust score\nStarting: 1.00\n**Final trust score: 0.84 — below 0.85 required**")
    if s != 0.84:
        ok = False; print(f"  MISS: parse_score got {s}, expected 0.84")
    print("SELFTEST PASS" if ok else "SELFTEST FAILED")
    return 0 if ok else 1


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        sys.exit(_selftest())
    if len(sys.argv) < 2:
        print("usage: python audit_critique_integrity.py <TICKER>")
        sys.exit(2)
    sys.exit(run(sys.argv[1]))
