---
description: Build a pre-print long/short earnings preview HTML memo for an upcoming print — synthesizes the last 2-3 transcripts, broker notes, the in-house model, the VA earnings tracker, and channel checks into a ranked what-to-watch + scenario matrix + position-sizing call. Output named <TICKER>_<QUARTER>_earnings_preview.html.
---

The user wants a pre-print **long/short earnings preview memo** for a ticker about to report. Execute the full playbook in `skills/earnings_preview_skill.md`.

This is the PRE-print complement to `/earnings_summary` (post-print recap). The deliverable is a buyside L/S memo Sid reads to decide how to position INTO the print, ending on a position-sizing recommendation.

## Critical pre-reads (load FIRST)

1. `skills/earnings_preview_skill.md` — the full stage-by-stage playbook + output structure + hard rules.
2. Reference outputs to mirror: `Finance/GTLB/1Q27/GTLB_1Q27_earnings_preview.html` and `Finance/GTLB/1Q27/SNOW_1QFY27_key_takeaways.html`.
3. `~/.claude/projects/C--Users-SidSingh-Alt-Data/memory/MEMORY.md` — esp. `feedback_read_transcripts_first`, `feedback_base_case_consensus_anchor`, `feedback_always_truthful`, `feedback_signoffs_require_actual_inspection`, `feedback_knowledge_cutoff_vs_current_news`.

## Args

- `/earnings_preview <TICKER>` — infer the upcoming (not-yet-reported) quarter; confirm the report date via WebSearch.
- `/earnings_preview <TICKER> <QUARTER>` — e.g. `/earnings_preview GTLB 1Q27`. Use `Finance/<TICKER>/<QUARTER>/`.

If neither given, ask: "Which ticker (and optionally the fiscal-quarter folder, e.g. `1Q27`)?"

## Workflow (summary — see skill for detail)

1. **Resolve** `ROOT = Finance/<TICKER>/<QUARTER>/`; confirm report date + AMC/BMO via WebSearch (must be genuinely pre-print).
2. **Gather ALL inputs** (do not draft until complete): report date/timing; last 2–3 transcripts (WebFetch); broker notes in `ROOT/Broker notes/*.pdf`; the VA earnings tracker xlsx; the in-house model methodology + va_delta + scenario PTs in `Finance/<TICKER>/Models/`; channel checks (`ROOT/AlphaSense*.xlsx`, Cleveland if any); current price + **the price path since the last earnings print** (print-day reaction + trough/peak + net % since) + pre-print move + implied move (WebSearch). Always anchor the stock-performance section to the last print.
3. **Omit alt-data** for seat/tier/license businesses (state the reason); only include with real consumption-spend coverage.
4. **Form an evidence-grounded directional view** (long/short/neutral/fade) — anchor Base to consensus; flip the skew if a pre-print run has spent the asymmetry. Don't default to "modest long."
5. **Write** `Finance/<TICKER>/<QUARTER>/<TICKER>_<QUARTER>_earnings_preview.html` in the reference structure (house-view box → key takeaways → setup → bar → channel check → risks-to-both-sides → stock perf → position sizing → ranked what-to-watch → scenario matrix → channel detail → track record → valuation → sources footer).
6. **Open** in browser (`Start-Process`) and report: path, the house view + one-line rationale, scenario PTs, and any missing sources.

## Hard rules (cross-ref `feedback_always_truthful`)

- ❌ No placeholder numbers — every figure traces to a source actually read.
- ❌ No fabricated/paraphrased quotes — verbatim with attribution; absolute dates only.
- ❌ No defaulting to "modest long" — form the view the evidence supports and state risks to your own call (squeeze if short, sell-the-news if long).
- ❌ No full alt-data run for seat/license names — omit with a one-line reason.
- ✅ Read transcripts FIRST; ground every what-to-watch item in mgmt's current narrative.
- ✅ Keep source-stated facts and your L/S view in distinct sections.
