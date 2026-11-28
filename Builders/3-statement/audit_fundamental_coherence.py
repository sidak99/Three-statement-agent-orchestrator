"""audit_fundamental_coherence.py

Tests INTERNAL FUNDAMENTAL COHERENCE of the forecast vs consensus by pattern, not
mechanical threshold. A professional investor scrutinizing the model would ask:

  - "Your revenue tracks cons but EBITDA is +18% over. Where's the operating leverage
    coming from? Mix? SG&A?  One-time? You need a fundamental driver."
  - "EBITDA above cons but NI below — what's your tax/interest assumption that breaks
    the normal flow-through?"
  - "EBITDA above cons but FCF below — what's your WC/capex story?"
  - "NI above cons but EPS below — share count assumption?"
  - "Every single line is bull-direction vs cons — that's a forecasting thumb."

This script SURFACES these patterns from the va_consensus_delta output and emits
challenges with quantified deltas. It does NOT pass/fail per se — it flags coherence
patterns for the critique agent (or analyst) to address with fundamental drivers.

The patterns are not arbitrary. Each represents a real forecasting failure mode
that an IC would catch in 30 seconds.

Usage:
    python audit_fundamental_coherence.py <TICKER>

Output: prints natural-language flags + writes <TICKER>_coherence_flags.md alongside
the methodology for the critique package to absorb.
"""
from __future__ import annotations
import sys, importlib
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

BUILDER = Path(__file__).resolve().parent
sys.path.insert(0, str(BUILDER / 'config_examples'))
sys.path.insert(0, str(BUILDER))

if len(sys.argv) < 2:
    print("Usage: python audit_fundamental_coherence.py <TICKER>")
    sys.exit(2)

TICKER = sys.argv[1].upper()
cfg = importlib.import_module(f"{TICKER.lower()}_config").CONFIG
OUT = Path(str(cfg.identity.output_path))

# PRE-IPO skip: this audit tests the forecast-vs-CONSENSUS coherence patterns. A not-yet-public IPO
# has NO consensus (cfg.consensus.values empty) and an explicit Stage-4 waiver — the entire premise
# (compare forecast to VA cons) is N/A. Skip cleanly (exit 0) rather than fail on "no VA delta".
_cons_empty = not (getattr(cfg.consensus, 'values', None) or {})
_stage4_waived = any(str(w.get('stage')) == '4' for w in (getattr(cfg.time_axis, 'stage_waivers', None) or []))
if _cons_empty and _stage4_waived:
    print(f"FUNDAMENTAL COHERENCE: SKIPPED ({TICKER} pre-IPO / Stage-4-waived — no consensus to test forecast coherence against).")
    sys.exit(0)

# Thresholds for pattern detection
REV_AT_CONS_BAND = 0.05            # |Revenue Δ%| ≤ 5% = "at cons"
MARGIN_DIVERGENCE_THRESHOLD = 0.10  # |line Δ%| ≥ 10% = "diverges"
DIRECTION_BIAS_LINES = ['Adj EBIT', 'Adj EBITDA', 'Adj NI', 'FCF']


def load_va_delta_values(ws_m):
    """Pull (line, period, my, cons, delta%) from Model tab cons rows + my forecast rows."""
    # We need to find the cons rows + my forecast rows + the forecast period columns
    # Cons rows in template: r17 (Revenue), r35 (GP), r77 (EBITDA), r98 (EBIT), r130 (NI), r195 (FCF), r221 (EPS)
    # My rows: r10 (rev), r29 (GP), r70 (EBITDA), r91 (EBIT), r249 (NI?), r358 (FCF), maybe r221 mirror EPS
    # We'll re-use audit_va_consensus_delta.py's logic — easier just to parse its output.
    pass


# Approach: invoke audit_va_consensus_delta as subprocess and parse output (already prints all comparisons).
import subprocess, os
env = os.environ.copy()
env['PYTHONIOENCODING'] = 'utf-8'
r = subprocess.run(
    ['python', str(BUILDER / 'audit_va_consensus_delta.py'), TICKER, '--no-recalc'],
    capture_output=True, text=True, cwd=str(BUILDER), env=env, timeout=120,
)
audit_text = (r.stdout or '') + (r.stderr or '')

# Parse lines of the form:
# "Adj EBIT       Q3-2026E     near          164.8        132.8    +19.8% ** FAIL"
import re
LINE_RE = re.compile(
    r'^(Revenue|Gross Profit|Adj EBIT|Adj EBITDA|Adj NI|FCF|EPS Diluted)\s+'
    r'(\S+)\s+'         # period token
    r'(\S+)\s+'         # horizon (near/mid/long)
    r'\s*([\d,\.\-]+)\s+'   # my value
    r'\s*([\d,\.\-]+)\s+'   # cons value
    r'\s*([+\-]?[\d,\.]+)%\s+'   # delta %
    r'(\*+\s*\w+|\w+)\s*$'    # status
)

records = {}  # (line, period) -> (my, cons, delta_pct, status)
for ln in audit_text.split('\n'):
    m = LINE_RE.match(ln.strip())
    if not m:
        continue
    line, period, horizon, my_s, cons_s, delta_s, status = m.groups()
    try:
        my = float(my_s.replace(',', ''))
        cons = float(cons_s.replace(',', ''))
        delta = float(delta_s.replace(',', '')) / 100.0
        records[(line, period)] = (my, cons, delta, horizon, status.strip())
    except ValueError:
        continue

if not records:
    print(f"No VA delta records parsed for {TICKER}. Run audit_va_consensus_delta first.")
    sys.exit(1)

# Find list of periods
periods = sorted(set(p for (_, p) in records.keys()))

flags = []
near_periods = [p for p in periods if any(records.get((l,p),[None,None,None,'',''])[3] == 'near' for l in DIRECTION_BIAS_LINES)]

# ========== PATTERN 1: Revenue ~at cons + margin divergent ==========
# For each period, if |rev delta| ≤ 5% but EBITDA/EBIT delta ≥ 10%, flag.
for period in periods:
    rev_rec = records.get(('Revenue', period))
    if not rev_rec: continue
    rev_my, rev_cons, rev_delta, horizon, _ = rev_rec
    if abs(rev_delta) > REV_AT_CONS_BAND:
        continue  # not "at cons" — divergence here is expected
    for margin_line in ['Adj EBITDA', 'Adj EBIT', 'Gross Profit']:
        m_rec = records.get((margin_line, period))
        if not m_rec: continue
        m_my, m_cons, m_delta, m_horizon, m_status = m_rec
        if abs(m_delta) >= MARGIN_DIVERGENCE_THRESHOLD:
            direction = "+" if m_delta > 0 else "-"
            sev = "*** MATERIAL" if abs(m_delta) >= 0.15 else "* WARN"
            flags.append({
                'pattern': 'rev_at_cons_margin_diverges',
                'period': period,
                'severity': sev,
                'text': (
                    f"[{sev}] {period}: Revenue at cons ({rev_delta*100:+.1f}%) but {margin_line} {direction}{abs(m_delta)*100:.1f}% over cons "
                    f"(my {m_my:.1f} vs cons {m_cons:.1f}, gap {(m_my-m_cons):+.1f}M). "
                    f"** Same revenue, divergent margin — what's the OPERATING LEVERAGE driver? Mix shift? SG&A under-modeled? One-time item?"
                )
            })

# ========== PATTERN 2: EBITDA above cons but NI / EPS below ==========
for period in periods:
    eb_rec = records.get(('Adj EBITDA', period))
    ni_rec = records.get(('Adj NI', period))
    if not eb_rec or not ni_rec: continue
    eb_my, eb_cons, eb_delta, eb_h, _ = eb_rec
    ni_my, ni_cons, ni_delta, ni_h, _ = ni_rec
    if eb_delta > 0.05 and ni_delta < -0.05:
        flags.append({
            'pattern': 'ebitda_above_ni_below',
            'period': period,
            'severity': '** MATERIAL',
            'text': (
                f"[** MATERIAL] {period}: Adj EBITDA +{eb_delta*100:.1f}% over cons but Adj NI {ni_delta*100:+.1f}% UNDER cons. "
                f"** Flow-through break — what TAX / INTEREST / OTHER-EXPENSE assumption explains EBITDA-up-but-NI-down? "
                f"(cons may be assuming favorable tax rate / interest income / non-op gain you're not modeling)."
            )
        })

# ========== PATTERN 3: EBITDA above cons but FCF below ==========
for period in periods:
    eb_rec = records.get(('Adj EBITDA', period))
    fcf_rec = records.get(('FCF', period))
    if not eb_rec or not fcf_rec: continue
    eb_my, eb_cons, eb_delta, _, _ = eb_rec
    fcf_my, fcf_cons, fcf_delta, _, _ = fcf_rec
    if eb_delta > 0.05 and fcf_delta < -0.10:
        flags.append({
            'pattern': 'ebitda_above_fcf_below',
            'period': period,
            'severity': '** MATERIAL',
            'text': (
                f"[** MATERIAL] {period}: Adj EBITDA +{eb_delta*100:.1f}% over cons but FCF {fcf_delta*100:+.1f}% UNDER cons. "
                f"** Cash conversion break — what WORKING CAPITAL / CAPEX assumption explains EBITDA-up-but-FCF-down? "
                f"(my WC use or capex is heavier than cons-implied for this period)."
            )
        })

# ========== PATTERN 4: NI above cons but EPS below (share count) ==========
for period in periods:
    ni_rec = records.get(('Adj NI', period))
    eps_rec = records.get(('EPS Diluted', period))
    if not ni_rec or not eps_rec: continue
    ni_my, ni_cons, ni_delta, _, _ = ni_rec
    eps_my, eps_cons, eps_delta, _, _ = eps_rec
    if ni_delta > 0.05 and eps_delta < -0.05:
        flags.append({
            'pattern': 'ni_above_eps_below',
            'period': period,
            'severity': '* WARN',
            'text': (
                f"[* WARN] {period}: Adj NI +{ni_delta*100:.1f}% over cons but EPS {eps_delta*100:+.1f}% UNDER cons. "
                f"** Share count divergence — cons assumes more aggressive buyback / lower diluted share count than my model. "
                f"(or cons quarterly data quality issue — verify cons quarterly sum vs FY)."
            )
        })

# ========== PATTERN 4b: EPS FAIL decomposition — NI component vs share count component ==========
# For EVERY EPS FAIL/WARN (|delta| ≥ 10%), decompose into NI gap × share count effect.
# This forces the analyst to address WHICH component (NI vs shares) is driving the FAIL.
# If NI ties but EPS diverges → share count issue (likely real defect in model OR cons stub).
# If NI diverges in same direction → NI issue (real Base case difference).
# Critique agent must address each component separately, not lump as "cons data quality".
for period in periods:
    eps_rec = records.get(('EPS Diluted', period))
    ni_rec = records.get(('Adj NI', period))
    if not eps_rec or not ni_rec: continue
    eps_my, eps_cons, eps_delta, _, _ = eps_rec
    ni_my, ni_cons, ni_delta, _, _ = ni_rec
    if abs(eps_delta) >= 0.10:
        # Decompose: implied share counts
        try:
            my_shr = ni_my / eps_my if eps_my != 0 else None
            cons_shr = ni_cons / eps_cons if eps_cons != 0 else None
        except (ZeroDivisionError, TypeError):
            my_shr = cons_shr = None
        if my_shr is None or cons_shr is None or my_shr <= 0 or cons_shr <= 0:
            decomp = "(could not decompose: NI or EPS missing)"
        else:
            shr_gap_pct = (my_shr - cons_shr) / cons_shr * 100
            # NI component: how much of EPS gap comes from NI
            # EPS gap = (NI_my / shr_my) / (NI_cons / shr_cons) - 1 = (NI_my * shr_cons) / (NI_cons * shr_my) - 1
            ni_component = ni_delta * 100  # the NI gap %
            shr_component = -shr_gap_pct  # if my shares > cons → my EPS is lower; opposite sign
            decomp = (
                f"NI gap {ni_component:+.1f}% | implied shares my {my_shr:.0f}M vs cons {cons_shr:.0f}M (gap {shr_gap_pct:+.1f}%) | "
                f"share-component contribution to EPS gap ~= {shr_component:+.1f}%"
            )
        sev = "** MATERIAL" if abs(eps_delta) >= 0.20 else "* WARN"
        flags.append({
            'pattern': 'eps_decomposition',
            'period': period,
            'severity': sev,
            'text': (
                f"[{sev}] {period}: EPS gap {eps_delta*100:+.1f}% — DECOMPOSE: {decomp}. "
                f"** Address EACH component separately. If cons-implied shares are non-physical (e.g., 605M for ~318M co), "
                f"flag THAT specific quarter as cons data quality. Otherwise it's a real share-count defect — verify against filing."
            )
        })

# ========== PATTERN 5: Direction-of-error systematic bias ==========
# For each non-revenue line, check if ALL near-term periods are same sign.
bias_check = {}
for line in DIRECTION_BIAS_LINES:
    near_recs = [(p, records.get((line, p))) for p in periods if records.get((line, p)) and records[(line, p)][3] == 'near']
    if len(near_recs) < 3: continue
    signs = [(1 if r[1][2] > 0 else (-1 if r[1][2] < 0 else 0)) for r in near_recs if r[1] is not None]
    deltas = [r[1][2] for r in near_recs if r[1] is not None]
    if len(set(signs)) == 1 and signs[0] != 0:
        direction = "+ve" if signs[0] > 0 else "-ve"
        avg = sum(deltas) / len(deltas)
        bias_check[line] = (direction, avg, len(signs))

if len(bias_check) >= 3:  # If 3+ lines all biased same direction
    all_dirs = [b[0] for b in bias_check.values()]
    if len(set(all_dirs)) == 1:
        dir_word = all_dirs[0]
        avg_avg = sum(b[1] for b in bias_check.values()) / len(bias_check)
        flags.append({
            'pattern': 'systematic_direction_bias',
            'period': 'ALL near-term',
            'severity': '** MATERIAL',
            'text': (
                f"[** MATERIAL] SYSTEMATIC DIRECTION-OF-ERROR BIAS: {len(bias_check)} lines ({', '.join(bias_check.keys())}) "
                f"ALL {dir_word} vs cons across {min(b[2] for b in bias_check.values())}+ near-term periods (avg {avg_avg*100:+.1f}%). "
                f"** Even archetype-aligned, when EVERY line bull-leans, the model has a directional thumb. "
                f"Test this in Bear case — if every line is positive, the upside scenario may already be the Base."
            )
        })

# ========== PATTERN 5b: D&A divergence (EBITDA-EBIT gap inconsistent vs cons) ==========
# Sid's discipline catch 2026-05-20 PUIG: if Revenue ~at cons AND EBIT ~at cons BUT EBITDA
# materially diverges from cons → the gap is D&A (EBITDA - EBIT = D&A). Forces analyst to
# verify D&A% assumption against cons-implied D&A magnitude.
# Sometimes the inverse pattern occurs (EBITDA in-line but EBIT off) — both flagged.
for period in periods:
    rev_rec = records.get(('Revenue', period))
    ebit_rec = records.get(('Adj EBIT', period))
    eb_rec = records.get(('Adj EBITDA', period))
    if not rev_rec or not ebit_rec or not eb_rec: continue
    rev_my, rev_cons, rev_delta, _, _ = rev_rec
    ebit_my, ebit_cons, ebit_delta, _, _ = ebit_rec
    eb_my, eb_cons, eb_delta, _, _ = eb_rec
    # Pattern fires when EBIT/EBITDA divergence sign or magnitude differs materially
    # AND revenue is at cons (so revenue isn't explaining the EBITDA-EBIT gap)
    if abs(rev_delta) <= 0.05:
        # Compute D&A implied: D&A = EBITDA - EBIT
        my_da = eb_my - ebit_my
        cons_da = eb_cons - ebit_cons
        if abs(cons_da) > 0.01 and abs(my_da - cons_da) > abs(cons_da) * 0.20:
            # >20% gap in D&A magnitude, with revenue at cons
            da_pct_my = my_da / rev_my * 100 if rev_my != 0 else 0
            da_pct_cons = cons_da / rev_cons * 100 if rev_cons != 0 else 0
            gap_pct = (my_da - cons_da) / cons_da * 100 if cons_da != 0 else 0
            sev = "** MATERIAL" if abs(gap_pct) > 50 else "* WARN"
            flags.append({
                'pattern': 'da_divergence',
                'period': period,
                'severity': sev,
                'text': (
                    f"[{sev}] {period}: Revenue at cons ({rev_delta*100:+.1f}%) + EBIT {ebit_delta*100:+.1f}% but EBITDA {eb_delta*100:+.1f}%. "
                    f"Implied D&A: mine ${my_da:.0f}M ({da_pct_my:.1f}% rev) vs cons ${cons_da:.0f}M ({da_pct_cons:.1f}% rev), gap {gap_pct:+.0f}%. "
                    f"** D&A line is mis-anchored. Verify your `da_pct_of_rev` against Q1 actual model r298 / rev — and against cons-implied magnitude."
                )
            })

# ========== PATTERN 5c: GM vs SG&A leverage decomposition ==========
# Sid 2026-05-20: when EBITDA over cons + Rev at cons, decompose the gap into:
#   - GP gap = (my GP - cons GP) = GM-driven contribution
#   - SG&A gap = EBIT gap - GP gap (= SG&A-leverage contribution implied)
# Forces analyst to identify WHICH lever (GM or SG&A) is driving the over-cons margin.
for period in periods:
    rev_rec = records.get(('Revenue', period))
    gp_rec = records.get(('Gross Profit', period))
    eb_rec = records.get(('Adj EBITDA', period))
    ebit_rec = records.get(('Adj EBIT', period))
    if not rev_rec or not gp_rec or not eb_rec or not ebit_rec: continue
    rev_my, rev_cons, rev_delta, _, _ = rev_rec
    gp_my, gp_cons, gp_delta, _, _ = gp_rec
    eb_my, eb_cons, eb_delta, _, _ = eb_rec
    ebit_my, ebit_cons, ebit_delta, _, _ = ebit_rec
    # Fire when EBITDA materially over cons AND rev at cons
    if abs(rev_delta) <= 0.05 and eb_delta >= 0.10:
        gp_gap = gp_my - gp_cons         # GM-driven $ contribution to gap
        ebit_gap = ebit_my - ebit_cons   # total EBIT-line $ gap
        sga_implied_gap = ebit_gap - gp_gap   # SG&A-leverage $ contribution (negative = my SG&A lower)
        sev = "** MATERIAL" if eb_delta >= 0.15 else "* WARN"
        flags.append({
            'pattern': 'gm_sga_decomposition',
            'period': period,
            'severity': sev,
            'text': (
                f"[{sev}] {period}: EBITDA +{eb_delta*100:.1f}% with Rev at cons — DECOMPOSE: "
                f"GP gap ${gp_gap:+.0f}M ({(gp_gap/abs(ebit_gap)*100 if ebit_gap else 0):.0f}% of EBIT gap) "
                f"+ SG&A-leverage gap ${-sga_implied_gap:+.0f}M (my SG&A {'lower' if sga_implied_gap < 0 else 'higher'} than cons-implied). "
                f"** Identify WHICH lever (GM bps × scale OR SG&A bps × scale) drives the margin gap. Cite mgmt or transcript for the dominant lever."
            )
        })

# ========== PATTERN 5d: Margin direction vs revenue direction (op leverage sanity) ==========
# If revenue is BELOW cons but margin expanding ABOVE cons → operating leverage going wrong direction.
# Operating leverage works only when revenue scales UP; expanding margins on a smaller revenue base
# implies cost-out actions that should be specifically documented (restructuring, lay-offs, programs).
for period in periods:
    rev_rec = records.get(('Revenue', period))
    eb_rec = records.get(('Adj EBITDA', period))
    if not rev_rec or not eb_rec: continue
    rev_my, rev_cons, rev_delta, _, _ = rev_rec
    eb_my, eb_cons, eb_delta, _, _ = eb_rec
    # Rev UNDER cons (negative delta) but EBITDA OVER cons (positive delta) — wrong-direction leverage
    if rev_delta < -0.02 and eb_delta > 0.10:
        # Compute implied margin
        my_mgn = eb_my / rev_my * 100 if rev_my != 0 else 0
        cons_mgn = eb_cons / rev_cons * 100 if rev_cons != 0 else 0
        mgn_gap = my_mgn - cons_mgn
        sev = "** MATERIAL" if eb_delta >= 0.15 else "* WARN"
        flags.append({
            'pattern': 'op_leverage_wrong_direction',
            'period': period,
            'severity': sev,
            'text': (
                f"[{sev}] {period}: Revenue {rev_delta*100:+.1f}% UNDER cons but EBITDA {eb_delta*100:+.1f}% OVER cons. "
                f"** Operating leverage going wrong direction. My EBITDA margin {my_mgn:.1f}% vs cons-implied {cons_mgn:.1f}% (+{mgn_gap:.0f}bps). "
                f"Operating leverage works on RISING revenue; expanding margins on smaller revenue base = needs explicit cost-out action (restructuring, headcount, programs). "
                f"What's the named mechanism? Without it, this is phantom leverage."
            )
        })

# ========== PATTERN 5e: Interest expense vs avg_debt × rate ==========
# Catches schedule mis-wiring: reported interest should equal avg_debt × debt_rate within ±10%.
# Requires access to BS LT debt + interest line + rate config. Best-effort heuristic from audit data.
# (For tickers without debt or where data isn't in VA delta output, skips silently.)
# This pattern fires when we can detect interest expense disconnect from debt magnitude.
# Currently relies on EBITDA-EBIT vs NI to infer interest; full mechanical check would require
# direct r243 + r280 inspection — deferred to a follow-up pass.

# ========== PATTERN 5f: CFS roll-up integrity ==========
# If EBITDA above cons + FCF below cons (already pattern 3) OR EBITDA at cons + FCF diverges,
# flag potential CFS roll-up issue. Already partially covered by pattern 3 — extend to catch the
# inverse case where FCF wildly diverges from NI + D&A baseline (suggesting WC or working
# capital model is broken).
for period in periods:
    ni_rec = records.get(('Adj NI', period))
    fcf_rec = records.get(('FCF', period))
    eb_rec = records.get(('Adj EBITDA', period))
    if not ni_rec or not fcf_rec or not eb_rec: continue
    ni_my, ni_cons, ni_delta, _, _ = ni_rec
    fcf_my, fcf_cons, fcf_delta, _, _ = fcf_rec
    eb_my, eb_cons, eb_delta, _, _ = eb_rec
    # If FCF deviates from NI in SAME-direction-different-magnitude > 25%, flag
    # (cons may model very different WC/capex than mine)
    if abs(ni_delta) > 0.01 and abs(fcf_delta - ni_delta) > 0.25 and abs(fcf_delta) > 0.10:
        sev = "* WARN"
        flags.append({
            'pattern': 'cfs_rollup_check',
            'period': period,
            'severity': sev,
            'text': (
                f"[{sev}] {period}: NI gap {ni_delta*100:+.1f}% but FCF gap {fcf_delta*100:+.1f}% — diverge by {abs(fcf_delta-ni_delta)*100:.0f}pp. "
                f"** CFS roll-up check: verify NI {ni_my:.0f} + D&A + SBC + dWC - capex = FCF {fcf_my:.0f}. "
                f"If WC/capex magnitude differs materially from cons, document the working-capital or investment thesis."
            )
        })

# ========== PATTERN 6: Quarterly cons sum ≠ FY cons (data quality) ==========
# Find the FY+1 forecast year (typically labeled FY26 / 2026 etc.)
fy_periods = [p for p in periods if 'FY' in p or any(p.endswith(yy) for yy in ['2026', '2027', '2028', '2029', '2030', '2031'])]
quarterly_periods = [p for p in periods if p.startswith('Q') and '-2026' in p]
if quarterly_periods and any('FY2026' in p for p in periods):
    fy_period = next(p for p in periods if 'FY2026' in p)
    for line in ['EPS Diluted', 'Adj NI', 'FCF']:
        qtrly_cons = []
        for qp in quarterly_periods:
            r = records.get((line, qp))
            if r: qtrly_cons.append(r[1])
        fy_rec = records.get((line, fy_period))
        if not fy_rec or len(qtrly_cons) < 2: continue
        qtrly_sum = sum(qtrly_cons)
        # Need Q1 actual baseline — approximate from my model's FY mid (or skip if not deducible)
        # Detect if quarterly sum exceeds FY by >15% — that's the data-quality signature
        if qtrly_sum > fy_rec[1] * 1.15 and abs(fy_rec[1] - sum(qtrly_cons)) > fy_rec[1] * 0.15:
            flags.append({
                'pattern': 'cons_qtrly_sum_vs_fy_mismatch',
                'period': f'FY26 vs Q2/Q3/Q4 26',
                'severity': '* WARN',
                'text': (
                    f"[* WARN] CONS DATA QUALITY ({line}): quarterly cons Q2+Q3+Q4 sum = {qtrly_sum:.2f} but FY26 cons = {fy_rec[1]:.2f} ({((qtrly_sum/fy_rec[1])-1)*100:+.0f}%). "
                    f"** Implies at least one quarterly cons point is a broker FY-stub mistagged. "
                    f"REBUILD cons Q4 = FY - Q1 actual - Q2 cons - Q3 cons and re-grade your FAILs against the rebuilt cons, not the raw stub."
                )
            })

# ========== Output ==========
print("=" * 100)
print(f"FUNDAMENTAL COHERENCE AUDIT — {TICKER}")
print("=" * 100)

if not flags:
    print("\n[PASS] No coherence patterns flagged. Forecast lines move coherently vs cons.")
    print("(Note: this is necessary but not sufficient — substance critique still required.)")
    out_text = "(no coherence patterns flagged at audit time)"
else:
    print(f"\n{len(flags)} coherence flags surfaced. Each requires a FUNDAMENTAL DRIVER in methodology — not just 'archetype-aligned'.\n")
    by_pattern = {}
    for f in flags:
        by_pattern.setdefault(f['pattern'], []).append(f)
    for pattern, items in by_pattern.items():
        print(f"\n--- Pattern: {pattern.upper().replace('_', ' ')} ({len(items)} hits) ---")
        for f in items:
            print(f"  {f['text']}")

# Write to file alongside methodology for critique package
flags_path = OUT.parent / f'{TICKER}_coherence_flags.md'
header = f"# Fundamental coherence flags — {TICKER}\n\nGenerated by audit_fundamental_coherence.py\n\n"
if not flags:
    body = "## PASS: No coherence patterns flagged at audit time.\n\n_Note: necessary but not sufficient — substance critique still required._\n"
else:
    body_lines = [f"## {len(flags)} coherence pattern(s) require fundamental drivers\n"]
    for f in flags:
        body_lines.append(f"- **{f['pattern']}** [{f['severity']}] {f['period']}")
        body_lines.append(f"  - {f['text']}")
    body = '\n'.join(body_lines)
flags_path.write_text(header + body, encoding='utf-8')
print(f"\nFlags saved to: {flags_path}")

if flags:
    sys.exit(0)  # WARN-only, no FAIL — let critique agent make the substance call
sys.exit(0)
