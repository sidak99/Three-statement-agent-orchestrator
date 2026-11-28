"""
Re-render the daily podcast brief from the persisted scan summary, WITHOUT re-scanning feeds.

Why this exists: scan_and_brief.py runs in the morning and fires async transcriptions, so the
brief it writes shows episodes as "TRANSCRIBING" with no takeaways yet. Once the transcripts
complete and the agent distills them (distill.py render ...), run this to regenerate the SAME
day's brief — render_brief now picks up each episode's distilled payload and inlines the
takeaways + snippets in place of the RSS blurb.

Usage:
  python rebuild_brief.py            # rebuild today's brief + latest.html, open it
  python rebuild_brief.py --no-open
"""
import os, sys, json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import BRIEF_DIR, open_in_browser, log_line
from scan_and_brief import render_brief, SUMMARY_STATE


def main():
    if not os.path.exists(SUMMARY_STATE):
        print(f'No persisted summary at {SUMMARY_STATE} — run scan_and_brief.py first.')
        sys.exit(1)
    with open(SUMMARY_STATE, 'r', encoding='utf-8') as f:
        data = json.load(f)
    today, summary = data['today'], data['summary']

    html = render_brief(summary, today)
    brief_path = os.path.join(BRIEF_DIR, f'daily_{today}.html')
    with open(brief_path, 'w', encoding='utf-8') as f:
        f.write(html)
    with open(os.path.join(BRIEF_DIR, 'latest.html'), 'w', encoding='utf-8') as f:
        f.write(html)
    log_line(f'brief rebuilt (with distilled takeaways where present): {brief_path}')
    print(f'OK: rebuilt {brief_path}')
    if '--no-open' not in sys.argv:
        open_in_browser(brief_path)


if __name__ == '__main__':
    main()
