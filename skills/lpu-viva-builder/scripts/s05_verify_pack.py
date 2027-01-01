"""Step 5 — verify a generated viva pack (structure, coverage, PDF sanity).

Usage:
  python s05_verify_pack.py --dir "<subject>" --code ECAP457
  python s05_verify_pack.py --bank "<...>_Viva_Question_Bank.md" --cheatsheet "<...>.md" \
      --rapidfire "<...>.md" --transcripts "<dir with _index.json>" --book "<dir with units/>"

Checks (deterministic only — this does NOT fact-check prose):
  * bank: Part A/B/E/F present, Part C/D optional; every textbook unit has a ### UNIT section;
    every fetched video in _index.json has a ### Video NN section with its video id/URL,
    transcript ref, Hindi note (for devanagari), and >= --min-video-q questions;
    table lint (column count, pipes inside inline code)
  * rapid-fire: numbered questions 1..100 present; trap/bonus section present
  * cheat sheet: at least 8 H2 sections
  * PDFs: exist, non-trivial size, page count > 0, key text present (PART G / Video NN)
Writes <dir>/verification-report.json and prints PASS/WARN/FAIL lines.
Exit code 1 if any FAIL.
"""
import argparse
import json
import os
import re
import sys

FITZ_OK = True
try:
    import fitz  # PyMuPDF
except Exception:  # noqa: BLE001
    FITZ_OK = False


class Result:
    def __init__(self):
        self.rows = []

    def add(self, level, check, detail):
        self.rows.append({'level': level, 'check': check, 'detail': detail})

    def count(self, level):
        return sum(1 for r in self.rows if r['level'] == level)


def lint_tables(text):
    errs = []
    lines = text.split('\n')
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith('|'):
            block = []
            while i < len(lines) and lines[i].lstrip().startswith('|'):
                block.append((i + 1, lines[i].strip()))
                i += 1
            hdr = None
            for no, row in block:
                stripped = re.sub(r'`[^`]*`', lambda m: 'x' * len(m.group(0)), row)
                cols = stripped.count('|') - 1 if stripped.endswith('|') else stripped.count('|')
                if hdr is None:
                    hdr = cols
                elif cols != hdr:
                    errs.append(f'line {no}: {cols} cols vs header {hdr}')
                for m in re.finditer(r'`[^`]*`', row):
                    if '|' in m.group(0):
                        errs.append(f'line {no}: pipe inside code in table: {m.group(0)[:50]}')
        else:
            i += 1
    return errs


def section_text(text, heading_re):
    m = re.search(heading_re, text, flags=re.M)
    if not m:
        return None
    start = m.start()
    nxt = re.search(r'^### ', text[m.end():], flags=re.M)
    end = m.end() + nxt.start() if nxt else len(text)
    # stop at next H2 as well
    h2 = re.search(r'^## ', text[m.end():], flags=re.M)
    if h2 and m.end() + h2.start() < end:
        end = m.end() + h2.start()
    return text[start:end]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default=None)
    ap.add_argument('--code', default=None)
    ap.add_argument('--bank', default=None)
    ap.add_argument('--cheatsheet', default=None)
    ap.add_argument('--rapidfire', default=None)
    ap.add_argument('--transcripts', default=None)
    ap.add_argument('--book', default=None)
    ap.add_argument('--min-video-q', type=int, default=6)
    args = ap.parse_args()

    code = args.code or ''
    d = args.dir or ''
    bank_path = args.bank or os.path.join(d, f'{code}_Viva_Question_Bank.md')
    cheat_path = args.cheatsheet or os.path.join(d, f'{code}_Viva_CheatSheet.md')
    rapid_path = args.rapidfire or os.path.join(d, f'{code}_RapidFire_100.md')
    transcripts = args.transcripts
    if not transcripts:
        for cand in ('transcripts', 'new_transcripts'):
            if os.path.isdir(os.path.join(d, cand)):
                transcripts = os.path.join(d, cand)
                break
    book = args.book
    if not book:
        for cand in (os.path.join('_work', 'book'), 'pdf_text'):
            if os.path.isdir(os.path.join(d, cand)):
                book = os.path.join(d, cand)
                break

    R = Result()

    # ---------- Question bank ----------
    if not os.path.exists(bank_path):
        R.add('FAIL', 'bank-file', f'missing {bank_path}')
        bank = ''
    else:
        bank = open(bank_path, encoding='utf-8').read()
        R.add('PASS', 'bank-file', f'{bank_path} ({len(bank) / 1024:.1f} KB)')

    if bank:
        for part in ('PART A', 'PART B', 'PART E', 'PART F'):
            (R.add('PASS', f'bank-{part}', 'present') if part in bank
             else R.add('FAIL', f'bank-{part}', 'section missing'))
        for part in ('PART C', 'PART D'):
            (R.add('PASS', f'bank-{part}', 'present') if part in bank
             else R.add('WARN', f'bank-{part}', 'optional section missing'))

        # units coverage vs book extract
        unit_nums = sorted(int(m) for m in re.findall(r'^### UNIT (\d+)', bank, flags=re.M))
        R.add('PASS' if unit_nums else 'FAIL', 'bank-units', f'unit sections: {unit_nums}')
        if book and os.path.isdir(os.path.join(book, 'units')):
            book_units = sorted(int(m.group(1)) for f in os.listdir(os.path.join(book, 'units'))
                                if (m := re.match(r'unit(\d+)\.txt$', f)))
            missing = [u for u in book_units if u not in unit_nums]
            if missing:
                R.add('FAIL', 'bank-units-coverage', f'book units without a section: {missing}')
            else:
                R.add('PASS', 'bank-units-coverage', f'all {len(book_units)} book units covered')

        # Part G vs _index.json
        idx_path = os.path.join(transcripts, '_index.json') if transcripts else None
        if idx_path and os.path.exists(idx_path):
            idx = json.load(open(idx_path, encoding='utf-8'))
            vid_heads = set(int(m) for m in re.findall(r'^### Video (\d+)', bank, flags=re.M))
            if 'PART G' not in bank:
                R.add('FAIL', 'bank-PART-G', 'PART G missing while transcripts index exists')
            for e in idx:
                n = e.get('n')
                if e.get('error'):
                    R.add('WARN', f'video-{n:02d}', f'index error entry: {e["error"][:60]}')
                    continue
                sec = section_text(bank, rf'^### Video 0*{n}\b.*$')
                if not sec:
                    R.add('FAIL', f'video-{n:02d}', f'no "### Video {n:02d}" section')
                    continue
                probs = []
                if e['id'] not in sec:
                    probs.append('video id/URL missing')
                if f'{n:02d}_{e["id"]}' not in sec:
                    probs.append('transcript filename ref missing')
                qn = len(re.findall(r'\*\*Q\d+\.', sec))
                if qn < args.min_video_q:
                    probs.append(f'only {qn} questions (< {args.min_video_q})')
                if e.get('devanagari') and 'Hindi' not in sec:
                    probs.append('Hindi translation note missing')
                if probs:
                    R.add('FAIL', f'video-{n:02d}', f'{e.get("title", "")[:50]} -> ' + '; '.join(probs))
                else:
                    R.add('PASS', f'video-{n:02d}', f'{qn} Q, {e.get("title", "")[:55]}')
            extra = vid_heads - {e.get('n') for e in idx if not e.get('error')}
            if extra:
                R.add('WARN', 'video-extra', f'video sections not in index: {sorted(extra)}')
        else:
            R.add('WARN', 'transcripts-index', 'no _index.json found; skipped Part G coverage check')

        for err in lint_tables(bank):
            R.add('FAIL', 'bank-table-lint', err)
        total_q = len(re.findall(r'\*\*Q\d+\.', bank))
        R.add('PASS', 'bank-questions', f'{total_q} questions (**Qn. style)')

    # ---------- Rapid-fire ----------
    if not os.path.exists(rapid_path):
        R.add('FAIL', 'rapidfire-file', f'missing {rapid_path}')
    else:
        r = open(rapid_path, encoding='utf-8').read()
        nums = set(int(m) for m in re.findall(r'^\|\s*(\d+)\s*\|', r, flags=re.M))
        missing = [i for i in range(1, 101) if i not in nums]
        if missing:
            R.add('FAIL', 'rapidfire-100', f'missing numbered questions: {missing[:20]}')
        else:
            R.add('PASS', 'rapidfire-100', 'questions 1..100 present')
        if 'trap' in r.lower() or 'bonus' in r.lower():
            R.add('PASS', 'rapidfire-traps', 'trap/bonus section present')
        else:
            R.add('WARN', 'rapidfire-traps', 'no trap/bonus section found')
        for err in lint_tables(r):
            R.add('FAIL', 'rapidfire-table-lint', err)

    # ---------- Cheat sheet ----------
    if not os.path.exists(cheat_path):
        R.add('FAIL', 'cheatsheet-file', f'missing {cheat_path}')
    else:
        c = open(cheat_path, encoding='utf-8').read()
        n_h2 = len(re.findall(r'^## ', c, flags=re.M))
        (R.add('PASS', 'cheatsheet-sections', f'{n_h2} H2 sections') if n_h2 >= 8
         else R.add('WARN', 'cheatsheet-sections', f'only {n_h2} H2 sections'))
        for err in lint_tables(c):
            R.add('FAIL', 'cheatsheet-table-lint', err)

    # ---------- PDFs ----------
    pdf_info = {}
    for label, md in (('bank', bank_path), ('cheatsheet', cheat_path), ('rapidfire', rapid_path)):
        pdf = os.path.splitext(md)[0] + '.pdf'
        if not os.path.exists(pdf):
            R.add('FAIL', f'pdf-{label}', f'missing {pdf}')
            continue
        size = os.path.getsize(pdf)
        if size < 10_000:
            R.add('FAIL', f'pdf-{label}', f'too small ({size} bytes)')
            continue
        if FITZ_OK:
            try:
                doc = fitz.open(pdf)
                pages = doc.page_count
                txt = ''.join(doc[i].get_text() for i in range(min(pages, 6)))
                full = ''.join(doc[i].get_text() for i in range(pages))
                pdf_info[label] = {'pages': pages, 'bytes': size}
                if pages < 1 or not txt.strip():
                    R.add('FAIL', f'pdf-{label}', 'empty PDF text')
                elif label == 'bank' and 'PART G' in bank and 'PART G' not in full:
                    R.add('FAIL', f'pdf-{label}', f'{pages} pages but PART G text missing from PDF')
                else:
                    R.add('PASS', f'pdf-{label}', f'{pages} pages, {size / 1024:.0f} KB')
            except Exception as ex:  # noqa: BLE001
                R.add('FAIL', f'pdf-{label}', f'cannot open: {ex}')
        else:
            R.add('PASS', f'pdf-{label}', f'{size / 1024:.0f} KB (PyMuPDF unavailable; pages not checked)')

    # ---------- Report ----------
    print('\n=== VIVA PACK VERIFICATION ===')
    for row in R.rows:
        if row['level'] != 'PASS':
            print(f"[{row['level']}] {row['check']}: {row['detail']}")
    print(f"\nPASS={R.count('PASS')}  WARN={R.count('WARN')}  FAIL={R.count('FAIL')}   "
          f"(PDFs: {pdf_info})")
    out_dir = args.dir or os.path.dirname(os.path.abspath(bank_path))
    report = {'files': {'bank': bank_path, 'cheatsheet': cheat_path, 'rapidfire': rapid_path,
                        'transcripts': transcripts, 'book': book},
              'pdfs': pdf_info, 'summary': {'pass': R.count('PASS'), 'warn': R.count('WARN'),
                                            'fail': R.count('FAIL')}, 'checks': R.rows}
    rp = os.path.join(out_dir, 'verification-report.json')
    json.dump(report, open(rp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('Report:', rp)
    sys.exit(1 if R.count('FAIL') else 0)


if __name__ == '__main__':
    main()
