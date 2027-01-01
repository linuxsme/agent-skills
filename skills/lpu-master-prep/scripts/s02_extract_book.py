#!/usr/bin/env python3
"""Step 2 - extract the subject textbook PDF into unit-wise text files.

Usage:
  python s02_extract_book.py --config "<out-dir>/master-config.json"
  python s02_extract_book.py --pdf "<textbook.pdf>" --out-dir "<out-dir>/_work/book" [--force]

Outputs inside book dir (default <out-dir>/_work/book):
  book.txt             cleaned full text, pages separated by form-feed
  units/unitNN.txt     one file per unit
  headings.txt         numbered headings per unit
  endmatter.txt        Summary/Keywords/Self Assessment/Review Questions per unit
  meta.json            pdf path/hash, unit titles, page ranges, engine
  extract-report.json  engine, pages, unit coverage, warnings

Uses pdftotext when available; otherwise falls back to PyMuPDF (pymupdf/fitz).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from common import load_config, now_iso, read_json, write_json

UNIT_LINE_RE = re.compile(r"^\s*Unit[\s\-\u2013:]*0*(\d+)\s*[:\-\u2013.]?\s*(.+?)\s*$", re.I)
HEADING_RE = re.compile(r"^\d+\.\d+(\.\d+)?\s+[A-Za-z]")


def clean_pages(raw: str) -> list[str]:
    pages = raw.replace("\ufffd", "").split("\f")
    out = []
    for page in pages:
        lines = []
        for ln in page.split("\n"):
            st = ln.strip()
            if not st:
                lines.append("")
                continue
            if re.match(r"^LOVELY PROFESSIONAL UNIVERSITY\s*\d*\s*$", st, re.I):
                continue
            if re.match(r"^\d+\s+LOVELY PROFESSIONAL UNIVERSITY\s*$", st, re.I):
                continue
            if re.match(r"^Unit\s+\d+\s*:.*Notes\s*$", st):
                continue
            if re.match(r"^Notes\s+.*Unit\s+\d+\s*:", st):
                continue
            lines.append(st)
        cleaned = []
        for line in lines:
            if line == "" and (not cleaned or cleaned[-1] == ""):
                continue
            cleaned.append(line)
        out.append("\n".join(cleaned))
    return out


def extract_raw_with_pdftotext(pdf: Path, tmp_txt: Path) -> bool:
    exe = shutil.which("pdftotext")
    if not exe:
        return False
    try:
        subprocess.run([exe, "-layout", str(pdf), str(tmp_txt)], check=True,
                       capture_output=True, timeout=600)
        return tmp_txt.exists()
    except Exception:  # noqa: BLE001
        return False


def extract_raw_with_pymupdf(pdf: Path) -> str:
    try:
        import fitz  # type: ignore
    except Exception:
        try:
            import pymupdf as fitz  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise SystemExit(
                "Neither pdftotext nor PyMuPDF is available. Install poppler-utils or: pip install pymupdf"
            ) from exc
    doc = fitz.open(str(pdf))
    try:
        return "\f".join(page.get_text("text") for page in doc)
    finally:
        doc.close()


def find_unit_starts(pages: list[str]) -> tuple[list[tuple[int, int, str]], list[str]]:
    """Find first body page of each unit, tolerating case/hyphen variants and
    misnumbered duplicate headings (mapped to the next expected unit number)."""
    warnings: list[str] = []
    raw: list[tuple[int, int, str]] = []
    for i, page in enumerate(pages):
        raw_lines = page.split("\n")
        first_idx = None
        for j, line in enumerate(raw_lines):
            if line.strip():
                first_idx = j
                break
        if first_idx is None:
            continue
        first = raw_lines[first_idx].strip()
        if first.upper() in {"CONTENT", "CONTENTS"}:
            continue  # table of contents / front matter
        m = UNIT_LINE_RE.match(first)
        if not m:
            continue
        parsed = int(m.group(1))
        title = re.sub(r"\s+", " ", m.group(2)).strip()
        title = re.split(r"\s{2,}|\bCONTENTS?\b", title)[0].strip(" :-\u2013.")
        # Continue a wrapped title when the next physical line is adjacent
        # (no blank line) and does not look like a header/author line.
        if first_idx + 1 < len(raw_lines):
            nxt = raw_lines[first_idx + 1].strip()
            if (nxt and not nxt.upper().startswith(("CONTENT", "OBJECTIVES"))
                    and "UNIVERSITY" not in nxt.upper() and len(nxt) <= 75):
                title = f"{title} {nxt}".strip()
                title = re.sub(r"\s+", " ", title)
        title = re.sub(r"\s+\d+\s*$", "", title).strip(" :-\u2013.")
        if not title or title.isdigit():
            continue
        raw.append((i, parsed, title))

    starts: list[tuple[int, int, str]] = []
    seen_parsed: set[int] = set()
    last_actual = 0
    for page_idx, parsed, title in raw:
        if not starts:
            actual = 1 if parsed == 1 else parsed
            if parsed != 1:
                warnings.append(f"First unit heading numbered {parsed} on page {page_idx + 1}")
        else:
            expected = last_actual + 1
            if parsed == expected:
                actual = parsed
            elif parsed <= last_actual or parsed in seen_parsed:
                actual = expected
                warnings.append(
                    f"Mislabeled/duplicate heading 'Unit {parsed:02d}' on page {page_idx + 1} mapped to Unit {actual:02d}"
                )
            elif parsed > expected:
                actual = parsed
                warnings.append(f"Unit numbering jumps from {last_actual} to {parsed} on page {page_idx + 1}")
            else:
                actual = expected
        seen_parsed.add(parsed)
        last_actual = actual
        starts.append((page_idx, actual, title))
    if len(starts) >= 2:
        return starts, warnings

    # Fallback for textbooks whose unit heading is not on the first body line.
    starts, seen = [], set()
    fallback_re = re.compile(r"^\s*Unit[\s\-\u2013:]*0*(\d+)\s*[:\-\u2013.]?\s*([A-Za-z][^\n]{2,70})\s*$", re.I | re.M)
    for i, page in enumerate(pages):
        if i < 2 or page.lstrip().upper().startswith(("CONTENT", "CONTENTS")):
            continue
        for m in fallback_re.finditer(page[:1600]):
            num = int(m.group(1))
            if num in seen:
                continue
            if not starts or num == starts[-1][1] + 1:
                title = re.sub(r"\s+", " ", m.group(2)).strip(" :-\u2013.")
                title = re.sub(r"\s+\d+\s*$", "", title).strip()
                if title and "CONTENTS" not in title.upper():
                    seen.add(num)
                    starts.append((i, num, title))
                    break
    if starts:
        warnings.append("Used fallback unit-heading detection")
    return starts, warnings


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract LPU textbook PDF into unit text files")
    ap.add_argument("--config", default=None)
    ap.add_argument("--pdf", default=None)
    ap.add_argument("--out-dir", default=None, help="Book extraction output dir (default <out-dir>/_work/book)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--engine", choices=["auto", "pdftotext", "pymupdf"], default="auto",
                    help="PDF text extraction engine (default: auto)")
    args = ap.parse_args()

    cfg = load_config(args.config) if args.config else {}
    pdf_arg = args.pdf or cfg.get("pdf")
    if not pdf_arg:
        raise SystemExit("Provide --config or --pdf.")
    pdf = Path(pdf_arg).expanduser().resolve()
    if not pdf.is_file():
        raise SystemExit(f"Textbook PDF not found: {pdf}")

    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else (
        Path(cfg["out_dir"]) / "_work" / "book" if cfg.get("out_dir") else pdf.parent / "_work" / "book"
    )
    meta_path = out_dir / "meta.json"
    pdf_hash = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if meta_path.exists() and not args.force:
        old = read_json(meta_path) or {}
        if old.get("pdf_sha256") == pdf_hash and old.get("units"):
            unit_files = list((out_dir / "units").glob("unit*.txt"))
            if len(unit_files) == len(old.get("units", [])):
                print(f"Reusing existing extraction: {out_dir} ({len(old['units'])} units, {old.get('pages')} pages)")
                return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    units_dir = out_dir / "units"
    units_dir.mkdir(parents=True, exist_ok=True)
    for old_unit in units_dir.glob("unit*.txt"):
        old_unit.unlink()

    raw_file = out_dir / "raw_pdftotext.txt"
    engine = args.engine
    if args.engine in ("auto", "pdftotext") and extract_raw_with_pdftotext(pdf, raw_file):
        engine = "pdftotext"
        raw = raw_file.read_text(encoding="utf-8", errors="replace")
        raw_file.unlink(missing_ok=True)
    elif args.engine == "pdftotext":
        raise SystemExit("pdftotext engine requested but pdftotext is unavailable or failed.")
    else:
        engine = "pymupdf"
        raw = extract_raw_with_pymupdf(pdf)
    pages = clean_pages(raw)
    if not raw.strip():
        raise SystemExit(f"No text could be extracted from {pdf}. Is it a scanned/image-only PDF?")

    starts, warnings = find_unit_starts(pages)
    meta_units: list[dict] = []
    headings_out, endmatter_out = [], []
    if not starts:
        warnings.append("No 'Unit NN: Title' pages detected; inspect book.txt and use --force after checking format.")
    else:
        for idx, (pg, num, title) in enumerate(starts):
            end = starts[idx + 1][0] if idx + 1 < len(starts) else len(pages)
            body = "\n\n".join(pages[pg:end])
            (units_dir / f"unit{num:02d}.txt").write_text(body, encoding="utf-8", newline="\n")
            meta_units.append({
                "unit": num, "title": title, "start_page": pg + 1, "end_page": end, "chars": len(body),
            })
            headings_out.append(f"\n########## UNIT {num}: {title} ##########")
            seen = set()
            for line in body.split("\n"):
                s = line.strip()
                if HEADING_RE.match(s) and len(s) < 95 and s not in seen:
                    seen.add(s)
                    headings_out.append("H| " + s)
            rq = body.rfind("Review Questions")
            anchor = -1
            for key in ("Keywords", "Summary"):
                pos = body.rfind(key, 0, rq if rq > 0 else len(body))
                if pos > anchor:
                    anchor = pos
            seg = body[anchor:] if rq > 0 and anchor > 0 else ""
            if not seg:
                warnings.append(f"Unit {num}: Review Questions/end-matter section not detected")
            endmatter_out.append(f"\n\n########## UNIT {num} END-MATTER ({len(seg)} chars) ##########\n" + seg)

    book_txt = out_dir / "book.txt"
    book_txt.write_text("\n\f\n".join(pages), encoding="utf-8", newline="\n")
    (out_dir / "headings.txt").write_text("\n".join(headings_out), encoding="utf-8", newline="\n")
    (out_dir / "endmatter.txt").write_text("\n".join(endmatter_out), encoding="utf-8", newline="\n")
    meta = {
        "pdf": str(pdf),
        "pdf_sha256": pdf_hash,
        "pages": len(pages),
        "engine": engine,
        "extracted_at": now_iso(),
        "units": meta_units,
        "warnings": warnings,
    }
    write_json(meta_path, meta)
    write_json(out_dir / "extract-report.json", {
        "ok": bool(meta_units),
        "engine": engine,
        "pages": len(pages),
        "unit_numbers": [u["unit"] for u in meta_units],
        "warnings": warnings,
        "meta": str(meta_path),
    })

    print(f"Book: {pdf.name}  pages={len(pages)}  engine={engine}  units={len(meta_units)}")
    for u in meta_units:
        print(f"  Unit {u['unit']:02d}: {u['title'][:55]:55s} pages {u['start_page']:3d}-{u['end_page']:3d} chars {u['chars']}")
    for w in warnings:
        print("  WARN " + w)
    print(f"Outputs: {out_dir}")
    if not meta_units:
        print("ERROR: no units extracted; content generation cannot proceed safely.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
