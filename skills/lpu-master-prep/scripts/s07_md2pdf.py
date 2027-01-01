#!/usr/bin/env python3
"""Step 7 - convert generated master-pack markdown files to print-ready A4 PDFs.

Usage:
  python s07_md2pdf.py --config "<out-dir>/master-config.json"
  python s07_md2pdf.py "<out-dir>/ECAP453_Exam_MCQ_Bank.md" [more.md ...]
  python s07_md2pdf.py --dir "<out-dir>" --out-dir "<out-dir>"

Markdown -> HTML (python-markdown tables/fenced_code) -> PDF via headless Chrome/Edge/Chromium.
Requires: pip install markdown ; Chrome/Edge/Chromium (or set CHROME_PATH).
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from common import OPTIONAL_OUTPUTS, REQUIRED_OUTPUTS, load_config

BROWSERS = [
    os.environ.get("CHROME_PATH", ""),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
]
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+\.)\s+")

CSS = """
@page { size: A4; margin: 13mm 11mm 13mm 11mm; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: "Segoe UI", "Calibri", "Noto Sans", Arial, sans-serif; font-size: 9.6pt; line-height: 1.42; color: #1b1f24; margin: 0; }
h1 { font-size: 20pt; color: #0b3d91; margin: 0 0 8px 0; padding-bottom: 6px; border-bottom: 2.5px solid #0b3d91; line-height: 1.2; }
h2 { font-size: 14pt; color: #ffffff; background: #0b3d91; padding: 5px 9px; margin: 16px 0 8px 0; border-radius: 3px; page-break-after: avoid; }
h3 { font-size: 12pt; color: #0b3d91; margin: 14px 0 6px 0; padding: 3px 0 3px 8px; border-left: 4px solid #2f6fd0; page-break-after: avoid; }
h4 { font-size: 10.5pt; color: #0b3d91; margin: 10px 0 4px 0; page-break-after: avoid; }
p { margin: 5px 0; orphans: 2; widows: 2; }
strong { color: #0d1b2a; }
a { color: #0b57d0; text-decoration: none; }
hr { border: none; border-top: 1px solid #c9d3e0; margin: 10px 0; }
ul, ol { margin: 4px 0 6px 0; padding-left: 20px; }
li { margin: 2px 0; }
blockquote { margin: 6px 0; padding: 4px 10px; border-left: 3px solid #8fb0e0; background: #f4f8fd; color: #33414f; }
code { font-family: "Consolas", "Cascadia Mono", "Courier New", monospace; font-size: 8.6pt; background: #f1f3f6; padding: 1px 3px; border-radius: 3px; word-break: break-word; }
pre { font-family: "Consolas", "Cascadia Mono", "Courier New", monospace; font-size: 8.1pt; line-height: 1.32; background: #f6f8fa; border: 1px solid #d0d7de; border-radius: 4px; padding: 6px 8px; margin: 6px 0; white-space: pre-wrap; word-wrap: break-word; page-break-inside: avoid; }
pre code { background: none; padding: 0; font-size: inherit; word-break: normal; }
table { width: 100%; border-collapse: collapse; margin: 6px 0 10px 0; font-size: 8.5pt; line-height: 1.35; }
th, td { border: 0.6px solid #b6c2d2; padding: 3px 5px; vertical-align: top; text-align: left; overflow-wrap: break-word; word-break: normal; }
th { background: #e6edf8; color: #0b2a5b; font-weight: 600; white-space: nowrap; }
tr:nth-child(even) td { background: #fafbfd; }
tr { page-break-inside: avoid; }
thead { display: table-header-group; }
table.tight td:first-child { white-space: nowrap; }
td code, th code { font-size: 8pt; }
"""
HTML_TMPL = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>{title}</title><style>{css}</style></head>
<body>
{body}
</body></html>
"""


def normalize_md(text: str) -> str:
    out, in_fence = [], False
    for ln in text.split("\n"):
        if ln.strip().startswith("```"):
            in_fence = not in_fence
            out.append(ln)
            continue
        if not in_fence and LIST_RE.match(ln) and out:
            prev = out[-1]
            ps = prev.strip()
            if (ps and not LIST_RE.match(prev) and not ps.startswith("|")
                    and not ps.startswith("#") and not ps.startswith(">")):
                out.append("")
        out.append(ln)
    return "\n".join(out)


def convert(md_path: Path, browser: str, out_dir: Path | None = None) -> Path:
    try:
        import markdown
    except Exception as exc:  # noqa: BLE001
        raise SystemExit("python-markdown is required: pip install markdown") from exc
    name = md_path.stem
    out = out_dir or md_path.parent
    out.mkdir(parents=True, exist_ok=True)
    build_dir = out / "pdf_build"
    build_dir.mkdir(parents=True, exist_ok=True)
    text = normalize_md(md_path.read_text(encoding="utf-8"))
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists", "md_in_html"], output_format="html5")
    body = body.replace("<table>\n<thead>\n<tr>\n<th>#</th>", '<table class="tight">\n<thead>\n<tr>\n<th>#</th>')
    body = body.replace("<table>\n<thead>\n<tr>\n<th>Day</th>", '<table class="tight">\n<thead>\n<tr>\n<th>Day</th>')
    html_path = build_dir / f"{name}.html"
    html_path.write_text(HTML_TMPL.format(title=name, css=CSS, body=body), encoding="utf-8", newline="\n")
    pdf_path = out / f"{name}.pdf"
    if pdf_path.exists():
        pdf_path.unlink()
    profile = tempfile.mkdtemp(prefix="md2pdf_")
    file_url = "file:///" + str(html_path.resolve()).replace("\\", "/")
    cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
           "--disable-extensions", "--user-data-dir=" + profile, "--no-pdf-header-footer",
           "--print-to-pdf=" + str(pdf_path.resolve()).replace("\\", "/"), file_url]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    if not pdf_path.exists() or pdf_path.stat().st_size < 10_000:
        raise RuntimeError(f"PDF not produced for {md_path}\nstdout: {res.stdout[-600:]}\nstderr: {res.stderr[-600:]}")
    return pdf_path


def find_browser() -> str:
    for b in BROWSERS:
        if b and os.path.exists(b):
            return b
    raise SystemExit("No Chrome/Edge/Chromium found for headless PDF printing. Install one or set CHROME_PATH.")


def main() -> int:
    ap = argparse.ArgumentParser(description="Convert LPU master-pack markdown files to PDF")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--dir", default=None)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--config", default=None)
    args = ap.parse_args()

    files = list(args.files)
    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else None
    if args.config:
        cfg = load_config(args.config)
        out = Path(cfg["out_dir"])
        code = cfg["subject"]
        for tmpl in {**REQUIRED_OUTPUTS, **OPTIONAL_OUTPUTS}.values():
            p = out / tmpl.format(code=code)
            if p.exists():
                files.append(str(p))
        out_dir = out_dir or out
    if args.dir:
        files += sorted(glob.glob(os.path.join(args.dir, "*.md")))
    md_files = [Path(f).expanduser().resolve() for f in files if Path(f).exists()]
    if not md_files:
        raise SystemExit("No markdown files found to convert.")
    browser = find_browser()
    print("Browser:", browser)
    for md in md_files:
        pdf = convert(md, browser, out_dir)
        print(f"OK  {pdf.name:45s} {pdf.stat().st_size / 1024:8.1f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
