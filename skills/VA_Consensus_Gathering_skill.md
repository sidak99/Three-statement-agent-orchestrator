# Visible Alpha Consensus Gathering Skill — 3-Statement Model context

Companion to `Alt-Data\Earnings-grid\earnings-grid-va-instructions.md`. That skill is for **single-quarter earnings tracker** workbooks (focal Q + Q+1 + FY); this one is for **multi-year 3-statement Model tabs** that need a forward consensus curve spanning Q + FY through FY+5 or longer.

Read the earnings-grid skill first for the login flow, Playwright recovery, Custom Consensus mechanics, and VA page anatomy. This doc only covers what is **different** in the 3-statement-model context.

---

## When to use this skill

You're populating `Consensus` rows (and adjacent `Firm vs consensus (%)` formula rows) in the Model tab of a 3-statement forecast workbook. Typical structure:

| Section | Consensus row | Diff row |
|---|---|---|
| Revenue (r10) | r17 | r18 |
| Gross profit (r29) | r35 | r36 |
| Adj EBITDA (r70) | r77 | r78 |
| Adj EBIT (r91) | r98 | r99 |
| Adj NI (r125) | r130 | r131 |

The Consensus row gets populated for **every period column** the workbook tracks consensus for — quarterly K..BB + annual BG..BR. The diff row is already wired with `=IFERROR(K10/K17-1,0)`-style formulas; just filling the consensus row makes the diff render.

---

## Time horizon for the consensus pull

VA's coverage degrades sharply with how far out you look:

| Period | Quarterly cons | FY cons |
|---|---|---|
| Focal FY (e.g. FY26) | Yes — `Qe-MarE`, `Qe-JunE`, `Qe-SepE`, `Qe-DecE` after FY-column expansion | Yes |
| Focal FY+1 (FY27) | Usually yes — same expansion works | Yes |
| Focal FY+2 (FY28) | Rarely — only highly-covered names; if absent, skip | Often yes |
| Focal FY+3 to FY+5 | Quarterly: no | Sometimes — check the right-most VA columns |
| Beyond | Neither | Neither — leave Model tab cells blank |

**Practical rule for MNDY-style trackers (FY26 forecast through FY31):**

1. Pull Q2 26 through Q4 27 quarterly. That's 7 quarterly cons cells per metric.
2. Pull FY26 through FY28 annual reliably. FY29–FY31 are stretch; pull what's there.
3. Anything VA doesn't cover → cell stays `None`. Do NOT back-derive from the prior period × a growth rate; that's a model assumption, not a consensus.

---

## Where to read each metric (VA page → Model row)

The earnings-grid skill catalogs VA pages and the right row labels. For 3-statement Model trackers, the consolidated mapping you'll repeatedly use:

| Model row | Metric | VA page | VA row label |
|---|---|---|---|
| r17 | Consensus revenue | `/mex/<T>/SCH/KV` | `Revenue - Operating` |
| r35 | Consensus gross profit | `/mex/<T>/NMV/IS` | `Gross profit/(loss) - Operating` |
| r77 | Consensus Adj EBITDA | `/mex/<T>/NMV/EBITDA` | `EBITDA - Operating` |
| r98 | Consensus Adj EBIT | `/mex/<T>/NMV/IS` | `Operating profit/(loss) - Operating` |
| r130 | Consensus Adj NI | `/mex/<T>/SCH/KV` | `Net income - Operating` |
| (no row yet — capture in dict) | Consensus EPS | `/mex/<T>/SCH/KV` | `EPS - Operating` |
| (no row yet — capture in dict) | Consensus FCF | `/mex/<T>/SCH/KV` | `Free cash flow - Operating` |

**Always pull all three of GP, Op Income, EBITDA from a single NMV/IS scrape** when possible — saves three round-trips and guarantees they're consistent broker-set.

If NMV/IS is sparse for a particular ticker, the earnings-grid skill's fallback hierarchy applies: SCH/KV → NMV/REC → leave `None`.

---

## Multi-year time series — FY column expansion in a loop

For a 3-statement tracker you need quarterly + FY for **multiple** FYs. The `#fy<YYYY>` expand-icon click is per-schedule and per-FY:

```js
// Expand both FY26 and FY27 quarterly columns on the same schedule (e.g. KV).
document.querySelector('#fy2026').click();
document.querySelector('#fy2027').click();
```

After both clicks, a single table-scrape returns 4 Q-26 cols + FY-26 + 4 Q-27 cols + FY-27 in one shot. You must repeat the expansions on every schedule you visit (KV, NMV/IS, NMV/EBITDA — none of them inherit).

VA usually shows FY+2 (FY28E for a 2026 vantage point) collapsed. Click `#fy2028` if it exists. FY29+ is usually annual-only; no expand icon, just read the column directly.

---

## Custom Consensus snapshot date

Same mechanics as the earnings-grid skill (Steps 2–3 of "Pulling pre-print consensus from VA"). For 3-statement work you typically want consensus **as of today** (or yesterday if the workbook was prepared post-print of the most recent reported quarter). Set Custom Calendar Date = `last_report_date - 1` if the post-print VA Actuals overwrite is interfering.

Once applied, the Custom Consensus state persists across schedules within a ticker — so set it once on KV, then navigate to NMV/IS and NMV/EBITDA without re-applying.

---

## Encoding consensus into the build script

Standard pattern: a Python dict keyed `(metric_key, period_key) → value`. The build script iterates this and writes into the Model tab.

```python
# Period keys: quarterly cols use Excel col letter (e.g. 'AF' = Q2 2026);
#              annual cols use 'BM'..'BR' (FY2026E .. FY2031E).
VA_CONSENSUS_MNDY = {
    ('revenue',     'AF'): 305.2,   # Q2 2026 cons
    ('revenue',     'AG'): 326.5,   # Q3 2026 cons
    ('revenue',     'AH'): 351.8,   # Q4 2026 cons
    ('revenue',     'AI'): 360.1,   # Q1 2027 cons
    # ... quarterly through Q4 2027 ('AL')
    ('revenue',     'BM'): 1322.4,  # FY2026E cons
    ('revenue',     'BN'): 1612.8,  # FY2027E cons
    ('revenue',     'BO'): 1925.0,  # FY2028E cons (if VA carries it)
    # ... annual through FY2031E ('BR') as available

    ('gross_profit', 'AF'): 273.6,
    # ... and so on for adj_ebitda / adj_ebit / adj_ni / eps / fcf
}

# Source + as-of stamp — written as a comment on every populated consensus cell
VA_CONSENSUS_METADATA = {
    'source': 'Visible Alpha',
    'snapshot_date': '2026-05-14',
    'schedule_pulled': ['SCH/KV', 'NMV/IS', 'NMV/EBITDA'],
    'custom_consensus_date': None,  # or 'YYYY-MM-DD' if Custom Consensus was used
}
```

The build's writer step iterates `VA_CONSENSUS_MNDY` and places each value into the right `Model!{period_col}{row}` cell, with cell color GREEN (cross-tab convention treats Consensus as a "linked external" value — Pass 3 of step 6e auto-recolors).

**Never** parse VA numbers into code comments. They must go into the dict so the audit step's "empty consensus column" check fires correctly. See the earnings-grid skill's "Build-time sanity check" section — same rule.

---

## Guidance handling — separate from consensus

VA does **not** carry company guidance. Guidance comes from:

1. **MNDY IR site press releases** — `monday.com/investor-relations/`. The Q+1 quarterly guide and FY guide are in every quarter's press release Outlook section.
2. **8-K / 6-K SEC filings** for the press release text.
3. **Earnings call transcripts** for nuance not in the press release.

Encode guidance as **low / high pairs** (or sometimes "at least X" → encode `low = high = X`). Build dict pattern:

```python
MNDY_GUIDANCE = {
    # Guide as it stood at the time of each print. Keyed by (metric, period, side).
    # 'side' is 'low' or 'high'; some companies guide a point not a range — set low = high.
    ('revenue', 'AF', 'low'):  301,    # Q2 2026 guide low ($M)
    ('revenue', 'AF', 'high'): 304,    # Q2 2026 guide high
    ('revenue', 'BM', 'low'):  1280,   # FY2026 guide low
    ('revenue', 'BM', 'high'): 1300,   # FY2026 guide high
    ('adj_op_income', 'BM', 'low'):  113,
    ('adj_op_income', 'BM', 'high'): 118,
    ('adj_fcf',       'BM', 'low'):  300,
    ('adj_fcf',       'BM', 'high'): 308,
}
```

**Mapping to Model tab rows:**

| Metric | Low row | High row |
|---|---|---|
| Revenue | r20 | r21 |
| Adj op income | r82 | r83 |
| Adj NI | r132 — MNDY does NOT guide NI; leave empty |
| Adj FCF | r194 (midpoint; range in cell comment for now) |

For historical guide-vs-actual backfill: pull the guide ranges that were in effect at each of the last 4 quarterly prints. Encode using the **same dict** with period keys for each historical quarter. The convention from earnings-grid `feedback_initial_vs_updated_guide.md` doesn't apply directly here — for a 3-statement Model tab, we record the **most recent guide** as it was issued for each future period. We do not duplicate Initial vs Updated.

---

## Color / formatting conventions

Consensus and Guidance values inherit the Model tab's semantic coloring via step 6e Pass 3:
- Cells in rows labelled `Consensus` / `vs cons` → GREEN (`#008000`)
- Cells in rows labelled `Guidance` → ORANGE (`#FFC000`)

You don't need to manually color these. Just populate values. The post-processing pass scans col A for the label keywords.

Number formats follow Model tab conventions: `#,##0.0;(#,##0.0)` for $-flow rows, `0.0%` for margin / growth rows.

---

## Audit checks specific to consensus pulls

After populating, run:

```powershell
python "C:\Users\SidSingh\Alt-Data\Finance\<TICKER>\Models\audit_errors.py"
python "C:\Users\SidSingh\Alt-Data\Finance\<TICKER>\Models\audit_formatting.py"
```

Both should return 0 issues. The diff rows (r18, r36, r78, r99, r131) will now resolve to real percentages instead of 0 for periods where consensus is populated.

Manual sanity checks:

| Check | Expected |
|---|---|
| FY26 Consensus revenue is between Guide low and Guide high | Yes (analyst average sits inside mgmt-issued range) |
| Quarterly consensus sums approximately equal the FY consensus | Within 1–3% typically; larger gap indicates VA's FY cons covers different broker set than its Qs |
| Consensus EBIT margin (r100) matches FY26 consensus EBIT / Revenue | Should be within rounding |
| `Firm vs consensus (%)` for FY26 revenue | Typically within ±5% if your forecast is reasonable |

---

## Common misses to avoid

1. **Forgetting to expand all FY columns.** A single `#fy2026` click only exposes FY26's quarters. If you also need FY27 quarterly cons, click `#fy2027` too — they're independent toggles.
2. **Reading from `app.visiblealpha.com` instead of `insights.visiblealpha.com`.** See earnings-grid skill's recovery section.
3. **Pulling EBITDA from KV when it should come from NMV/EBITDA.** KV's EBITDA row exists for some tickers but not all; NMV/EBITDA's `EBITDA - Operating` row is the canonical place.
4. **Leaving FY28+ cells as `None` without a comment.** Future-you won't know whether the cell is empty because VA didn't carry it or because you forgot. Add a stamp comment like `# FY28: not in VA coverage as of 2026-05-14`.
5. **Mixing GAAP and Adj EBIT consensus.** VA's `Operating profit/(loss) - Operating` is the adjusted (non-GAAP) op income. The Model tab Adj EBIT row (r91) is also non-GAAP — these match. Do not pull GAAP op income for the r98 consensus cell.

---

## Reference incident — initial MNDY 3-statement build (2026-05-14)

First pass on populating the Model tab consensus + guidance rows for MNDY. Captures:
- Q2 26–Q4 27 quarterly consensus from KV + NMV/IS + NMV/EBITDA
- FY26–FY28 annual consensus (FY29-31 not in VA coverage)
- Q2 26 + FY26 guidance from MNDY Q1 26 press release
- 4-quarter historical guide backfill (Q2 25 → Q1 26 guides)

Workbook: `C:\Users\SidSingh\Alt-Data\Finance\MNDY\Models\MNDY_Model_May_26.xlsx`.
Build script: `build_mndy_model.py` — search for `VA_CONSENSUS_MNDY` and `MNDY_GUIDANCE` dicts.
