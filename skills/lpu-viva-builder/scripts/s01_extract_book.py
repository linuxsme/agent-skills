"""Step 1 — extract an LPU e-textbook PDF into unit-wise text files.

Usage:
  python s01_extract_book.py --pdf "<subject>/<textbook>.pdf" --out-dir "<subject>/_work/book"

Outputs (inside --out-dir, default <pdf folder>/_work/book):
  book.txt            full cleaned text (pages separated by form-feed)
  units/unitNN.txt    one file per unit (content only)
  headings.txt        numbered headings per unit (fast topic map)
  endmatter.txt       Summary/Keywords/Self Assessment/Review Questions per unit
  meta.json           pdf path, unit titles, page ranges, char counts

Requires pdftotext (poppler) on PATH.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

UNIT_RE = re.compile(r'Unit\s+0*(\d+)\s*[:\-\u2013]\s*([A-Za-z][^\n]{2,70})')
HEADING_RE = re.compile(r'^\d+\.\d+(\.\d+)?\s+[A-Za-z]')


def clean_pages(raw: str):
    pages = raw.replace('\ufffd', '').split('\f')
    out = []
    for p in pages:
        lines = []
        for ln in p.split('\n'):
            st = ln.strip()
            if not st:
                lines.append('')
                continue
            if re.match(r'^LOVELY PROFESSIONAL UNIVERSITY\s*\d*\s*$', st, re.I):
                continue
            if re.match(r'^\d+\s+LOVELY PROFESSIONAL UNIVERSITY\s*$', st, re.I):
                continue
            if re.match(r'^Unit\s+\d+\s*:.*Notes\s*$', st):
                continue
            if re.match(r'^Notes\s+.*Unit\s+\d+\s*:', st):
                continue
            lines.append(st)
        cleaned = []
        for l in lines:
            if l == '' and (not cleaned or cleaned[-1] == ''):
                continue
            cleaned.append(l)
        out.append('\n'.join(cleaned))
    return out


def find_unit_starts(pages):
    """Return [(page_index, unit_number, title)] for the first body page of each unit."""
    starts, seen = [], set()
    for i, p in enumerate(pages):
        head = p[:900]
        m = UNIT_RE.search(head)
        if not m:
            continue
        num = int(m.group(1))
        if num in seen:
            continue
        # body start page: has CONTENTS, or is the first page where this unit header appears near the top
        if 'CONTENTS' in p[:1200] or not starts or num == (starts[-1][1] + 1):
            title = re.sub(r'\s+', ' ', m.group(2)).replace('Notes', '').strip(' :-\u2013')
            title = re.sub(r'\s+\d+\s*$', '', title).strip()   # drop trailing page number ("... Big Data 1")
            seen.add(num)
            starts.append((i, num, title))
    return starts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pdf', required=True)
    ap.add_argument('--out-dir', default=None)
    args = ap.parse_args()

    pdf = os.path.abspath(args.pdf)
    if not os.path.exists(pdf):
        sys.exit(f'PDF not found: {pdf}')
    out_dir = args.out_dir or os.path.join(os.path.dirname(pdf), '_work', 'book')
    units_dir = os.path.join(out_dir, 'units')
    os.makedirs(units_dir, exist_ok=True)

    pdftotext = shutil.which('pdftotext')
    if not pdftotext:
        sys.exit('pdftotext not found. Install poppler-utils (or use Python pypdf) and retry.')

    book_txt = os.path.join(out_dir, 'book.txt')
    subprocess.run([pdftotext, '-layout', pdf, book_txt], check=True)
    raw = open(book_txt, encoding='utf-8', errors='replace').read()
    pages = clean_pages(raw)

    starts = find_unit_starts(pages)
    if not starts:
        print('WARNING: no "Unit NN:" pages detected — check the book format. Dumping whole text only.')
        meta = {'pdf': pdf, 'pages': len(pages), 'units': []}
        json.dump(meta, open(os.path.join(out_dir, 'meta.json'), 'w', encoding='utf-8'), indent=1)
        return

    headings_out, endmatter_out, meta_units = [], [], []
    for idx, (pg, num, title) in enumerate(starts):
        end = starts[idx + 1][0] if idx + 1 < len(starts) else len(pages)
        body = '\n\n'.join(pages[pg:end])
        fn = os.path.join(units_dir, f'unit{num:02d}.txt')
        open(fn, 'w', encoding='utf-8').write(body)
        meta_units.append({'unit': num, 'title': title, 'start_page': pg + 1, 'end_page': end,
                           'chars': len(body)})

        # headings
        headings_out.append(f'\n########## UNIT {num}: {title} ##########')
        seen = set()
        for ln in body.split('\n'):
            s = ln.strip()
            if HEADING_RE.match(s) and len(s) < 95 and s not in seen:
                seen.add(s)
                headings_out.append('H| ' + s)

        # end matter: from the last Keywords (or Summary) up to Review Questions end
        rq = body.rfind('Review Questions')
        anchor = -1
        for key in ('Keywords', 'Summary'):
            pos = body.rfind(key, 0, rq if rq > 0 else len(body))
            if pos > anchor:
                anchor = pos
        seg = body[anchor:] if rq > 0 and anchor > 0 else ''
        endmatter_out.append(f'\n\n########## UNIT {num} END-MATTER ({len(seg)} chars) ##########\n' + seg)

    open(os.path.join(out_dir, 'headings.txt'), 'w', encoding='utf-8').write('\n'.join(headings_out))
    open(os.path.join(out_dir, 'endmatter.txt'), 'w', encoding='utf-8').write('\n'.join(endmatter_out))
    meta = {'pdf': pdf, 'pages': len(pages), 'units': meta_units}
    json.dump(meta, open(os.path.join(out_dir, 'meta.json'), 'w', encoding='utf-8'), indent=1)

    print(f'Book: {os.path.basename(pdf)}  pages={len(pages)}  units={len(starts)}')
    for u in meta_units:
        print(f"  Unit {u['unit']:02d}: {u['title'][:55]:55s} pages {u['start_page']:3d}-{u['end_page']:3d}  chars {u['chars']}")
    print(f'Outputs: {out_dir}')


if __name__ == '__main__':
    main()
