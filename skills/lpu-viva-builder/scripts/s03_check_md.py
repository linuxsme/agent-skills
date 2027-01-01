"""Step 3 — lint generated viva markdown files before converting to PDF.

Usage:
  python s03_check_md.py "<subject>/ECAP458_Viva_Question_Bank.md" [more.md ...]
  python s03_check_md.py --dir "<subject>"

Checks:
  - Cloud-sync conflict copies matching *_conflict*.md in the folder
  - table rows: consistent column count, no '|' inside inline code in a table cell
  - counts questions ('**Q1.' style), headings (## / ###), tables, code blocks
  - leftover placeholders (TODO, TBD, FIXME, {{...}})
Exit code 1 if any hard error is found.
"""
import argparse
import glob
import os
import re
import sys

CONFLICT_RE = re.compile(r'_(?:conflict|conflicted|copy)\b[^/\\]*\.md$', re.I)
PLACEHOLDER_RE = re.compile(r'\b(TODO|TBD|FIXME|XXX)\b|\{\{[^}]+\}\}')


def check_file(path):
    text = open(path, encoding='utf-8').read()
    lines = text.split('\n')
    errors, warnings = [], []

    # --- tables ---
    table_n = 0
    in_code = False
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith('```'):
            in_code = not in_code
            i += 1
            continue
        if in_code:
            i += 1
            continue
        if lines[i].lstrip().startswith('|'):
            block = []
            while i < len(lines) and lines[i].lstrip().startswith('|'):
                block.append((i + 1, lines[i].strip()))
                i += 1
            table_n += 1
            header_cols = None
            for ln_no, row in block:
                stripped = re.sub(r'`[^`]*`', lambda m: 'x' * len(m.group(0)), row)
                cols = stripped.count('|') - 1 if stripped.endswith('|') else stripped.count('|')
                if header_cols is None:
                    header_cols = cols
                elif cols != header_cols:
                    errors.append(f'line {ln_no}: table row has {cols} cols, header has {header_cols}')
                for m in re.finditer(r'`[^`]*`', row):
                    if '|' in m.group(0):
                        errors.append(f'line {ln_no}: pipe inside inline code in a table cell: {m.group(0)[:60]}')
        else:
            i += 1

    # --- placeholders ---
    for n, ln in enumerate(lines, 1):
        if PLACEHOLDER_RE.search(ln):
            warnings.append(f'line {n}: placeholder-like text: {ln.strip()[:80]}')

    # --- stats ---
    q_count = len(re.findall(r'\*\*Q\d+\.', text))
    q_lines = len(re.findall(r'^\*\*Q\d+\.', text, flags=re.M))
    h2 = [l[3:].strip() for l in lines if l.startswith('## ')]
    h3 = sum(1 for l in lines if l.startswith('### '))
    fences = sum(1 for l in lines if l.strip().startswith('```'))
    if fences % 2:
        errors.append('unbalanced code fences (``` count is odd)')

    print(f'\n== {os.path.basename(path)} ==  {len(lines)} lines, {len(text)/1024:.1f} KB')
    print(f'   questions(**Qn.): {q_count} (at line start: {q_lines}) | tables: {table_n} | '
          f'h3: {h3} | code fences: {fences // 2} | h2 sections: {len(h2)}')
    for h in h2:
        print('   ## ' + h[:90])
    for w in warnings[:15]:
        print('   WARN ' + w)
    if len(warnings) > 15:
        print(f'   ... {len(warnings) - 15} more warnings')
    for e in errors[:30]:
        print('   ERROR ' + e)
    if len(errors) > 30:
        print(f'   ... {len(errors) - 30} more errors')
    return errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='*')
    ap.add_argument('--dir', default=None)
    args = ap.parse_args()
    files = list(args.files)
    if args.dir:
        files += sorted(glob.glob(os.path.join(args.dir, '*.md')))
    if not files:
        sys.exit('No markdown files given.')

    dirs = sorted({os.path.dirname(os.path.abspath(f)) for f in files})
    hard = 0
    for d in dirs:
        for f in sorted(os.listdir(d)):
            if CONFLICT_RE.search(f):
                print(f'WARNING: cloud-sync conflict copy present: {os.path.join(d, f)} '
                      f'-> compare with the main file and remove/restore the real filename.')
    for f in files:
        if not os.path.exists(f):
            print(f'ERROR: missing file {f}')
            hard += 1
            continue
        hard += len(check_file(f))
    print('\nRESULT:', 'OK' if hard == 0 else f'{hard} error(s) to fix')
    sys.exit(1 if hard else 0)


if __name__ == '__main__':
    main()
