---
description: Run the AI-Daily routine for today (or a given date) — fetch Tier-1 sources, rank, summarize, save digest.html + theme updates. Session-independent recovery if the remote routine missed a day.
---

The user wants today's AI-Daily digest produced and saved to disk under `AI-Daily/archive/<date>/`. The remote 07:00 UK routine may or may not have fired; this command does the work directly from any session, so the file-based archive always gets populated.

## Inputs

If the user passes `/ai_daily <YYYY-MM-DD>`, use that date. Otherwise use today's date (PowerShell: `Get-Date -Format "yyyy-MM-dd"`). Friday → also run the discovery sweep (Step 5).

## Steps

### 0. Idempotency pre-flight (do this BEFORE anything else)

The `AI-Daily Generator` scheduled task runs daily at 07:30 UK (`scripts/run_ai_daily.ps1`) and writes today's digest automatically; the `AI-Daily Auto-Open` task opens it at 10:00 UK. So on a normal weekday today's digest may ALREADY exist before you run this command — regenerating duplicates ~75 min of agent work AND adds a redundant browser tab. (2026-06-01 failure: three identical tabs because the Generator, a manual `/ai_daily`, and the 10:00 auto-open each opened the same file.)

Check, in order:
1. Does `AI-Daily/archive/<DATE>/digest.html` already exist with non-trivial size (> 5 KB)?
2. Does the most recent `OK` line in `AI-Daily/scripts/run_ai_daily.log` carry today's `<DATE>`?

If **either** is true, today's digest already exists. **Do NOT regenerate.** Instead:
- `Start-Process` the existing `digest.html`, and tell the user it was already produced (by the scheduled Generator or an earlier run), citing its item count (from `digest.json`) + file timestamp.
- Ask whether they want a forced refresh. Proceed to Step 1 ONLY if they explicitly confirm, or if the command was invoked with an explicit `--refresh` / `--force` argument.

If **neither** is true (no digest yet today — Generator didn't fire, or it's a fresh/back-dated run), proceed to Step 1. Note: a folder that exists but contains only an empty `raw/` is NOT a completed digest — the Generator may be mid-run; if a generation is clearly in progress, prefer waiting/opening over launching a second one.

**SELF-EXCLUSION (critical — 2026-06-03 double failure):** If YOU are the scheduled Generator — i.e. this is a headless `claude -p` session invoked by `run_ai_daily.ps1` (the invoking prompt says so) — the "generation in progress" you detect IS YOURSELF. The `claude.exe` PID in the process list and the `child claude PID(s)=NNNN` line in `run_ai_daily.log` refer to YOUR OWN process. In that case:
- Do NOT wait for / monitor a digest "another run" is producing — nobody else is producing one (2026-06-03 attempt 1 waited on itself for 108 min until the watchdog killed it).
- Do NOT taskkill / Stop-Process any claude PID to "clear a stuck run" — you will kill yourself (2026-06-03 attempt 2 self-terminated this way).
- Just proceed to Step 1 and generate. The wrapper's own watchdog + `MultipleInstances=IgnoreNew` on the task already prevent true double-runs.
This in-progress check is ONLY for interactive `/ai_daily` invocations, where a separately-scheduled Generator might genuinely be mid-run.

### 1. Orient (read these in order)

- `C:\Users\SidSingh\alt-data\AI-Daily\INDEX.md` — full file. Active themes, three-layer learning system.
- `C:\Users\SidSingh\alt-data\AI-Daily\routine_prompt.md` — full file. Sources to scan, output format, scoring rubric.
- `C:\Users\SidSingh\alt-data\AI-Daily\skills\daily-ai-routine.md` — full file. Step-by-step + anti-patterns.
- The most recent existing archive's `digest_notes.md` — what was hot yesterday-ish, what's threading forward.

### 2. Delegate the fetch/rank/summarize to a general-purpose agent (background)

Substantial multi-WebFetch work. Use `Agent` (general-purpose, `run_in_background: true`) with a self-contained prompt that:

- Sets date + save root: `AI-Daily/archive/<DATE>/` (mkdir before fetching, including `raw/` subfolder).
- Instructs the agent to execute Steps 1–7 of `skills/daily-ai-routine.md` verbatim.
- Specifies the `digest.json` schema (match the structure in `archive/<most-recent>/digest.json` — `date`, `sources_scanned`, `themes_today[]`, `items[]`, `open_questions[]`).
- Tells the agent to run `python C:/Users/SidSingh/alt-data/AI-Daily/scripts/build_dashboard.py --date <DATE>` (forward slashes to avoid PowerShell backslash issues) to render `digest.html`.
- Requires the agent to **append** evidence rows to relevant `AI-Daily/themes/<slug>.md` files — never rewrite theme thesis unless an item materially shifts it.
- Reports back (≤250 words): item count, dominant theme, ticker read-throughs, paths written, sources scanned vs yielded, source failures worth noting.

**Strict anti-patterns to pass in the prompt** (from `skills/daily-ai-routine.md`):
- **Do NOT use the Workflow tool for this routine.** Its "review dynamic workflow" approval gate cannot be self-approved in headless (`claude -p`) mode and hangs the run with no output — this is the exact mechanism that broke the 2026-06-02 scheduled run (it hung, wrote nothing, and the 10:00 opener silently showed 06-01's file). Do the fetch/rank/summarize work directly with WebFetch/WebSearch via the general-purpose Agent fan-out.
- Cover the routine's sources over the **last 24h** (use a **72h** window on Mondays to span the weekend). The new item set MUST differ from the previous day's — never reproduce yesterday's digest.
- Don't pad to 10. Ship 7 (or fewer) with an explicit note if only that many meet the bar.
- Don't anchor on a single source. Read-throughs require evidence convergence.
- Don't write to auto-memory. Daily content lives in `archive/` and `themes/` only.
- Skip items >7 days old.

### 3. While the agent runs

Tell the user the agent is running in the background and will produce:
- `AI-Daily/archive/<DATE>/digest.json`
- `AI-Daily/archive/<DATE>/digest.html` (via `build_dashboard.py`)
- `AI-Daily/archive/<DATE>/digest_notes.md`
- `AI-Daily/archive/<DATE>/raw/<source-slug>.md` per source
- Appended rows in `AI-Daily/themes/<slug>.md` for any cited theme

Do not touch any of those paths while the agent works.

### 4. On agent completion — run the freshness gate (mandatory)

Verify the four output paths exist. If `digest.html` is missing, the agent's `build_dashboard.py` invocation failed — read the script + error to fix.

Then run the mechanical freshness gate before declaring the run done:
```
python C:/Users/SidSingh/alt-data/AI-Daily/scripts/check_digest_freshness.py --date <DATE>
```
It must exit `0` (FRESH). Non-zero means the run did not actually deliver today's digest:
- `3` MISSING — no/empty `digest.json`/`digest.html` → the generation failed; re-run.
- `4` WRONG_DATE — `digest.json.date` ≠ `<DATE>` → the agent saved the wrong date.
- `5` DUPLICATE — item set ≥80% identical to the prior day → it reproduced yesterday's digest (the 2026-06-02 failure class). Re-run; do not present it.

Do NOT open or report a digest that fails this gate. The same gate runs inside `run_ai_daily.ps1` (post-generation, with one retry) and `open_today_digest.ps1` (pre-open) — the opener no longer silently falls back to the most-recent file; on a stale/missing digest it shows an honest "not ready" page and re-triggers generation.

Then run the **entity-attribution gate** (mandatory — added 2026-06-15 after the digest shipped "UK PM Mark Carney"; Carney is Canada's PM):
```
python C:/Users/SidSingh/alt-data/AI-Daily/scripts/check_entity_attributions.py --date <DATE>
```
This catches the class of error where a digest attaches the WRONG jurisdiction/role to a correctly-named person — the attribution metadata (who said it, in what office/country) that verify-at-source was skipping. It checks every `<Title> <Name>` attribution against `scripts/entity_registry.json`:
- **Exit `7` ATTRIBUTION_MISMATCH** — a known actor is attributed to a contradicting jurisdiction (e.g. "UK PM Carney" vs registry "Carney → canada"). **HARD BLOCK**: do NOT open/report. Re-verify the office at a **primary/Tier-1 source** (never the aggregator that surfaced it), correct ALL copies (`digest.json`, `digest.html`, `digest_notes.md`, `raw/*.md`, and any appended `themes/<slug>.md` row), then re-run the gate.
- **Exit `8` BAD_REGISTRY** — `entity_registry.json` missing/unreadable → fix before proceeding.
- **Exit `0` OK** — but if it prints `REVIEW item(s)`, each is an attribution the gate could NOT adjudicate (an actor not in the registry, a role mismatch, or a stale registry entry). Resolve every REVIEW item by confirming the office/role at a primary/Tier-1 source BEFORE finalizing; if the actor recurs, add a dated, source-cited entry to `entity_registry.json` so the gate can enforce it next time. A REVIEW is not a pass to ignore — it is a verification to-do (this is the exact step that was skipped for Carney).

Rule of thumb this gate enforces (also in `routine_prompt.md`): **a person's title/office/country is a checkable fact subject to the same primary-source standard as the numbers** — an aggregator (Stocktwits, TipRanks, etc.) is never sufficient for attribution metadata.

Open the digest in the default browser:
```powershell
Start-Process "C:\Users\SidSingh\alt-data\AI-Daily\archive\<DATE>\digest.html"
```

Report to the user: item count, dominant theme, ticker read-throughs, source contribution stats. Do NOT save daily content to auto-memory (`feedback-no-anthropomorphic-mimicry` + the routine's own Step 8 discipline).

## Why this command exists

The original workflow assumed the user would ping a Claude session each morning to relay the remote routine's inbox message into the archive. When that ping doesn't happen (busy day, different session, remote routine silent), the archive stays stale and the 10:00 auto-open falls back to a day-old digest. This command makes the routine session-independent: any session, any time of day can `/ai_daily` and the archive gets populated. The remote routine can still fire and post to the inbox separately — this command is the deterministic local path.

## Anti-patterns

- ❌ Doing the fetch/rank/summarize work yourself in the foreground. It's ~75-95 min of WebFetch calls and context-heavy summarization — delegate to a background agent.
- ❌ Regenerating when today's digest already exists. Run the Step 0 idempotency pre-flight FIRST (check `archive/<DATE>/digest.html` > 5 KB AND the `run_ai_daily.log` last `OK` date). If today's digest exists, open it and ask before any refresh — don't silently re-run the agent and open a duplicate tab. A bare folder-with-empty-`raw/` is NOT a completed digest (Generator may be mid-run).
- ❌ Saving the day's items to auto-memory. The skill explicitly forbids this; daily content goes to `themes/` and `archive/` only.
- ❌ Skipping the methodology footer in `digest.html`. `build_dashboard.py` handles it — don't bypass the script.
