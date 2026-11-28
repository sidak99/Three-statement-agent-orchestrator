---
description: Run the Markets-Weekly routine for this week (or a given Friday) — fetch non-AI markets sources, rank, summarize, save digest.html + theme updates. Session-independent recovery if the remote Friday routine missed a week.
---

The user wants this week's Markets-Weekly digest produced and saved to disk under `Markets-Weekly/archive/<friday-date>/`. The remote Friday 16:00 UK routine may or may not have fired (and historically has not populated the local archive at all); this command does the work directly from any session, so the file-based archive always gets populated. Markets-Weekly covers **non-AI** tech / consumer / software-ex-AI / frontier-industrial — AI-specific items belong to the separate AI-Daily routine and must NOT be duplicated here.

## Inputs

If the user passes `/markets_weekly <YYYY-MM-DD>`, use that date as the archive folder name. Otherwise compute **the most recent Friday (today if today is Friday)** in PowerShell — the routine is Friday-dated per `Markets-Weekly/INDEX.md`:

```powershell
$dow = [int](Get-Date).DayOfWeek          # Sun=0 .. Fri=5 .. Sat=6
$delta = ($dow - 5 + 7) % 7               # days since last Friday (0 if today is Friday)
$friday = (Get-Date).AddDays(-$delta).ToString('yyyy-MM-dd')
$friday
```

If that Friday's archive folder already exists with a `digest.json`, do NOT overwrite — ask the user whether to refresh (mirror the AI-Daily anti-pattern).

**First Friday of the month** → also run the Tier-3 discovery sweep (Step 1 tail of the skill).

## Steps

### 0. Idempotency pre-flight (do this BEFORE anything else)

Mirror of the `/ai_daily` Step 0 — avoid regenerating a digest that already exists for this Friday and opening a redundant browser tab. Markets-Weekly currently has no local generator scheduled task (the remote Friday routine posts to the inbox; the local `archive/` is the deterministic path), so the check is simpler than AI-Daily's:

- Does `Markets-Weekly/archive/<FRIDAY>/digest.html` (or `digest.json`) already exist with non-trivial size (> 5 KB)?

If yes, **do NOT regenerate.** `Start-Process` the existing `digest.html`, tell the user it already exists (citing item count from `digest.json` + timestamp), and ask whether they want a forced refresh. Proceed to Step 1 ONLY on explicit confirmation, or if invoked with `--refresh` / `--force`. A folder with only an empty `raw/` is not a completed digest — proceed in that case.

### 1. Orient (read these in order)

- `C:\Users\SidSingh\alt-data\Markets-Weekly\INDEX.md` — full file. Active themes (7), three-layer learning system, AI-Daily cross-refs.
- `C:\Users\SidSingh\alt-data\Markets-Weekly\routine_prompt.md` — full file. Sources to scan, output format, scoring rubric.
- `C:\Users\SidSingh\alt-data\Markets-Weekly\skills\markets-weekly-routine.md` — full file. Step-by-step + anti-patterns.
- The most recent existing `archive/<friday>/digest_notes.md` if one exists — what threaded forward. (Archive may be empty on first real run — that's expected.)
- Glance at this week's AI-Daily archives (`AI-Daily/archive/<recent-dates>/digest.json` items) so you can avoid re-covering AI items.

### 2. Delegate the fetch/rank/summarize to a general-purpose agent (background)

Substantial multi-WebFetch work (~60-90 min). Use `Agent` (general-purpose, `run_in_background: true`) with a self-contained prompt that:

- Sets the archive date + save root: `Markets-Weekly/archive/<FRIDAY>/` (mkdir before fetching, including the `raw/` subfolder).
- Instructs the agent to execute Steps 1–6 of `skills/markets-weekly-routine.md` verbatim, covering the past ~7 days (≤10-day slack per the skill).
- Specifies the `digest.json` schema (identical to AI-Daily — keys: `date`, `sources_scanned`, `themes_today[]` each `{name, slug, movers, direction}`, `items[]` each `{title, source, date, score, why_this_matters, key_claim, read_through, theme, url}` sorted by score desc, `ticker_readthroughs[]` each `{ticker, direction, themes[], rationale}`, `open_questions[]`). Match the structure of any existing AI-Daily `digest.json` for field shapes.
- Lists the 7 theme slugs (consumer-brand-cycles, glp1-second-order, energy-transition-nuclear-fusion, defense-autonomy, software-saas-ex-ai, crypto-stablecoin, travel-experiential) and the Tier-1/Tier-2 source list from `routine_prompt.md`.
- Tells the agent to run `python C:/Users/SidSingh/alt-data/Markets-Weekly/scripts/build_dashboard.py --date <FRIDAY>` (forward slashes to avoid PowerShell backslash issues) to render `digest.html`.
- Requires the agent to **append** evidence rows to relevant `Markets-Weekly/themes/<slug>.md` files — never rewrite a theme thesis unless an item materially shifts it (and then track the change in a `## Thesis history` section).
- Reports back (≤250 words): item count, dominant theme, ticker read-throughs, paths written, sources scanned vs yielded, source failures worth noting.

**Strict anti-patterns to pass in the prompt** (from `skills/markets-weekly-routine.md`):
- **Don't duplicate AI-Daily items.** If something was in this week's AI-Daily, skip it unless there's a NEW non-AI angle for a Markets-Weekly theme.
- Don't pad to 10. Ship fewer with an explicit note if only N meet the bar.
- Don't anchor on macro-of-the-week — macro informs theme cycles, it's not its own item.
- Don't write to auto-memory. Weekly content lives in `archive/` and `themes/` only.
- Skip items >10 days old (weekly cadence has slightly more slack than daily).
- Stay theme-first — every item maps to one of the 7 themes (or proposes a new theme needing 3+ clustered items).

### 3. While the agent runs

Tell the user the agent is running in the background and will produce:
- `Markets-Weekly/archive/<FRIDAY>/digest.json`
- `Markets-Weekly/archive/<FRIDAY>/digest.html` (via `build_dashboard.py`)
- `Markets-Weekly/archive/<FRIDAY>/digest_notes.md`
- `Markets-Weekly/archive/<FRIDAY>/raw/<source-slug>.md` per source
- Appended rows in `Markets-Weekly/themes/<slug>.md` for any cited theme

Do not touch any of those paths while the agent works.

### 4. On agent completion

Verify the output paths exist. If `digest.html` is missing, the agent's `build_dashboard.py` invocation failed — read the script + error to fix.

Open the digest in the default browser:
```powershell
Start-Process "C:\Users\SidSingh\alt-data\Markets-Weekly\archive\<FRIDAY>\digest.html"
```

Report to the user: item count, dominant theme, ticker read-throughs, source contribution stats. Do NOT save weekly content to auto-memory (`feedback_no_anthropomorphic_mimicry` + the routine's own Step 7 discipline — memory = durable beliefs only).

## Why this command exists

Markets-Weekly was designed as a remote Friday 16:00 UK routine that posts a digest to Sid's Claude inbox, but its local `archive/` has never been populated — so the compounding theme-evidence layer never accrued. This command makes the routine session-independent: any session, any day can `/markets_weekly` and the archive + theme docs get populated deterministically. It mirrors the proven `/ai_daily` pattern (delegate to a background agent, write `digest.{json,html}` + notes + raw + theme appends, then open the HTML). The remote routine can still fire and post to the inbox separately — this command is the reliable local path.

## Anti-patterns

- ❌ Doing the fetch/rank/summarize work yourself in the foreground. It's ~60-90 min of WebFetch calls and context-heavy summarization — delegate to a background agent.
- ❌ Overwriting an existing `archive/<FRIDAY>/digest.html` without confirming the user wants a refresh. Default: if the folder exists with a `digest.json`, ask before overwriting.
- ❌ Duplicating AI-Daily items. Cross-check this week's `AI-Daily/archive/*/digest.json` and skip overlaps unless there's a distinct non-AI angle.
- ❌ Saving the week's items to auto-memory. The skill forbids this; weekly content goes to `themes/` and `archive/` only.
- ❌ Skipping the methodology footer in `digest.html`. `build_dashboard.py` handles it — don't bypass the script.
