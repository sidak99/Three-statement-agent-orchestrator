# `<TICKER>` Methodology Brief

**Last reviewed**: `YYYY-MM-DD`  (must be ≤90 days for compliance pass)
**Author**: Claude / Sid
**Workbook**: `Finance/<TICKER>/Models/<TICKER>_Model_<MMM_YY>.xlsx`

This file is GATED by `audit_archetype_compliance.py`. Every section below MUST be
present, non-empty, and contain real content (not stub text). Compliance gate fails
otherwise.

---

## Archetype

Classification: **one of** [serial_beat_raiser / in_line / conservative_reiterater / aggressive / mixed]

**Rationale**: 1-2 paragraphs on what makes this ticker fit the archetype. Cite the track record table below as evidence.

If `mixed` (different per dimension): specify per-axis.
  - Revenue archetype: ...
  - Margin archetype: ...

---

## Track record table

Pull last 4-5 quarterly prints + FY actuals. See `[[feedback-guidance-track-record]]`.

### FY-1 cycle (most recent completed FY)

| Print | Date | Initial FY guide (rev / GM / EBITDA) | Revised | Final actual | Beat vs initial |
|---|---|---|---|---|---|
| Initial (FY-2 Q4) | YYYY-MM-DD | ... | n/a | n/a | n/a |
| Q1 +1q | YYYY-MM-DD | (raise / hold / cut) | ... | n/a | n/a |
| Q2 +2q | YYYY-MM-DD | ... | ... | n/a | n/a |
| Q3 +3q | YYYY-MM-DD | ... | ... | n/a | n/a |
| **Final FY-1 actual** | YYYY-MM-DD | n/a | n/a | ... | **+Xbps rev / +Ybps GM / +Zbps EBITDA** |

### FY-2 cycle (one cycle prior — sanity check on archetype stability)

(same structure)

### 2-year average beat

| Metric | FY-2 beat | FY-1 beat | 2yr avg |
|---|---|---|---|
| Revenue (CC growth) | +Xbps | +Xbps | **+Xbps** |
| Gross margin | +Ybps | +Ybps | **+Ybps** |
| Adj EBITDA margin | +Zbps | +Zbps | **+Zbps** |
| Adj EPS | +Wbps | +Wbps | **+Wbps** |

---

## Base case justification

For each major P&L + FCF line, document:
- What's mgmt's current guide?
- What's VA cons?
- Where does my Base sit, and why (per archetype + half-the-avg-beat rule)?

| Line | Guide (mid) | Cons | My Base | Position rationale |
|---|---|---|---|---|
| Revenue (CC growth %) | ... | ... | ... | E.g., serial beater → Base = guide + half of avg +590bps beat |
| Gross margin | ... | ... | ... | ... |
| Adj EBITDA margin | ... | ... | ... | ... |
| Adj EPS | ... | ... | ... | ... |
| Adj FCF | ... | ... | ... | ... |

**Cross-check**: per `[[feedback-base-case-consensus-anchor]]`:
- If cons already prices the typical beat (cons > guide × 1+avg_beat/2), Base ≈ cons is appropriate.
- If cons sits AT guide, Base must sit ABOVE cons by ~half the avg beat.

---

## WARN grading

For each audit script run, list EVERY WARN and grade it.

**REQUIRED format (per 2026-05-20 Sid discipline ask):**
```
- [grade] WARN text  (... continuation if needed)
  EVIDENCE: <quantified verification step + data source>     (REQUIRED — no exceptions)
  FIX: <what to do>          (required if material or disqualifying)
  RATIONALE: <why leaving>   (alternative to FIX; required if leaving material+ WARN unresolved)
```

Grades: `[cosmetic]` / `[minor]` / `[material]` / `[disqualifying]`.

**EVIDENCE row is mandatory for every material/disqualifying WARN.** The archetype compliance gate REJECTS dispositions without quantified evidence. Prohibited:
- "Cons data quality" without showing cons math (e.g., "cons Q4 shares 81M = non-physical for 318M co")
- "Archetype-aligned" without half-the-avg-beat calculation
- "Intra-year noise" without annual reconciliation
- "Long-tail staleness" without broker contributor count
- "Cosmetic" without $-impact normalized vs revenue

**For EPS FAILs**: decomposition is required — NI gap %, my-shares vs cons-shares (with cons-shares plausibility check vs actual filing share count). Address each component separately.

Normalize $-amount variance WARNs against revenue. A `$2.6B cumulative |variance|`
WARN on $2.8B-revenue company is **disqualifying**, not informational.

### audit_model_build_wiring.py
- [cosmetic] [WARN][cons-partial] r17 cons populated 9 of 29 fcst cols
- ...

### audit_va_consensus_delta.py
- [material] [WARN] FCF Q2-26 +14.5% vs cons
  FIX: applied amplified seasonal capex
- ...

(Same for all 7 audit scripts run)

---

## Visual inspection

**Sign-off date**: YYYY-MM-DD
**Tabs reviewed**: [list]
**Findings**: (any issues spotted that audits missed; per `[[feedback-visual-inspection-audit-gap]]`)

- Summary tab: ✓ no blank forecast cols
- Model tab: ✓ variance check rows zero
- Build tab: ✓ KPI cohort math ties
- DCF tab: ✓ WACC + terminal value populated
- Scenarios tab: ✓ Bull/Base/Bear $/share computed
- Comps tab (if applicable): ✓ peer multiples populated

---

## Open items / known limitations

(Optional. Anything deferred with explicit rationale.)
