"""Step 2 — fetch public YouTube transcripts (and titles) for a subject's lecture links.

Usage:
  python s02_fetch_youtube.py --out "<subject>/transcripts" --links "<subject>/links.txt"
  python s02_fetch_youtube.py --out DIR --urls "https://youtu.be/xxx https://www.youtube.com/watch?v=yyy"
  python s02_fetch_youtube.py --out DIR --playlist "https://www.youtube.com/playlist?list=PL..."

links.txt: one URL or 11-char video id per line; text after '#' is ignored.
Resumable: existing NN_<id>.json files are reused unless --force.

Outputs in --out:
  NN_<id>.txt        header + [hh:mm:ss] timestamped lines
  NN_<id>.plain.txt  plain transcript text (single paragraph)
  NN_<id>.json       metadata + snippets
  _index.json        list of all entries, with `devanagari` flag for Hindi lectures

Notes:
  - Only public videos with captions work (manual or auto-generated).
  - If a video has only Hindi captions (Devanagari), `devanagari: true` is set —
    translate the transcript to English (save under <out>/english/) before writing Q&A.
"""
import argparse
import glob
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request

from youtube_transcript_api import YouTubeTranscriptApi

ID_RE = re.compile(r'(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})')


def extract_ids(text):
    ids = []
    for raw in text.split('\n'):
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        for tok in line.split():
            m = ID_RE.search(tok)
            if m:
                ids.append(m.group(1))
            elif re.fullmatch(r'[A-Za-z0-9_-]{11}', tok):
                ids.append(tok)
    # preserve order, drop duplicates
    seen, out = set(), []
    for i in ids:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out


def playlist_ids(url):
    try:
        import yt_dlp
    except ImportError:
        sys.exit('yt-dlp is required for --playlist: pip install yt-dlp')
    opts = {'quiet': True, 'skip_download': True, 'extract_flat': True, 'ignoreerrors': True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    ids = []
    for e in (info or {}).get('entries', []) or []:
        vid = e.get('id') if isinstance(e, dict) else None
        if vid and re.fullmatch(r'[A-Za-z0-9_-]{11}', vid) and vid not in ids:
            ids.append(vid)
    return ids


def fetch_title(vid):
    try:
        u = 'https://www.youtube.com/oembed?format=json&url=' + urllib.parse.quote(
            f'https://www.youtube.com/watch?v={vid}', safe='')
        req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r).get('title', '')
    except Exception as e:  # noqa: BLE001
        return f'(title unavailable: {type(e).__name__})'


def fmt_ts(sec):
    sec = int(sec)
    return f'{sec // 3600:02d}:{(sec % 3600) // 60:02d}:{sec % 60:02d}'


def devanagari_ratio(text):
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    dev = sum(1 for c in letters if '\u0900' <= c <= '\u097F')
    return dev / len(letters)


def pick_transcript(tl):
    prefs = [('en', False), ('en', True), ('hi', False), ('hi', True)]
    for lang, gen in prefs:
        for t in tl:
            if t.language_code == lang and bool(t.is_generated) == gen:
                return t
        if lang == 'en':
            # accept en-US / en-GB / en-IN variants
            for t in tl:
                if t.language_code.startswith('en') and bool(t.is_generated) == gen:
                    return t
    return next(iter(tl))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--links', default=None)
    ap.add_argument('--urls', default=None)
    ap.add_argument('--playlist', default=None)
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--sleep', type=float, default=1.5)
    args = ap.parse_args()

    text = ''
    if args.links:
        with open(args.links, encoding='utf-8') as f:
            text += f.read() + '\n'
    if args.urls:
        text += args.urls
    ids = extract_ids(text)
    if args.playlist:
        for pid in playlist_ids(args.playlist):
            if pid not in ids:
                ids.append(pid)
    if not ids:
        sys.exit('No video ids found. Provide --links, --urls or --playlist.')

    os.makedirs(args.out, exist_ok=True)
    api = YouTubeTranscriptApi()
    index = []
    for n, vid in enumerate(ids, 1):
        # cache lookup by video id (independent of link order / numbering)
        existing = sorted(glob.glob(os.path.join(args.out, f'*_{vid}.json')))
        if existing and not args.force:
            base = existing[0][:-5]
            mnum = re.match(r'(\d+)_', os.path.basename(base))
            if mnum:
                n = int(mnum.group(1))
        else:
            base = os.path.join(args.out, f'{n:02d}_{vid}')
        entry = {'n': n, 'id': vid, 'url': f'https://www.youtube.com/watch?v={vid}'}
        cached = os.path.exists(base + '.json') and os.path.exists(base + '.plain.txt')
        if cached and not args.force:
            old = json.load(open(base + '.json', encoding='utf-8'))
            entry = dict(old.get('meta', entry))
            entry.update(n=n, id=vid)
            index.append(entry)
            print(f"{n:02d} {vid} | cached | {entry.get('lang','?')} | {entry.get('chars',0):6d} chars | "
                  f"{'HI ' if entry.get('devanagari') else ''}{entry.get('title','')[:64]}")
            continue
        try:
            tl = api.list(vid)
            entry['available'] = [(t.language_code, bool(t.is_generated)) for t in tl]
            chosen = pick_transcript(tl)
            tr = api.fetch(vid, languages=[chosen.language_code])
            snips = list(tr)
            plain = ' '.join(s.text.replace('\n', ' ') for s in snips)
            dev = devanagari_ratio(plain) > 0.20
            title = fetch_title(vid)
            entry.update(lang=chosen.language_code, generated=bool(chosen.is_generated),
                         snippets=len(snips), chars=len(plain), devanagari=dev, title=title)
            with open(base + '.txt', 'w', encoding='utf-8') as f:
                f.write(f'# VIDEO {n:02d} | {vid} | {title}\n')
                f.write(f'# URL: https://www.youtube.com/watch?v={vid}\n')
                f.write(f'# Language: {chosen.language_code} ({"auto-generated" if chosen.is_generated else "manual"})\n')
                if dev:
                    f.write('# NOTE: Devanagari/Hindi auto-caption — translate to English before writing Q&A.\n')
                f.write('\n')
                for s in snips:
                    f.write(f'[{fmt_ts(s.start)}] {s.text}\n')
            with open(base + '.plain.txt', 'w', encoding='utf-8') as f:
                f.write(plain)
            with open(base + '.json', 'w', encoding='utf-8') as f:
                json.dump({'meta': entry, 'snippets': [
                    {'start': s.start, 'duration': s.duration, 'text': s.text} for s in snips]},
                    f, ensure_ascii=False, indent=1)
            print(f"{n:02d} {vid} | {chosen.language_code}{'*' if chosen.is_generated else ''}"
                  f"{'(HI)' if dev else ''} | {len(plain):6d} chars | {title[:64]}")
        except Exception as e:  # noqa: BLE001
            entry['error'] = f'{type(e).__name__}: {str(e)[:200]}'
            print(f"{n:02d} {vid} | ERROR {entry['error']}")
        index.append(entry)
        time.sleep(args.sleep)

    idx_path = os.path.join(args.out, '_index.json')
    if os.path.exists(idx_path):
        try:
            old = {e['id']: e for e in json.load(open(idx_path, encoding='utf-8'))}
            for e in index:
                old[e['id']] = e
            index = sorted(old.values(), key=lambda e: e.get('n', 999))
        except Exception:  # noqa: BLE001
            pass
    json.dump(index, open(idx_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    ok = sum(1 for e in index if not e.get('error'))
    hi = [e['n'] for e in index if e.get('devanagari')]
    print(f'\nFetched {ok}/{len(index)} transcripts -> {args.out}')
    if hi:
        print('Hindi/Devanagari videos needing translation:', ', '.join(f'{n:02d}' for n in hi))
    errs = [e['n'] for e in index if e.get('error')]
    if errs:
        print('Errors in videos:', ', '.join(f'{n:02d}' for n in errs))


if __name__ == '__main__':
    main()
