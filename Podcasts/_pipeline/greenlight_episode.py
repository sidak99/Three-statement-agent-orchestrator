"""
Promote one 'ask'-tier episode to be downloaded + transcribed.

Usage:
  python greenlight_episode.py --show <show_name> --guid "<episode guid>"

Looks the episode up in the current RSS feed, downloads the MP3, then runs transcribe.
"""
import os, sys, argparse, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import datetime
from feeds import by_show
from lib import fetch_rss, parse_feed, slugify, download_mp3, raw_dir, log_line


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--show', required=True)
    ap.add_argument('--guid', required=True)
    ap.add_argument('--model', default='small')
    args = ap.parse_args()

    feed = by_show(args.show)
    log_line(f'[greenlight:{args.show}] fetching feed to find guid={args.guid[:60]}')
    xml = fetch_rss(feed['feed_url'])
    episodes = parse_feed(xml)
    match = next((e for e in episodes if e['guid'] == args.guid), None)
    if not match:
        print(f'ERROR: guid not found in current feed: {args.guid}')
        sys.exit(1)

    ep_slug = slugify(match['title']) or slugify(match['guid'])
    date_prefix = match['pub_dt'].strftime('%Y-%m-%d') if match['pub_dt'] else 'unknown'
    file_slug = f'{date_prefix}_{ep_slug}'

    mp3_path = os.path.join(raw_dir(args.show), f'{file_slug}.mp3')
    if not os.path.exists(mp3_path):
        print(f'Downloading "{match["title"][:80]}"...')
        size = download_mp3(match['mp3_url'], mp3_path)
        print(f'Downloaded {size//1024//1024} MB to {mp3_path}')
    else:
        print(f'Already downloaded: {mp3_path}')

    # Run transcription in foreground so user sees progress
    cmd = [sys.executable,
           os.path.join(os.path.dirname(__file__), 'transcribe_episode.py'),
           '--show', args.show, '--slug', file_slug, '--model', args.model]
    print(f'Running: {" ".join(cmd)}')
    subprocess.run(cmd, check=True)
    print(f'\\nTranscript ready at: {os.path.join(args.show, "_transcripts", file_slug)}.txt')


if __name__ == '__main__':
    main()
