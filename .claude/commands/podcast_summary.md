---
description: Transcribe a podcast episode locally (faster-whisper) from an Apple Podcasts / iTunes / RSS URL and summarize it into a standalone HTML page (full verbatim transcript saved alongside). Source-summary deliverable — sticks to facts.
---

The user supplies one or more podcast episode links (Apple Podcasts URL is the default; a raw iTunes collection id or a direct `.mp3` enclosure also works). For each episode the deliverable is: a **full verbatim transcript** (saved as a file) **plus** a standalone `summary.html` in the episode's working folder under `Podcasts/`, in the house style of `/conference_summary` and `/cleveland_summary`.

This is a **source-summary** deliverable. Per the project's source-summary rules: the body is **what the episode says** — no opinions, no bull/base/bear, no ticker implications, no relative-time inferences. Absolute dates only. Do **not** inject an investor read-through unless the user explicitly asks for one (and if asked, put it in a separate, clearly-labeled section backed by current web-verified evidence — never inline).

Transcription is **local** — `faster-whisper` on CPU, no external service or API key. Audio is fetched directly from the enclosure (no ffmpeg CLI needed; faster-whisper decodes via PyAV).

Generator: `C:\Users\SidSingh\alt-data\Podcasts\build_podcast_dashboard.py` (subcommands `fetch`, `transcribe`, `render`).

## Inputs

If the user passed the link(s) inline (`/podcast_summary <url> [<url> ...]`), use them. Otherwise ask:

> "Paste the podcast episode link(s) — one per line. Apple Podcasts URLs are ideal; a raw iTunes collection id or a direct .mp3 URL also works."

## Steps (repeat per episode)

### 1. Fetch — resolve + download

```powershell
python C:\Users\SidSingh\alt-data\Podcasts\build_podcast_dashboard.py fetch "<apple_url>"
```

Resolves the episode via the iTunes lookup API (`show`, `episode`, `release_date`, `duration_min`, `audio_url`), downloads the MP3, creates the working folder `Podcasts/<show-slug>_<date>_<ep-slug>/`, and writes `meta.json`. Parse the printed JSON — note the `folder`. Confirm the resolved show/episode/date match the link the user intended before transcribing (an `i=` mismatch points at the wrong episode).

### 2. Transcribe — local faster-whisper

```powershell
python C:\Users\SidSingh\alt-data\Podcasts\build_podcast_dashboard.py transcribe "<folder>"
```

Defaults: `--model small.en --device cpu --compute_type int8 --beam 5`, VAD silence-filtering on. A ~75-min episode takes roughly 15-40 min on CPU — **run it in the background and wait for the completion notification** (never blind-`sleep`; per [[feedback_no_unauthorized_shortcuts]]). Use `--model base.en` only if speed matters more than fidelity, `--model medium.en` for higher accuracy at much greater cost. Writes:
- `transcript.txt` — clean paragraph-wrapped verbatim transcript (the kept artifact)
- `transcript_timestamped.txt` — `[hh:mm:ss]`-prefixed segments
- `segments.json` — raw segment list with start/end times

If transcribing several episodes, queue them **sequentially** (concurrent Whisper jobs thrash the CPU and finish slower overall).

### 3. Read the transcript in full, then draft the summary

Read `<folder>/transcript.txt` with the Read tool, start to finish — no skimming, no subagents (per [[feedback_no_unauthorized_shortcuts]]). The transcript is machine-generated (ASR), so:
- **Verify speaker attribution.** Whisper does not diarize — it produces one undifferentiated text stream. Work out who is host vs guest from context (intros, "you said", turn-taking) and attribute snippets accordingly. If a snippet's speaker is genuinely ambiguous, say so in the methodology footer rather than guessing (per [[feedback_always_truthful]]).
- **Snippets are verbatim from the ASR transcript.** Fix only obvious ASR artifacts (a clearly mis-heard proper noun, dropped punctuation) — never invent or paraphrase. Flag in the footer that quotes are from an automated transcript and may contain minor transcription errors.
- **Verify-or-omit anything post-cutoff / factual** (company names, product names, numbers, people, dates). If a name/figure is unclear in the ASR output, omit it or mark it uncertain — do not "confirm" it (per the source-summary rules + [[feedback_knowledge_cutoff_vs_current_news]]).

Build the payload `<folder>/payload.json`:

```json
{
  "show": "Decoder with Nilay Patel",
  "episode": "Microsoft AI chief thinks superintelligence is near, but won't take your job",
  "guest": "Mustafa Suleyman (CEO, Microsoft AI)",
  "host": "Nilay Patel (The Verge)",
  "date": "2026-06-08",
  "duration": "76 min",
  "apple_url": "<from meta.json>",
  "audio_url": "<from meta.json>",
  "overview": "<p>Neutral 2-4 sentence description of what the episode covers — what was discussed, not what to think about it.</p>",
  "themes": ["6-9 short topic chips"],
  "takeaways": [
    {"header": "One-line factual takeaway title (no period)",
     "detail": "2-3 sentences stating what the speaker actually said — claim, framing, number/named lever. Synthesis, not opinion."}
  ],
  "numbers": ["5-10 hard figures/named facts stated in the episode, each with its value/context"],
  "snippets": [
    {"topic": "short label", "speaker": "who said it", "quote": "verbatim from the transcript"}
  ],
  "methodology": [
    "<p><b>Source:</b> <i>SHOW</i> — \"EPISODE\", published YYYY-MM-DD (DUR min). Apple Podcasts link in header.</p>",
    "<p><b>Transcription:</b> local faster-whisper (model small.en, int8, CPU, VAD on). Full transcript saved as <code>transcript.txt</code> / <code>transcript_timestamped.txt</code>.</p>",
    "<p><b>Quotes:</b> verbatim from the automated transcript; may contain minor ASR errors. No diarization — speaker attribution inferred from context; any uncertainty flagged here.</p>",
    "<p><b>Scope:</b> factual summary of what was said. No opinions / investment views injected (source-summary discipline). Any post-cutoff fact taken at face value per the episode.</p>"
  ]
}
```

Aim for 6-9 takeaways and 5-8 snippets — enough to carry the episode, each substantive.

### 4. Render

```powershell
python C:\Users\SidSingh\alt-data\Podcasts\build_podcast_dashboard.py render "<folder>" "<folder>\payload.json"
```

Validates required keys and writes `<folder>/summary.html`. The renderer HTML-escapes everything except the `overview` and `methodology` strings (which are raw HTML `<p>...</p>`) — put plain text in takeaways/snippets/numbers, do not hand-escape.

### 5. Verify, then report

- Open it: `Start-Process "<folder>\summary.html"`.
- Tell the user the folder path, the transcript file, the takeaway/snippet counts, and surface any attribution/uncertainty caveats you flagged.

## Anti-patterns

- ❌ Blind `Start-Sleep` to wait for transcription. Run it in the background and wait for the completion notification.
- ❌ Injecting opinions / bull-bear / ticker read-throughs into the body. This is a facts-only source summary unless the user explicitly asks for a view (then: separate labeled section, web-verified).
- ❌ Relative-time language ("recently", "a few months ago"). Absolute dates only.
- ❌ Inventing a speaker label because Whisper doesn't diarize. Infer from context or flag uncertain.
- ❌ Paraphrasing a "verbatim" snippet, or silently "confirming" a name/number the ASR garbled. Verify-or-omit.
- ❌ Running multiple transcriptions concurrently (CPU thrash) or farming the transcript read to subagents.
- ❌ Hand-building the HTML. Always go through the `render` subcommand.
