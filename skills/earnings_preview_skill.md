# Earnings Preview (Pre-Print L/S Memo) — Skill

**Trigger**: `/earnings_preview <TICKER> [QUARTER]`, or any request to "build a pre-print earnings preview / long-short memo / what-to-watch into the print" for a ticker about to report.

**Deliverable**: one self-contained HTML file
`Finance/<TICKER>/<QUARTER>/<TICKER>_<QUARTER>_earnings_preview.html`
— a buyside long/short memo Sid reads to decide how to position INTO an upcoming print.

**Canonical reference output**: `Finance/GTLB/1Q27/GTLB_1Q27_earnings_preview.html` (built 2026-06-02) and the original `Finance/GTLB/1Q27/SNOW_1QFY27_key_takeaways.html`. Mirror their structure, prose density, and section order.

This is the **pre-print** complement to `/earnings_summary` (which is the **post-print** recap dashboard). Do not confuse them: this memo is forward-looking, ends before the print, and lands on a position-sizing recommendation.

---

## Operating rules (load these first)

All universal behavioral memories apply. The ones that bite hardest here:

- **[[feedback_base_case_consensus_anchor]]** — the Base scenario = market/consensus expectation. A materially-above-cons Base is an implicit LONG; materially-below is an implicit SHORT. Either requires strong differentiated evidence, not a plausible view.
- **[[feedback_always_truthful]]** + **[[feedback_signoffs_require_actual_inspection]]** — every number traces to a source you actually read (tracker cell, filing, transcript, broker PDF). No placeholders, no fabricated quotes, no relative-time inferences ("recently"); use absolute dates.
- **[[feedback_knowledge_cutoff_vs_current_news]]** — events after the Jan-2026 training cutoff but on/before today are REAL. Check today's date; verify-or-omit anything that could have changed (current price, last guide, latest restructuring).
- **[[feedback_read_transcripts_first]]** — read the last 2–3 call transcripts BEFORE drafting. Generic SaaS framing produces wrong CEO tenure, wrong guidance bars, missed KPIs.
- **[[feedback_source_summary_stick_to_facts]]** — keep source-stated facts and your own L/S view in DISTINCT sections. The view section must be evidence-grounded (current, verifiable), not training recall.
- **Form a real directional view.** This is an L/S memo, not a balanced book report. Land on long / short / neutral / fade with explicit triggers and position sizing — but ground it in the evidence (valuation vs. history, pre-print stock move, consensus position vs. guide, channel checks, archetype beat pattern). Do NOT chase momentum or default to "modest long." Where the easy money is made (e.g., a big pre-print run), say so and flip the skew.

---

## Inputs (gather ALL before drafting)

Resolve `ROOT = Finance/<TICKER>/<QUARTER>/` (e.g. `Finance/GTLB/1Q27/`). If QUARTER omitted, infer the upcoming reporting quarter (the one NOT yet reported) — confirm the report date via WebSearch.

| # | Source | Where | What to pull |
|---|---|---|---|
| 1 | **Report date + timing** | WebSearch `"<TICKER> Q<n> FY<yy> earnings date"` | Date, AMC/BMO, call time. Confirm it's genuinely pre-print. |
| 2 | **Last 2–3 transcripts** | WebFetch Motley Fool / Insider Monkey / Seeking Alpha / company q4cdn PDF | DBNR/NRR trend, guidance philosophy, KPI cohorts, segment/geo color, growth-decel quotes, product/AI narrative, capital allocation, CFO/CEO changes. Quote mgmt verbatim. |
| 3 | **Broker notes** | `ROOT/Broker notes/*.pdf` (Read tool reads PDFs) | Ratings/PTs, bull/base/bear cases + multiples, estimate changes, the analyst debate, model rows. |
| 4 | **Earnings tracker** | `ROOT/<TICKER>_<QUARTER>_earnings_tracker.xlsx` (from `/earnings_grid`) | VA pre-print consensus for Q+1, Q+2, FY: rev, margins, EPS, FCF, KPIs (DBNR, ARR, RPO/cRPO, customers). The guide (initial + any reaffirmation). |
| 5 | **In-house model** | `Finance/<TICKER>/Models/` — `*_methodology.md`, `*_va_delta_check.json`, `*_scenarios_dcf_tie_check.json` | Archetype, DCF/scenario PTs, forecast curves, Base-vs-cons positioning. **Sanity-check in-house PTs** — if the DCF prints far from market on a flagged-aggressive assumption, treat as a long-tail anchor, not the base; anchor scenario PTs on EV/Sales comps instead. |
| 6 | **Channel checks** | `ROOT/AlphaSense*.xlsx` (GenGrid partner panel), `Finance/<TICKER>/cleveland/` (if any) | Partner-reported growth distribution for the reported quarter + next-quarter forecast; renewals/NRR; helping/hindering factors. Match the panel period to the quarter being reported. |
| 7 | **Current stock price + setup** | WebSearch `"<TICKER> stock price <today>"`, `"<TICKER> stock reaction Q<n-1> earnings"` | Today's price; **the price path SINCE THE LAST EARNINGS PRINT** (the print-day reaction direction + magnitude, the trough/peak in between, and the net % since); the move since any recent event; 52-wk range; **implied move from options** if available. The since-last-print performance and the pre-print move materially set the skew. |
| 8 | **Alt-data** | *Usually OMIT.* | Only include if the ticker has a defensible consumption-spend nowcast (Snowflake/Spendhound/Ramp/YipitData). For seat/tier/license businesses (most software), state "no reliable alt-data nowcast" and omit the section. Do NOT run a full `alt_data_analysis` unless the user asks and there's real coverage. |

If a source is genuinely absent (no Cleveland note, no AlphaSense panel, no alt-data), say so in the relevant section / footer — never fabricate.

---

## Output structure (mirror the GTLB/SNOW reference exactly)

Plain HTML, Calibri, `max-width: 920px`, inline styles (matches the reference; renders standalone in a browser and pastes into email/notes). Sections, in order:

1. **Title + dateline** — `($TICKER) <Quarter> Earnings Preview — Long/Short Memo`; dateline with today's date, "reports today/<date> AMC/BMO", FYE note + quarter-end date.
2. **House-view box** (shaded callout) — one paragraph stating the directional call (long/short/neutral/fade), the single most important reason, the pre-print move, where it trades vs. PTs, implied move, and the sizing posture. This is the TL;DR a PM reads first.
3. **Key takeaways** — cons vs. guide for the headline lines; the prior-print result; the central narrative/debate; the bar for a positive reaction. What the print is *really* about (often NOT the headline number).
4. **The setup** — recent events (guidance changes, restructuring, M&A), the stock's path into the print, why the bar is where it is.
5. **Why the bar is where it is** — growth trajectory, guidance philosophy (quote the CFO/CEO on conservatism), KPI trends (DBNR, cohorts), segment/cohort bifurcation.
6. **Channel check** (prose para) — the AlphaSense/Cleveland read, matched to the reported quarter; what it corroborates/contradicts.
7. **Risks worth flagging** — explicitly to BOTH sides (to the short/fade AND to the long). Always include the squeeze/sell-the-news risk to your own call.
8. **Stock performance — ALWAYS anchored to the last earnings print.** Lead with the move **since the last print**: the print-day reaction (did it pop/fall, and why — beat-but-bad-guide, etc.), the path since (trough/peak), and the **net % since the print**. Then 52-wk context, where it sits vs. sell-side PTs, and the implied move. The since-last-print path is a required read (a violent round-trip vs. a steady grind changes the setup) — mirror the SNOW/GTLB references, which both open this section with "since the [last] print."
9. **Position sizing & expression** — the actionable conclusion: how to express it, sizing for the implied move, contingent follow-ons (confirm/fade triggers, buy-the-wrong-dip).
10. **What to watch on the call** — ranked ordered list in 3 tiers (Top / Mid / Lower). Each item: the metric, the cons/guide bar, and explicit bull/base/bear thresholds in **bold**.
11. **Scenario matrix** — Bull/Base/Bear table (green/yellow/red) across the 4–6 swing variables + a Stock column with EV/Sales (or EV/EBITDA) → PT and % move. Add a skew note if the current price already prices a particular scenario.
12. **Channel-check detail** — bulleted AlphaSense/Cleveland panel summary with the growth distribution, tailwind/headwind factors, and a limitation caveat.
13. **Track record** — archetype + beat pattern (does the co. serially beat? is the beat compressing?). Sets whether a Q+1 beat is priced.
14. **Valuation** — current multiple vs. history and vs. PTs; bull/bear re-rate math; the catalyst-vs-multiple skew.
15. **Sources footer** (muted, small) — every source with dates; note alt-data omission reason; "Pre-print preview — actuals confirm <when>."

Adapt section emphasis to the setup (a de-rated-into-print name leans long like SNOW; a run-up-into-print name leans fade like GTLB), but keep all the structural sections.

---

## Scenario PT math (defensible, not the in-house DCF if it's an outlier)

Anchor scenario PTs on **EV/Sales** (or EV/EBITDA for profitable names) applied to forward cons revenue, cross-checked to the sell-side bull/base/bear multiples in the broker notes:

```
EV = shares × price − net cash      →    implied EV/Sales = EV / fwd_cons_rev
PT(scenario) = (multiple × fwd_cons_rev + net_cash) / shares
```

State the current implied multiple, where it sits vs. the trough/peak and vs. the broker bull/base/bear multiples, and compute the % move to each scenario PT. **Flag if the current price already prices the bull or base** — that's the crux of the skew.

---

## Hard rules

- ❌ No placeholder numbers. Every figure traces to a source you read (tracker cell, filing, transcript, broker PDF, live price).
- ❌ No fabricated quotes — verbatim from the transcript only, with speaker + prepared/Q&A attribution.
- ❌ No relative-time language ("recently", "a few months ago") — absolute dates only.
- ❌ Don't default to a "modest long." Form the view the evidence supports; if a pre-print run has spent the asymmetry, flip the skew and say so.
- ❌ Don't omit the risks-to-your-own-call (squeeze if short, sell-the-news if long).
- ❌ Don't run a full alt-data analysis for a seat/license business — omit the section with a one-line reason.
- ✅ Read transcripts FIRST. Ground every "what to watch" item in mgmt's actual current narrative.
- ✅ Keep source-stated facts and your view in distinct sections.
- ✅ Open the file in the browser when done (`Start-Process`), and report the path + the directional call + any missing sources.

---

## After build

1. `Start-Process "Finance\<TICKER>\<QUARTER>\<TICKER>_<QUARTER>_earnings_preview.html"`
2. Report to Sid: path, the house view (long/short/neutral/fade) + one-line rationale, the scenario PTs, and any sources that were missing (so she can drop them).
3. **Lock the ex-ante prediction BEFORE the print:** write `knowledge/predictions/<TICKER>_<QUARTER>.md` (Base/Bull/Bear + directional bet + magnitude + WHY + pre-committed squeeze/flip triggers + 1d/3d scoring) and add a PENDING row to `knowledge/ls-track-record/INDEX.md` per [[project_ls_call_track_record]]. Without the pre-print lock-in the entry is RETROACTIVE and worth less for calibration. The post-mortem (`knowledge/ls-track-record/<TICKER>_<QUARTER>.md`) is written AFTER the 3d window and references the locked file — no retroactive narration.
