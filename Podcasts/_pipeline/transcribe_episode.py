"""
Transcribe one downloaded episode with whisper small.

Usage:
  python transcribe_episode.py --show <show_name> --slug <date>_<title_slug>

Reads MP3 from <Podcasts>/<show>/_raw/<slug>.mp3
Writes:
  <Podcasts>/<show>/_transcripts/<slug>.txt
  <Podcasts>/<show>/_transcripts/<slug>.timestamped.txt
  <Podcasts>/<show>/_transcripts/<slug>.segments.json
"""
import os, sys, argparse, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lib import raw_dir, transcripts_dir, log_line, FFMPEG_DIR

os.environ['PATH'] = FFMPEG_DIR + os.pathsep + os.environ['PATH']


def transcribe(show, slug, model_name='small'):
    import whisper
    mp3_path = os.path.join(raw_dir(show), f'{slug}.mp3')
    if not os.path.exists(mp3_path):
        raise FileNotFoundError(f'MP3 not found: {mp3_path}')

    log_line(f'[transcribe:{show}/{slug}] loading whisper {model_name}')
    t0 = time.time()
    model = whisper.load_model(model_name)
    log_line(f'[transcribe:{show}/{slug}] model loaded in {time.time()-t0:.1f}s; transcribing')

    t1 = time.time()
    result = model.transcribe(mp3_path, language='en', verbose=False, fp16=False)
    elapsed_min = (time.time() - t1) / 60
    log_line(f'[transcribe:{show}/{slug}] DONE in {elapsed_min:.1f} min ({len(result["segments"])} segments)')

    out_dir = transcripts_dir(show)
    with open(os.path.join(out_dir, f'{slug}.txt'), 'w', encoding='utf-8') as f:
        f.write(result['text'])
    with open(os.path.join(out_dir, f'{slug}.timestamped.txt'), 'w', encoding='utf-8') as f:
        for seg in result['segments']:
            start = seg['start']
            m, s_ = divmod(int(start), 60)
            h, m = divmod(m, 60)
            f.write(f'[{h:02d}:{m:02d}:{s_:02d}] {seg["text"].strip()}\n')
    with open(os.path.join(out_dir, f'{slug}.segments.json'), 'w', encoding='utf-8') as f:
        json.dump({'segments': [{'start': s['start'], 'end': s['end'], 'text': s['text']}
                                for s in result['segments']]}, f, indent=2)
    log_line(f'[transcribe:{show}/{slug}] outputs written to {out_dir}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--show', required=True)
    ap.add_argument('--slug', required=True)
    ap.add_argument('--model', default='small')
    args = ap.parse_args()
    transcribe(args.show, args.slug, args.model)
