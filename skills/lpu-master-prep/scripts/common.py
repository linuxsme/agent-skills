"""Shared helpers for the LPU Master Prep skill scripts.

Keep this module dependency-free (Python standard library only) so every
deterministic step can run before optional PDF/Chrome packages are installed.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = "lpu-master-prep/1"

REQUIRED_OUTPUTS = {
    "viva_bank": "{code}_Viva_Question_Bank.md",
    "viva_cheatsheet": "{code}_Viva_CheatSheet.md",
    "rapidfire": "{code}_RapidFire_100.md",
    "exam_mcq": "{code}_Exam_MCQ_Bank.md",
    "exam_theory": "{code}_Exam_Theory_Bank.md",
}
OPTIONAL_OUTPUTS = {
    "model_papers": "{code}_Exam_Model_Papers.md",
}

PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME|XXX)\b|\{\{[^}]+\}\}")
YOUTUBE_URL_RE = re.compile(
    r"https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)[A-Za-z0-9_-]{11}"
)


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path: str | os.PathLike, default=None):
    p = Path(path)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path: str | os.PathLike, data) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def load_config(path: str | os.PathLike) -> dict:
    p = Path(path)
    if not p.exists():
        raise SystemExit(f"Config file not found: {p}")
    cfg = read_json(p)
    if not isinstance(cfg, dict):
        raise SystemExit(f"Invalid config JSON: {p}")
    if not cfg.get("subject") or not cfg.get("out_dir"):
        raise SystemExit(f"Config missing subject/out_dir: {p}")
    return cfg


def master_paths(code: str, out_dir: str | os.PathLike) -> dict:
    """Return the master output paths keyed by logical name."""
    out = Path(out_dir)
    paths = {}
    for key, tmpl in {**REQUIRED_OUTPUTS, **OPTIONAL_OUTPUTS}.items():
        paths[key] = out / tmpl.format(code=code)
    paths["book_dir"] = out / "_work" / "book"
    paths["transcripts_dir"] = out / "transcripts"
    paths["translation_manifest"] = paths["transcripts_dir"] / "translation-manifest.json"
    paths["fetch_report"] = paths["transcripts_dir"] / "fetch-report.json"
    paths["verification_report"] = out / "verification-report.json"
    paths["lessons_json"] = out / f"{code}_youtube_lessons.json"
    paths["lessons_md"] = out / f"{code}_youtube_lessons.md"
    paths["links_txt"] = out / "links.txt"
    return paths


def devanagari_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    dev = sum(1 for c in letters if "\u0900" <= c <= "\u097F")
    return dev / len(letters)


def placeholder_lines(text: str) -> list[str]:
    hits = []
    for idx, line in enumerate(text.split("\n"), start=1):
        if PLACEHOLDER_RE.search(line):
            hits.append(f"line {idx}: placeholder-like text: {line.strip()[:90]}")
    return hits


def lint_tables(text: str) -> list[str]:
    """Lint markdown tables: consistent column counts and no pipes in inline code."""
    errors: list[str] = []
    lines = text.split("\n")
    i = 0
    in_fence = False
    while i < len(lines):
        raw = lines[i]
        if raw.strip().startswith("```"):
            in_fence = not in_fence
            i += 1
            continue
        if in_fence:
            i += 1
            continue
        if raw.lstrip().startswith("|"):
            block = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                block.append((i + 1, lines[i].strip()))
                i += 1
            header_cols = None
            for line_no, row in block:
                stripped = re.sub(r"`[^`]*`", lambda m: "x" * len(m.group(0)), row)
                cols = stripped.count("|") - 1 if stripped.endswith("|") else stripped.count("|")
                if header_cols is None:
                    header_cols = cols
                elif cols != header_cols:
                    errors.append(f"line {line_no}: table row has {cols} cols, header has {header_cols}")
                for match in re.finditer(r"`[^`]*`", row):
                    if "|" in match.group(0):
                        errors.append(
                            f"line {line_no}: pipe inside inline code in a table cell: {match.group(0)[:60]}"
                        )
        else:
            i += 1
    return errors


def books_unit_numbers(book_dir: str | os.PathLike) -> list[int]:
    units_dir = Path(book_dir) / "units"
    if not units_dir.is_dir():
        return []
    nums = []
    for f in units_dir.iterdir():
        m = re.match(r"unit(\d+)\.txt$", f.name)
        if m:
            nums.append(int(m.group(1)))
    return sorted(nums)


def translation_problems(text: str, entry: dict, source_chars: int | None = None) -> tuple[list[str], dict]:
    """Validate an English translation markdown file for one Hindi lecture."""
    problems: list[str] = []
    vid = str(entry.get("id", ""))
    n = int(entry.get("n", 0) or 0)
    low = text.lower()
    if not vid or vid not in text:
        problems.append("video id/URL missing")
    if n and not re.search(rf"(?i)\bvideo\s+0*{n}\b", text):
        problems.append(f"Video {n:02d} heading missing")
    if "hindi" not in low:
        problems.append("Hindi source note missing")
    if "translat" not in low:
        problems.append("translation note missing")
    dev = devanagari_ratio(text)
    if dev > 0.10:
        problems.append(f"still contains Devanagari text (ratio {dev:.2f})")
    hits = placeholder_lines(text)
    if hits:
        problems.append("placeholder text present")
    chars = len(re.sub(r"\s+", " ", text).strip())
    if chars < 150:
        problems.append(f"translation too short ({chars} chars)")
    if source_chars and chars < max(120, int(source_chars * 0.12)):
        problems.append(
            f"translation looks incomplete ({chars} chars vs source {source_chars}, below 12% ratio)"
        )
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip() and not p.strip().startswith("#")]
    if len(paragraphs) < 1:
        problems.append("no translated body paragraphs")
    elif source_chars and source_chars > 1500 and len(paragraphs) < 2:
        problems.append("expected multiple translated paragraphs")
    stats = {"chars": chars, "devanagari_ratio": round(dev, 4), "paragraphs": len(paragraphs)}
    return problems, stats


def split_question_blocks(text: str, prefix: str = "Q") -> list[dict]:
    """Parse simple blocks that start with **Q N.M.** / **Q N.M..** or ### Q N.M.

    Returns list of {unit, number, heading, body, line}.
    """
    pattern = re.compile(rf"^\*\*{prefix}\s*(\d+)\.(\d+)\.?\*\*", re.M)
    matches = list(pattern.finditer(text))
    blocks = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        # stop at next H1/H2 section heading
        nxt = re.search(r"^#{1,2}\s+", text[m.end():end], flags=re.M)
        if nxt:
            end = m.end() + nxt.start()
        blocks.append(
            {
                "unit": int(m.group(1)),
                "number": int(m.group(2)),
                "line": text[: m.start()].count("\n") + 1,
                "head": m.group(0),
                "body": text[m.end():end],
            }
        )
    return blocks
