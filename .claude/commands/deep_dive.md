---
description: Create or refresh a deep-dive / initiation-of-coverage report for a ticker (institutional sell-side quality). Mines the S-1/10-K/IR decks, synthesizes the 12-section research_data, and renders the .docx via the deep_dive generator. Phase A (qualitative, pre-model) by default; Phase B re-renders with alt-data + model Summary post-Stage-7. Invoked standalone or by /build_ticker Stage 0b.
---

The user wants a deep-dive / initiation report for a ticker. Execute per `Alt-Data/skills/deep_dive_skill.md` — the single source of truth for deep-dive creation, design, and rendering.

## Critical pre-reads (load FIRST)

1. `Alt-Data/skills/deep_dive_skill.md` — creation + design + rendering standard (research_data contract, S-1 mining, formatting standard, chart construction/QC, two-phase render, generation execution).
2. `~/.claude/projects/C--Users-SidSingh-Alt-Data/memory/MEMORY.md` — all `feedback_*` rules apply, esp. `feedback_source_summary_stick_to_facts` (body = what the source says; views in labelled sections), `feedback_preipo_build_adaptation` (never regenerate a hand-edited docx), `feedback_verify_probe_before_trusting_negative` (check the IR page at source before claiming "no deck").

## Usage

- `/deep_dive <TICKER>` — Phase A (pre-model qualitative report).
- `/deep_dive <TICKER> --phase review` — Phase B re-render (post-Stage-7; requires alt-data figures + model Summary image in research_data).

## Flow

1. **Stage 0a — Materials intake.** `deep_dive.materials_intake.ensure_intake_folder(ticker)`; prompt the analyst (AskUserQuestion) to drop proprietary materials; then `discover_materials`.
2. **Source sweep.** S-1/S-1-A (for IPOs: MD&A + Business FIRST) → 10-K/10-Q via SEC EDGAR → MANDATORY IR-deck/presentation sweep (Playwright if JS-rendered) → transcripts → stock reaction (`stock_reaction.build_stock_reaction`) → VA consensus → guidance backfill. Read sources DIRECTLY (no reader sub-agents — HARD RULE).
3. **Synthesize** the 12-section `research_data` dict per the authoring rules in the skill (prose not fragments; revenue-driver-tree framing; charts at full source granularity; figure discipline; live valuation anchors).
4. **Render.** `deep_dive.generator.generate_deep_dive(ticker, research_data[, phase="review"])`; READ the `_verify_rendered` checklist before handoff.
5. **Hand-edited docs:** edit IN PLACE (surgical image/text swaps, back up first) — NEVER regenerate from research_data.json once Sid has hand-edited.

## Rules

- **Source-summary discipline** — the report body is what the source says; my views go only in clearly-labelled key-debate / bull / bear sections, backed by current evidence.
- **Skip-permissions applies** ([[feedback_skip_permissions]]) — Python/PowerShell/WebFetch/Playwright/curl pre-authorized.
- **No reader sub-agents** for research synthesis (token blow-up) — only small Sonnet critique agents are sanctioned.
- **Never assert "no investor deck / no investor day"** without checking the IR events page at source.
