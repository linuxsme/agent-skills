"""Step 4 — convert viva markdown files to print-ready A4 PDFs.

Usage:
  python s04_md2pdf.py "<subject>/ECAP458_Viva_Question_Bank.md" [more.md ...]
  python s04_md2pdf.py --dir "<subject>"
  python s04_md2pdf.py --dir DIR --out-dir "<subject>"

Markdown -> HTML (python-markdown, tables/fenced_code) -> PDF via headless Chrome/Edge.
HTML intermediates are kept in <out-dir>/pdf_build/<name>.html (useful for debugging).
Requires: pip install markdown ; Chrome or Edge installed.
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

import markdown

BROWSERS = [
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
]

LIST_RE = re.compile(r'^(\s*)([-*+]|\d+\.)\s+')

CSS = """
@page { size: A4; margin: 13mm 11mm 13mm 11mm; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body {
  font-family: "Segoe UI", "Calibri", "Noto Sans", Arial, sans-serif;
  font-size: 9.6pt; line-height: 1.42; color: #1b1f24; margin: 0;
}
h1 {
  font-size: 20pt; color: #0b3d91; margin: 0 0 8px 0; padding-bottom: 6px;
  border-bottom: 2.5px solid #0b3d91; line-height: 1.2;
}
h2 {
  font-size: 14pt; color: #ffffff; background: #0b3d91; padding: 5px 9px;
  margin: 16px 0 8px 0; border-radius: 3px; page-break-after: avoid;
}
h3 {
  font-size: 12pt; color: #0b3d91; margin: 14px 0 6px 0; padding: 3px 0 3px 8px;
  border-left: 4px solid #2f6fd0; page-break-after: avoid;
}
h4 { font-size: 10.5pt; color: #0b3d91; margin: 10px 0 4px 0; page-break-after: avoid; }
p { margin: 5px 0; orphans: 2; widows: 2; }
strong { color: #0d1b2a; }
a { color: #0b57d0; text-decoration: none; }
hr { border: none; border-top: 1px solid #c9d3e0; margin: 10px 0; }
ul, ol { margin: 4px 0 6px 0; padding-left: 20px; }
li { margin: 2px 0; }
blockquote {
  margin: 6px 0; padding: 4px 10px; border-left: 3px solid #8fb0e0;
  background: #f4f8fd; color: #33414f;
}
code {
  font-family: "Consolas", "Cascadia Mono", "Courier New", monospace;
  font-size: 8.6pt; background: #f1f3f6; padding: 1px 3px; border-radius: 3px;
  word-break: break-word;
}
pre {
  font-family: "Consolas", "Cascadia Mono", "Courier New", monospace;
  font-size: 8.1pt; line-height: 1.32; background: #f6f8fa;
  border: 1px solid #d0d7de; border-radius: 4px; padding: 6px 8px;
  margin: 6px 0; white-space: pre-wrap; word-wrap: break-word;
  page-break-inside: avoid;
}
pre code { background: none; padding: 0; font-size: inherit; word-break: normal; }
table {
  width: 100%; border-collapse: collapse; margin: 6px 0 10px 0;
  font-size: 8.5pt; line-height: 1.35;
}
th, td {
  border: 0.6px solid #b6c2d2; padding: 3px 5px; vertical-align: top;
  text-align: left; overflow-wrap: break-word; word-break: normal;
}
th { background: #e6edf8; color: #0b2a5b; font-weight: 600; white-space: nowrap; }
tr:nth-child(even) td { background: #fafbfd; }
tr { page-break-inside: avoid; }
thead { display: table-header-group; }
table.tight td:first-child { white-space: nowrap; }
td code, th code { font-size: 8pt; }
"""

HTML_TMPL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>{css}</style>
</head>
<body>
{body}
</body>
</html>
"""


def normalize_md(text):
    """python-markdown needs a blank line before a list that follows a paragraph."""
    out, in_fence = [], False
    for ln in text.split('\n'):
        if ln.strip().startswith('```'):
            in_fence = not in_fence
            out.append(ln)
            continue
        if not in_fence and LIST_RE.match(ln) and out:
            prev = out[-1]
            ps = prev.strip()
            if (ps and not LIST_RE.match(prev) and not ps.startswith('|')
                    and not ps.startswith('#') and not ps.startswith('>')):
                out.append('')
        out.append(ln)
    return '\n'.join(out)


def convert(md_path, browser, out_dir=None):
    name = os.path.splitext(os.path.basename(md_path))[0]
    out_dir = out_dir or os.path.dirname(os.path.abspath(md_path))
    build_dir = os.path.join(out_dir, 'pdf_build')
    os.makedirs(build_dir, exist_ok=True)
    text = normalize_md(open(md_path, encoding='utf-8').read())
    body = markdown.markdown(
        text,
        extensions=['tables', 'fenced_code', 'sane_lists', 'md_in_html'],
        output_format='html5',
    )
    body = body.replace('<table>\n<thead>\n<tr>\n<th>#</th>', '<table class="tight">\n<thead>\n<tr>\n<th>#</th>')
    body = body.replace('<table>\n<thead>\n<tr>\n<th>Day</th>', '<table class="tight">\n<thead>\n<tr>\n<th>Day</th>')
    html_path = os.path.join(build_dir, name + '.html')
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(HTML_TMPL.format(title=name, css=CSS, body=body))

    pdf_path = os.path.join(out_dir, name + '.pdf')
    if os.path.exists(pdf_path):
        os.remove(pdf_path)
    profile = tempfile.mkdtemp(prefix='md2pdf_')
    file_url = 'file:///' + os.path.abspath(html_path).replace('\\', '/')
    cmd = [browser, '--headless=new', '--disable-gpu', '--no-first-run',
           '--no-default-browser-check', '--disable-extensions',
           '--user-data-dir=' + profile, '--no-pdf-header-footer',
           '--print-to-pdf=' + os.path.abspath(pdf_path).replace('\\', '/'), file_url]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    if not os.path.exists(pdf_path) or os.path.getsize(pdf_path) < 10_000:
        raise RuntimeError(f'PDF not produced for {md_path}\nstdout: {res.stdout[-600:]}\nstderr: {res.stderr[-600:]}')
    return pdf_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='*')
    ap.add_argument('--dir', default=None)
    ap.add_argument('--out-dir', default=None)
    args = ap.parse_args()
    files = list(args.files)
    if args.dir:
        files += sorted(glob.glob(os.path.join(args.dir, '*.md')))
    files = [os.path.abspath(f) for f in files if os.path.exists(f)]
    if not files:
        sys.exit('No markdown files found.')
    browser = next((b for b in BROWSERS if os.path.exists(b)), None)
    if not browser:
        sys.exit('No Chrome/Edge found for headless PDF printing.')
    print('Browser:', browser)
    for md in files:
        pdf = convert(md, browser, args.out_dir)
        print(f'OK  {os.path.basename(pdf):45s} {os.path.getsize(pdf) / 1024:8.1f} KB')


if __name__ == '__main__':
    main()
