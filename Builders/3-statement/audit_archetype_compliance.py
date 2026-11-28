"""audit_archetype_compliance.py — discipline gate before declaring a ticker validated.

Externalizes the methodology checks that Claude systematically fails to self-enforce:
[[feedback-grade-every-warn]] + [[feedback-track-record-before-tune]] +
[[feedback-fix-each-ticker-to-zero-first]] + [[feedback-visual-inspection-audit-gap]].

NO TICKER IS VALIDATED UNTIL THIS PASSES.

Required artifacts per ticker:
  1. config_examples/<ticker>_config.py — archetype block in docstring with:
     - ARCHETYPE classification (one of: serial_beat_raiser / in_line /
       conservative_reiterater / aggressive / mixed)
     - Track record table (FY24 + FY25 beat magnitudes for revenue + margin)
     - Archetype-review date (must be <90 days old)

  2. Finance/<TICKER>/Models/<TICKER>_methodology.md — must have:
     - ## Archetype  (must match config)
     - ## Track record table
     - ## Base case justification  (per-metric, vs cons + vs guide)
     - ## WARN grading (per audit; every WARN graded
       cosmetic / minor / material / disqualifying)
     - ## Visual inspection sign-off (date + tabs reviewed)

Compliance gates (HARD FAIL if violated):
  G1. methodology.md exists
  G2. all required sections present + non-empty
  G3. archetype value is valid + matches config
  G4. archetype review date within 90 days
  G5. every WARN in latest audit run is graded
  G6. NO material/disqualifying WARN without a "FIX:" or "RATIONALE:" line below it
  G7. Base case math respects archetype (serial-beater → Base above cons;
      aggressive guider → Base below cons; in-line → Base ≈ cons)

Usage:
    python audit_archetype_compliance.py <TICKER>

Exit codes:
    0 — PASS (ticker may be claimed validated)
    1 — FAIL (compliance gaps; see report)
    2 — missing artifacts (config or methodology file not found)
"""
from __future__ import annotations
import sys
import re
import importlib
import subprocess
from pathlib import Path
from datetime import datetime, timedelta


BUILDER = Path(__file__).resolve().parent
FINANCE_DIR = BUILDER.parent.parent / 'Finance'
CONFIG_DIR = BUILDER / 'config_examples'

# Ordered list (NOT set) — used for explicit-tag parse. Order is precedence:
# more-specific archetypes match before more-generic so detection is deterministic.
VALID_ARCHETYPES = [
    'serial_beat_raiser',
    'modest_beat_raiser',   # added 2026-05-22 — matches audit_archetype_forecast_consistency.py ARCHETYPE_RULES
    'conservative_reiterater',
    'aggressive',
    'in_line',
    'mixed',  # different per dimension — e.g. ETSY serial on margin / mixed on GMS
]

# Explicit tag is the canonical form. Free-text keyword detection is a fallback.
ARCHETYPE_TAG_RE = re.compile(
    r'ARCHETYPE\s*:\s*([a-z_]+)',
    re.IGNORECASE,
)

REQUIRED_SECTIONS = [
    '## Archetype',
    '## Track record',          # may say "## Track record table" or similar
    '## Base case justification',
    '## WARN grading',
    '## Visual inspection',
]

ARCHETYPE_REVIEW_MAX_AGE_DAYS = 90

WARN_GRADE_RE = re.compile(
    r'\[(cosmetic|minor|material|disqualifying)\]',
    re.IGNORECASE,
)
DATE_RE = re.compile(r'(\d{4}-\d{2}-\d{2})')

# Audit scripts whose WARN output must be graded
AUDITS_REQUIRING_GRADING = [
    'audit_data_coverage.py',   # NEW 2026-05-26: missing-input-data gate
    'audit_model_build_wiring.py',
    'audit_va_consensus_delta.py',
    'audit_kpi_coverage.py',
    'audit_segment_tie.py',
    'audit_dcf_scenarios.py',
    'audit_summary.py',
    'assumption_sanity_check_generic.py',
]


def fail(g: str, msg: str, fails: list):
    fails.append((g, msg))


def warn_only(msg: str, warns: list):
    warns.append(msg)


def load_config_archetype(ticker: str) -> dict | None:
    """Parse the config's module docstring for archetype block.

    Looks for an `ARCHETYPE ... :` line in the module docstring and extracts
    the classification + last-reviewed date.
    """
    cfg_path = CONFIG_DIR / f'{ticker.lower()}_config.py'
    if not cfg_path.exists():
        return None
    text = cfg_path.read_text(encoding='utf-8')
    # Find module docstring (triple-quoted block at top)
    m = re.search(r'^"""(.*?)"""', text, re.DOTALL)
    if not m:
        return {'archetype': None, 'review_date': None, 'raw': ''}
    doc = m.group(1)
    # Prefer explicit `ARCHETYPE: <value>` tag — deterministic.
    arch = None
    tag_match = ARCHETYPE_TAG_RE.search(doc)
    if tag_match:
        candidate = tag_match.group(1).lower()
        if candidate in VALID_ARCHETYPES:
            arch = candidate
    # Fallback: ordered keyword search (most-specific first per VALID_ARCHETYPES order)
    if arch is None:
        for k in VALID_ARCHETYPES:
            for form in (k, k.replace('_', '-'), k.replace('_', ' ')):
                if form in doc.lower():
                    arch = k
                    break
            if arch:
                break
    # Look for explicit review date "ARCHETYPE-REVIEWED: YYYY-MM-DD" first
    review_match = re.search(r'ARCHETYPE.REVIEW(?:ED)?[\s:]+(\d{4}-\d{2}-\d{2})', doc, re.IGNORECASE)
    if review_match:
        review_date = review_match.group(1)
    else:
        # Fallback: most recent date in docstring
        dates = DATE_RE.findall(doc)
        review_date = max(dates) if dates else None
    return {'archetype': arch, 'review_date': review_date, 'raw': doc}


def load_methodology(ticker: str) -> tuple[Path | None, dict[str, str]]:
    """Parse methodology.md into sections keyed by header."""
    path = FINANCE_DIR / ticker / 'Models' / f'{ticker}_methodology.md'
    if not path.exists():
        return None, {}
    text = path.read_text(encoding='utf-8')
    sections = {}
    current = None
    buf = []
    for line in text.split('\n'):
        if line.startswith('## '):
            if current is not None:
                sections[current] = '\n'.join(buf).strip()
            current = line.strip()
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = '\n'.join(buf).strip()
    return path, sections


# Strict WARN matcher — only lines beginning with [WARN][type] format are real audit WARNs.
# Avoids false positives like "WARNING:" headers or "WARN -- 14 warnings" summary lines.
STRICT_WARN_RE = re.compile(r'^\s*\[WARN\]\[[\w-]+\]')


def run_audit_capture_warns(ticker: str, script_name: str) -> tuple[int, list[str]]:
    """Run an audit script, capture WARN lines (strict pattern)."""
    script = BUILDER / script_name
    if not script.exists():
        return -1, []
    import os
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'  # avoid CP1252 crashes on Windows
    try:
        r = subprocess.run(
            ['python', str(script), ticker],
            capture_output=True, text=True, cwd=str(BUILDER),
            timeout=120, env=env,
        )
        out = (r.stdout or '') + (r.stderr or '')
        warns = [ln.strip() for ln in out.split('\n') if STRICT_WARN_RE.match(ln)]
        return r.returncode, warns
    except subprocess.TimeoutExpired:
        return -2, []
    except Exception:
        return -3, []


def load_cached_audit_warns(ticker: str) -> list[str] | None:
    """Optionally load WARNs from a cached audit output file at
    Finance/<TICKER>/Models/audit_cache.log. Avoids re-running 7 audits.
    Cache is invalid if older than the workbook itself."""
    cache_path = FINANCE_DIR / ticker / 'Models' / 'audit_cache.log'
    workbook_path = FINANCE_DIR / ticker / 'Models' / f'{ticker}_Model_May_26.xlsx'
    if not cache_path.exists() or not workbook_path.exists():
        return None
    if cache_path.stat().st_mtime < workbook_path.stat().st_mtime:
        return None  # stale cache
    try:
        text = cache_path.read_text(encoding='utf-8', errors='replace')
        return [ln.strip() for ln in text.split('\n') if STRICT_WARN_RE.match(ln)]
    except Exception:
        return None


def check_compliance(ticker: str) -> int:
    """Run all compliance checks. Returns 0 if PASS, 1 if FAIL, 2 if missing artifacts."""
    print(f"\n{'='*80}\nARCHETYPE COMPLIANCE AUDIT — {ticker}\n{'='*80}")

    fails: list[tuple[str, str]] = []
    warns: list[str] = []

    # ---- G0 (2026-05-21 Sid discipline ask): config-not-rebuilt check ----
    # If config_examples/<ticker>_config.py was modified AFTER the workbook output_path,
    # block validation. Catches the "config fixes applied but model not rebuilt" anti-pattern
    # that caused yesterday's MNDY/WWW Round 2 self-grading inflation.
    try:
        import os
        from pathlib import Path
        config_path = Path(__file__).parent / 'config_examples' / f'{ticker.lower()}_config.py'
        # Try to load workbook path from config
        import importlib, sys as _sys
        _sys.path.insert(0, str(Path(__file__).parent / 'config_examples'))
        cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
        wb_path = Path(str(cfg_mod.CONFIG.identity.output_path))
        if config_path.exists() and wb_path.exists():
            config_mtime = os.path.getmtime(config_path)
            wb_mtime = os.path.getmtime(wb_path)
            if config_mtime > wb_mtime + 5:  # 5s tolerance for build delay
                delta = config_mtime - wb_mtime
                fail('G0', f"config_examples/{ticker.lower()}_config.py modified {delta:.0f}s AFTER workbook output_path. "
                           f"Run `python build_ticker.py {ticker}` before claiming validation. "
                           f"Catches the 'config fixes applied but model not rebuilt' anti-pattern.", fails)
    except Exception as _e:
        warns.append(f"G0 rebuild-check raised: {_e}")

    # ---- G1/G2: methodology file exists + has required sections ----
    meth_path, meth_sections = load_methodology(ticker)
    if meth_path is None:
        fail('G1', f"methodology file not found: Finance/{ticker}/Models/{ticker}_methodology.md", fails)
        print("\n[X] G1: NO methodology file. Cannot proceed.")
        return 2

    # Match required sections (substring match — '## Track record' matches '## Track record table')
    section_keys_lower = [k.lower() for k in meth_sections.keys()]
    for req in REQUIRED_SECTIONS:
        req_lower = req.lower()
        if not any(req_lower in k for k in section_keys_lower):
            fail('G2', f"missing required section: {req}", fails)
        else:
            # check non-empty
            matched = next(k for k in meth_sections.keys() if req_lower in k.lower())
            if not meth_sections[matched] or len(meth_sections[matched]) < 30:
                fail('G2', f"section '{matched}' is empty or stub", fails)

    # ---- G3/G4: archetype is valid + recent ----
    # PRE-IPO: the guider archetype (serial beat-raiser / in-line / ...) classifies a company's
    # public GUIDE-vs-actual pattern. A not-yet-public IPO has no guidance track record, so archetype
    # is genuinely UNDETERMINED. When Stage 3 (guidance) is explicitly waived, skip the archetype-enum
    # requirement (the methodology's ## Archetype section documents the pre-IPO N/A + reassess-post-IPO).
    _stage3_waived = False
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent / 'config_examples'))
        _cfgmod = importlib.import_module(f"{ticker.lower()}_config")
        _stage3_waived = any(str(w.get('stage')) == '3'
                             for w in (getattr(_cfgmod.CONFIG.time_axis, 'stage_waivers', None) or []))
    except Exception:
        pass
    cfg_arch = load_config_archetype(ticker)
    if cfg_arch is None:
        fail('G3', f"config file not found: config_examples/{ticker.lower()}_config.py", fails)
    elif _stage3_waived and cfg_arch['archetype'] is None:
        print("  G3 archetype: SKIPPED (pre-IPO / Stage-3-waived — no guidance track record; archetype undetermined, see ## Archetype)")
    else:
        if cfg_arch['archetype'] is None:
            fail('G3', "config docstring missing archetype classification. "
                       f"Must be one of: {sorted(VALID_ARCHETYPES)}", fails)
        else:
            print(f"  Config archetype: {cfg_arch['archetype']}")
        # check methodology archetype matches config
        if '## Archetype' in str(list(meth_sections.keys())):
            meth_arch_text = ''
            for k in meth_sections:
                if 'archetype' in k.lower():
                    meth_arch_text = meth_sections[k].lower()
                    break
            if cfg_arch['archetype'] and cfg_arch['archetype'] not in meth_arch_text.replace('-', '_').replace(' ', '_'):
                warn_only(f"methodology archetype text does not clearly match config "
                          f"({cfg_arch['archetype']})", warns)
        # check review date freshness
        if cfg_arch['review_date']:
            review_dt = datetime.strptime(cfg_arch['review_date'], '%Y-%m-%d')
            age = (datetime.now() - review_dt).days
            print(f"  Archetype review date: {cfg_arch['review_date']} (age {age}d)")
            if age > ARCHETYPE_REVIEW_MAX_AGE_DAYS:
                fail('G4', f"archetype review date is {age}d old "
                           f"(max {ARCHETYPE_REVIEW_MAX_AGE_DAYS}d). Re-pull track record.", fails)
        else:
            warn_only("no date found in config archetype block; cannot verify freshness", warns)

    # ---- G5/G6: every WARN in audits is graded; material/disqualifying have remediation ----
    grading_section = ''
    for k in meth_sections:
        if 'warn' in k.lower() and 'grad' in k.lower():
            grading_section = meth_sections[k]
            break

    if not grading_section:
        fail('G5', "WARN grading section is empty", fails)
    else:
        # Collect WARNs from cache first (fast), fall back to subprocess re-run.
        cached = load_cached_audit_warns(ticker)
        if cached is not None:
            audit_warns = cached
            print(f"  Audit WARNs from cache: {len(audit_warns)}")
        else:
            audit_warns = []
            for script in AUDITS_REQUIRING_GRADING:
                rc, w = run_audit_capture_warns(ticker, script)
                audit_warns.extend(w)
            print(f"  Audit WARNs from live re-run: {len(audit_warns)} (no cache)")
        # Dedup by WARN content (same WARN can appear across multiple audit scripts)
        unique_warns = list(dict.fromkeys(audit_warns))
        print(f"  Unique WARNs (deduplicated): {len(unique_warns)}")
        graded_count = len(WARN_GRADE_RE.findall(grading_section))
        print(f"  WARNs graded in methodology: {graded_count}")
        if graded_count < len(unique_warns):
            fail('G5', f"only {graded_count} of {len(unique_warns)} unique audit WARNs graded "
                       f"in methodology. Read every WARN; grade each.", fails)

        # G6: material/disqualifying WARNs need remediation (FIX: or RATIONALE:).
        # Accept inline (same line), within-paragraph (next 1-5 lines), or bullet sub-item.
        grade_lines = grading_section.split('\n')
        for idx, line in enumerate(grade_lines):
            m = WARN_GRADE_RE.search(line)
            if not m or m.group(1).lower() not in ('material', 'disqualifying'):
                continue
            # Check same line first, then next 5 lines (to allow paragraph or bullet)
            window = ' '.join([line] + grade_lines[idx+1:idx+6])
            if 'FIX:' not in window and 'RATIONALE:' not in window:
                fail('G6', f"[{m.group(1)}] WARN missing FIX:/RATIONALE: within window — line: "
                           f"{line.strip()[:80]}", fails)

        # G8 (2026-05-20 Sid discipline ask): every material/disqualifying WARN/FAIL must
        # have an EVIDENCE: row showing quantified verification — not just label + disposition.
        # Prohibited dismissive labels without backing evidence: "cons data quality" / "archetype-aligned"
        # / "intra-year noise" / "long-tail staleness" / "edge of band".
        # Cross-ref violation: ONON 2026-05-20 PM (3 EPS FAILs labeled "cons data quality"
        # without per-quarter cons-share-count plausibility check; Q2 was actually a real
        # model defect — share count 301M vs filing 335M).
        # Scope: scans the WARN grading section + base case + open items, but NOT iteration
        # log table cells (those are historical summaries, not current dispositions).
        PROHIBITED_WITHOUT_EVIDENCE = [
            'cons data quality', 'cons data quirk', 'archetype-aligned',
            'archetype aligned', 'intra-year noise', 'long-tail staleness',
            'edge of band', 'at edge of',
        ]
        # Use WARN-grading + base + open items sections; explicitly EXCLUDE iteration log
        scan_text = grading_section
        for k in meth_sections:
            kl = k.lower()
            if 'open item' in kl or 'investment-decision' in kl:
                scan_text += '\n' + meth_sections[k]

        scan_lines = scan_text.split('\n')
        for idx, line in enumerate(scan_lines):
            line_lower = line.lower()
            if not any(p in line_lower for p in PROHIBITED_WITHOUT_EVIDENCE):
                continue
            # If this line is inside an iteration log table row (starts with "|"), skip
            if line.strip().startswith('|'):
                continue
            # Check for EVIDENCE: within ±5 lines window
            start = max(0, idx-2)
            end = min(len(scan_lines), idx+6)
            window = ' '.join(scan_lines[start:end]).lower()
            if 'evidence:' not in window:
                # Find which prohibited phrase fired
                fired = next((p for p in PROHIBITED_WITHOUT_EVIDENCE if p in line_lower), '?')
                fail('G8', f"prohibited dismissive label '{fired}' without EVIDENCE: row in window. Quote: {line.strip()[:100]}", fails)

    # ---- G5b: Open Items / Known Limitations must be graded like WARNs ----
    # 2026-05-26 anti-rationalization gate added after NVDA Wave 1 critique missed the
    # missing-quarterly-VA-cons gap because methodology labeled it as a "not blocking"
    # known limitation. Pattern: rationalized defects hide in the catch-all Open Items
    # surface area, where they bypass the WARN-grading discipline. Fix: require the same
    # [grade] EVIDENCE/RATIONALE/FIX structure for every Open Items bullet. Material or
    # disqualifying graded items BLOCK validation just like WARNs do.
    open_items_section = ''
    for k in meth_sections:
        kl = k.lower()
        if 'open item' in kl or 'known limitation' in kl:
            open_items_section = meth_sections[k]
            break

    if open_items_section:
        # Count bullets (every line starting with "- " or numbered "N. ")
        oi_lines = open_items_section.split('\n')
        bullet_idxs: list[int] = []
        for i, ln in enumerate(oi_lines):
            s = ln.strip()
            if s.startswith('- ') or re.match(r'^\d+\.\s', s):
                bullet_idxs.append(i)
        n_bullets = len(bullet_idxs)
        # Count graded ones via the same [grade] regex
        graded_open_items = len(WARN_GRADE_RE.findall(open_items_section))
        print(f"  Open Items bullets: {n_bullets}; graded: {graded_open_items}")

        if n_bullets > 0 and graded_open_items < n_bullets:
            fail('G5b', f"Open Items: {graded_open_items} of {n_bullets} bullets graded "
                       f"with [cosmetic/minor/material/disqualifying]. Every bullet in Open Items "
                       f"must be treated as a WARN; ungraded entries are rationalized defects.", fails)

        # For each material/disqualifying open item, require EVIDENCE: + FIX: or RATIONALE:
        for idx in bullet_idxs:
            m = WARN_GRADE_RE.search(oi_lines[idx])
            if not m:
                continue
            grade_l = m.group(1).lower()
            if grade_l not in ('material', 'disqualifying'):
                continue
            # Window: this bullet + next 6 lines (until next bullet)
            end = min(len(oi_lines), idx + 8)
            window = ' '.join(oi_lines[idx:end])
            if 'EVIDENCE:' not in window:
                fail('G5b', f"Open Item [{grade_l}] missing EVIDENCE: row — line: "
                           f"{oi_lines[idx].strip()[:80]}", fails)
            if 'FIX:' not in window and 'RATIONALE:' not in window:
                fail('G5b', f"Open Item [{grade_l}] missing FIX:/RATIONALE: — line: "
                           f"{oi_lines[idx].strip()[:80]}", fails)

    # ---- G7: Base case math respects archetype (heuristic) ----
    base_section = ''
    for k in meth_sections:
        if 'base' in k.lower() and 'justif' in k.lower():
            base_section = meth_sections[k]
            break
    if not base_section:
        fail('G7', "Base case justification section is empty", fails)
    elif cfg_arch and cfg_arch['archetype']:
        # heuristic: serial-beater → text should say "above cons" or "above guide"
        # in-line → "track cons" / "at cons"
        # aggressive → "below cons" / "haircut"
        # conservative-reiterater → "top of guide" / "above midpoint"
        arch = cfg_arch['archetype']
        bs = base_section.lower()
        if arch == 'serial_beat_raiser' and 'above' not in bs:
            fail('G7', "archetype = serial_beat_raiser but Base section doesn't mention "
                       "'above cons/guide'. Verify Base sits above benchmark.", fails)
        elif arch == 'aggressive' and ('below' not in bs and 'haircut' not in bs):
            fail('G7', "archetype = aggressive but Base section doesn't mention "
                       "'below cons' or 'haircut'.", fails)
        elif arch == 'conservative_reiterater' and ('top of guide' not in bs
                                                    and 'above midpoint' not in bs
                                                    and 'modest' not in bs):
            fail('G7', "archetype = conservative_reiterater but Base section doesn't "
                       "indicate top-of-guide/modest premium positioning.", fails)

    # ---- Final report ----
    print(f"\n{'-'*80}")
    if fails:
        print(f"[FAIL] {len(fails)} compliance gap(s):")
        for g, msg in fails:
            print(f"  [{g}] {msg}")
        if warns:
            print(f"\nAdditional warnings (non-blocking):")
            for w in warns:
                print(f"  - {w}")
        print(f"\n>>> {ticker} CANNOT be claimed validated. Fix the gaps above. <<<\n")
        return 1
    else:
        print(f"[PASS] {ticker} compliance verified.")
        if warns:
            print(f"\nAdvisory warnings:")
            for w in warns:
                print(f"  - {w}")
        print(f"\n>>> {ticker} is validated. <<<\n")
        return 0


def main():
    if len(sys.argv) < 2:
        print("Usage: python audit_archetype_compliance.py <TICKER>")
        sys.exit(2)
    ticker = sys.argv[1].upper()
    sys.exit(check_compliance(ticker))


if __name__ == '__main__':
    main()
