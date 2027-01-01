#!/usr/bin/env python3
"""Step 1 - resolve a subject code, locate its textbook PDF, and write master-config.json.

Usage:
  python s01_prepare_subject.py --subject ECAP453 --root "<course-root>" --out-dir "<out-dir>"
  python s01_prepare_subject.py --subject ECAP453 --root "<course-root>" --pdf "<textbook.pdf>"

Layout expectations:
  - Usually <course-root>/<CODE>/<textbook>.pdf or <course-root>/<CODE>/...
  - Also accepts a textbook PDF whose filename contains <CODE> anywhere under
    the root (depth <= 4), e.g. textbooks/7973_ECAP453_....pdf
  - Generated study-pack PDFs (Exam/Viva/MCQ/Theory/Model/Notes/etc.) are ignored.
If more than one plausible textbook is found, pass --pdf explicitly. Never guesses.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from pathlib import Path

from common import OPTIONAL_OUTPUTS, REQUIRED_OUTPUTS, SCHEMA_VERSION, load_config, now_iso, read_json, write_json

SKIP_DIRS = {
    ".git", "__pycache__", "node_modules", "_work", "pdf_build", "transcripts",
    "handwritten-notes", "exam-notes", "pdf_text", "practice", "textbooks copy",
}
GENERATED_TOKENS = (
    "EXAM", "VIVA", "LECTURE", "CHEATSHEET", "RAPIDFIRE", "YOUTUBE",
    "MCQ", "THEORY", "MODEL_PAPER", "MODELPAPER", "NOTES", "SELFTEST", "TEST",
)


def clean_course_name(filename: str, code: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"^\d+[_\-\s]+", "", stem)
    stem = re.sub(rf"(?i)(?<![A-Za-z0-9]){re.escape(code)}(?![A-Za-z0-9])", " ", stem)
    stem = stem.replace("_", " ").replace("-", " ")
    words = [w for w in re.split(r"\s+", stem) if w]
    titled = []
    small = {"and": "and", "or": "or", "of": "of", "the": "the", "to": "to", "in": "in", "for": "for", "a": "a", "an": "an"}
    for i, w in enumerate(words):
        lw = w.lower()
        if i > 0 and lw in small:
            titled.append(lw)
        else:
            titled.append(w.capitalize())
    return " ".join(titled).strip() or code


def is_generated_pdf(name: str) -> bool:
    upper = name.upper()
    return any(tok in upper for tok in GENERATED_TOKENS)


def valid_pdf(path: Path) -> bool:
    try:
        if not path.is_file() or path.stat().st_size < 1000:
            return False
        with path.open("rb") as f:
            return f.read(5) == b"%PDF-"
    except OSError:
        return False


def find_textbook_candidates(root: Path, code: str) -> list[tuple[int, int, Path]]:
    """Return [(score, size, path)] candidates, best first."""
    code_u = code.upper()
    root = root.resolve()
    found: list[tuple[int, int, Path]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_depth = len(Path(dirpath).resolve().relative_to(root).parts)
        dirnames[:] = [
            d for d in dirnames
            if d.lower() not in SKIP_DIRS and not d.startswith(".") and not d.startswith("~")
            and d.lower() not in {x.lower() for x in SKIP_DIRS}
        ]
        if rel_depth >= 4:
            dirnames[:] = []
        for name in filenames:
            if not name.lower().endswith(".pdf") or is_generated_pdf(name):
                continue
            p = Path(dirpath) / name
            if not valid_pdf(p):
                continue
            name_u = name.upper()
            parent_u = p.parent.name.upper()
            in_name = code_u in name_u
            in_parent = parent_u == code_u or parent_u.startswith(code_u + "_") or parent_u.startswith(code_u + "-")
            if not (in_name or in_parent):
                continue
            score = 0
            if in_name:
                score += 100
            if in_parent:
                score += 60
            parts_upper = [x.upper() for x in p.parts]
            if "TEXTBOOKS" in parts_upper or "TEXTBOOK" in parts_upper:
                score += 25
            if "TEXTBOOK" in name_u:
                score += 15
            # Exact folder match next to subject code is the expected layout.
            if parent_u == code_u:
                score += 20
            found.append((score, p.stat().st_size, p))
    found.sort(key=lambda t: (-t[0], -t[1], str(t[2]).lower()))
    return found


def validate_lessons_json(path: Path) -> tuple[bool, str, dict]:
    data = read_json(path)
    if not isinstance(data, list) or not data:
        return False, "not a non-empty list of units", {}
    units = 0
    lectures = 0
    urls = []
    for unit in data:
        if not isinstance(unit, dict) or not isinstance(unit.get("lectures"), list):
            return False, "unit entry missing lectures list", {}
        units += 1
        for lec in unit["lectures"]:
            if not isinstance(lec, dict) or not str(lec.get("url", "")).startswith("https://www.youtube.com/watch?v="):
                return False, "lecture entry has invalid YouTube URL", {}
            lectures += 1
            urls.append(lec["url"])
    if not lectures:
        return False, "no lecture links found", {}
    return True, "ok", {"units": units, "lectures": lectures, "unique_urls": len(set(urls))}


def find_existing_links(root: Path, pdf: Path, out_dir: Path, code: str) -> Path | None:
    needle = f"{code}_youtube_lessons.json".lower()
    candidates: list[Path] = []
    for p in (out_dir / needle, pdf.parent / needle, pdf.parent.parent / needle):
        if p.is_file():
            candidates.append(p)
    if not candidates:
        root = root.resolve()
        for dirpath, dirnames, filenames in os.walk(root):
            rel_depth = len(Path(dirpath).resolve().relative_to(root).parts)
            dirnames[:] = [
                d for d in dirnames
                if d.lower() not in SKIP_DIRS and not d.startswith(".") and not d.startswith("~")
                and d.lower() not in {x.lower() for x in SKIP_DIRS}
            ]
            if rel_depth >= 4:
                dirnames[:] = []
            for name in filenames:
                if name.lower() == needle:
                    candidates.append(Path(dirpath) / name)
    if not candidates:
        return None
    # Prefer out_dir, then textbook folder, then the most recently modified file.
    unique = []
    seen = set()
    for p in candidates:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            unique.append(rp)
    unique.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return unique[0]


def main() -> int:
    ap = argparse.ArgumentParser(description="Resolve LPU subject inputs and write master-config.json")
    ap.add_argument("--subject", required=True, help="Subject/course code, e.g. ECAP453")
    ap.add_argument("--root", default=os.environ.get("LPU_COURSE_ROOT", os.getcwd()),
                    help="Course root folder containing subject folders/textbook PDFs")
    ap.add_argument("--pdf", default=None, help="Explicit textbook PDF path (overrides discovery)")
    ap.add_argument("--course-name", default=None, help="Optional human-readable course name")
    ap.add_argument("--out-dir", default=None, help="Output folder (default: <root>/<CODE>_master_prep)")
    ap.add_argument("--links-json", default=None, help="Existing <CODE>_youtube_lessons.json to reuse")
    ap.add_argument("--allow-existing-outputs", action="store_true",
                    help="Allow using an existing folder that already has generated pack files")
    args = ap.parse_args()

    code = args.subject.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{2,15}", code):
        raise SystemExit(f"Invalid subject code: {args.subject!r}. Use letters/digits only, e.g. ECAP453.")

    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"Course root is not a directory: {root}")

    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else root / f"{code}_master_prep"
    config_path = out_dir / "master-config.json"
    existing_cfg = load_config(config_path) if config_path.exists() else None

    if args.pdf:
        pdf = Path(args.pdf).expanduser().resolve()
        if not valid_pdf(pdf):
            raise SystemExit(f"Not a readable PDF (or too small): {pdf}")
    else:
        candidates = find_textbook_candidates(root, code)
        if not candidates:
            raise SystemExit(
                f"No textbook PDF found for {code} under {root}. Expected <CODE>/<book>.pdf "
                f"or a PDF filename containing {code}; pass --pdf explicitly if it is elsewhere."
            )
        top_score = candidates[0][0]
        top = [c for c in candidates if c[0] == top_score]
        if len(top) > 1:
            listing = "\n".join(f"  - {c[2]}" for c in candidates[:10])
            raise SystemExit(
                f"Multiple textbook PDF candidates found for {code}; pass --pdf explicitly:\n{listing}"
            )
        pdf = candidates[0][2]

    if config_path.exists():
        cfg = existing_cfg or {}
        if cfg.get("subject") != code:
            raise SystemExit(f"{config_path} belongs to subject {cfg.get('subject')!r}, not {code!r}.")
        if Path(cfg.get("pdf", "")) != pdf and args.pdf:
            raise SystemExit(
                f"{config_path} already uses PDF {cfg.get('pdf')}; refusing to silently switch to {pdf}. "
                "Use a new --out-dir or remove the old config explicitly."
            )
    out_dir.mkdir(parents=True, exist_ok=True)

    paths = {key: out_dir / tmpl.format(code=code) for key, tmpl in {**REQUIRED_OUTPUTS, **OPTIONAL_OUTPUTS}.items()}
    existing_finals = sorted(p.name for p in paths.values() if p.exists())
    if existing_finals and not config_path.exists() and not args.allow_existing_outputs:
        raise SystemExit(
            "Output folder already contains generated pack files: " + ", ".join(existing_finals) +
            ". Use a new --out-dir (recommended) or pass --allow-existing-outputs when intentionally updating."
        )

    if args.links_json:
        links_json = Path(args.links_json).expanduser().resolve()
    elif existing_cfg and existing_cfg.get("links_json") and Path(existing_cfg["links_json"]).exists():
        links_json = Path(existing_cfg["links_json"])
    else:
        links_json = find_existing_links(root, pdf, out_dir, code)
    links_info = {}
    if links_json:
        ok, reason, stats = validate_lessons_json(links_json)
        if not ok:
            raise SystemExit(f"Invalid lessons JSON {links_json}: {reason}")
        links_info = stats

    course_name = args.course_name.strip() if args.course_name else (
        (existing_cfg or {}).get("course_name") or clean_course_name(pdf.name, code)
    )
    sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
    ts = now_iso()
    cfg = {
        "schema": SCHEMA_VERSION,
        "subject": code,
        "course_name": course_name,
        "root": str(root),
        "pdf": str(pdf),
        "pdf_sha256": sha,
        "pdf_bytes": pdf.stat().st_size,
        "out_dir": str(out_dir),
        "links_json": str(links_json) if links_json else None,
        "links_summary": links_info,
        "created_at": (existing_cfg or {}).get("created_at", ts),
        "updated_at": ts,
    }
    write_json(config_path, cfg)

    print(f"Subject: {code} - {course_name}")
    print(f"Textbook: {pdf}")
    print(f"Output: {out_dir}")
    print(f"Config: {config_path}")
    if links_json:
        print(f"Existing LMS links: {links_json} ({links_info.get('units')} units, {links_info.get('lectures')} lectures)")
    else:
        print("Existing LMS links: none found (open the subject Online Videos page and run s03 with --session)")
    if existing_finals:
        print("Existing pack files present (resume mode; do not overwrite without user approval): " + ", ".join(existing_finals))
    return 0


if __name__ == "__main__":
    sys.exit(main())
