#!/usr/bin/env python3
"""Step 8 - deterministic verification of a complete LPU master preparation pack.

Usage:
  python s08_verify_master_pack.py --config "<out-dir>/master-config.json"
  python s08_verify_master_pack.py --dir "<out-dir>" --code ECAP453

Checks structure, coverage, translations, MCQ answers, 10-mark model answers,
tables/placeholders, lesson-link artifacts, and PDF sanity. This is a structural
and format QA gate; it does not fact-check every sentence (use the independent
review prompt for content review). Writes verification-report.json and exits 1
if any FAIL is found.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from common import (
    OPTIONAL_OUTPUTS, REQUIRED_OUTPUTS, books_unit_numbers, devanagari_ratio,
    lint_tables, load_config, master_paths, placeholder_lines, read_json,
    translation_problems, write_json,
)

try:
    import fitz  # type: ignore
    FITZ_OK = True
except Exception:  # noqa: BLE001
    FITZ_OK = False


class Result:
    def __init__(self):
        self.rows = []

    def add(self, level: str, check: str, detail: str):
        self.rows.append({"level": level, "check": check, "detail": detail})

    def count(self, level: str) -> int:
        return sum(1 for r in self.rows if r["level"] == level)


def common_md_checks(R: Result, label: str, text: str):
    for err in lint_tables(text):
        R.add("FAIL", f"{label}-table", err)
    fences = sum(1 for line in text.split("\n") if line.strip().startswith("```"))
    if fences % 2:
        R.add("FAIL", f"{label}-fences", "unbalanced code fences (``` count is odd)")
    hits = placeholder_lines(text)
    if hits:
        R.add("FAIL", f"{label}-placeholder", "; ".join(hits[:3]))


def body_after_heading(text: str, m: re.Match) -> str:
    rest = text[m.end():]
    next_h = re.search(r"^#{1,3}\s+", rest, flags=re.M)
    return rest[: next_h.start()] if next_h else rest


def check_viva(R: Result, md: dict, code: str, book_units: list[int], index: list[dict], transcripts: Path, min_video_q: int):
    bank = md["viva_bank"]
    if not bank:
        return
    if code and code not in bank[:5000]:
        R.add("FAIL", "viva-code", f"course code {code} missing from bank header")
    for part in ("PART A", "PART B", "PART E", "PART F"):
        R.add("PASS" if part in bank else "FAIL", f"viva-{part}", "present" if part in bank else "section missing")
    for part in ("PART C", "PART D"):
        R.add("PASS" if part in bank else "WARN", f"viva-{part}", "present" if part in bank else "optional section missing")

    unit_nums = sorted(int(x) for x in re.findall(r"^### UNIT (\d+)", bank, flags=re.M))
    R.add("PASS" if unit_nums else "FAIL", "viva-units", f"unit sections: {unit_nums}")
    if book_units:
        missing = [u for u in book_units if u not in unit_nums]
        R.add("FAIL" if missing else "PASS", "viva-units-coverage",
              f"missing book units: {missing}" if missing else f"all {len(book_units)} book units covered")
        extra = sorted(set(unit_nums) - set(book_units))
        if extra:
            R.add("WARN", "viva-units-extra", f"unit sections not in textbook extract: {extra}")
    total_q = len(re.findall(r"\*\*Q\d+\.", bank))
    R.add("PASS" if total_q > 0 else "FAIL", "viva-questions", f"{total_q} questions (**Qn. style)")

    good = [e for e in index if isinstance(e, dict) and not e.get("error")]
    if good:
        if "PART G" not in bank:
            R.add("FAIL", "viva-PART-G", "PART G missing while transcript index has videos")
        for e in good:
            n, vid = int(e.get("n", 0) or 0), str(e.get("id", ""))
            m = re.search(rf"^### Video 0*{n}\b.*$", bank, flags=re.M)
            if not m:
                R.add("FAIL", f"viva-video-{n:02d}", f'no "### Video {n:02d}" section')
                continue
            sec = body_after_heading(bank, m)
            problems = []
            if vid not in sec:
                problems.append("video id/URL missing")
            if f"{n:02d}_{vid}" not in sec:
                problems.append("transcript filename reference missing")
            qn = len(re.findall(r"\*\*Q\d+\.", sec))
            if qn < min_video_q:
                problems.append(f"only {qn} questions (< {min_video_q})")
            needs_translation = bool(e.get("needs_translation") or e.get("devanagari"))
            if needs_translation:
                if "hindi" not in sec.lower():
                    problems.append("Hindi translation note missing")
                if f"{n:02d}_{vid}_EN.md" not in sec:
                    problems.append("English translation filename missing")
            if problems:
                R.add("FAIL", f"viva-video-{n:02d}", "; ".join(problems))
            else:
                R.add("PASS", f"viva-video-{n:02d}", f"{qn} Q, {str(e.get('title', ''))[:50]}")


def check_cheatsheets(R: Result, md: dict):
    cheat = md["viva_cheatsheet"]
    if cheat:
        n_h2 = len(re.findall(r"^## ", cheat, flags=re.M))
        R.add("PASS" if n_h2 >= 8 else "WARN", "viva-cheatsheet-sections", f"{n_h2} H2 sections")
    rapid = md["rapidfire"]
    if rapid:
        nums = {int(x) for x in re.findall(r"^\|\s*(\d+)\s*\|", rapid, flags=re.M)}
        missing = [i for i in range(1, 101) if i not in nums]
        R.add("FAIL" if missing else "PASS", "rapidfire-100",
              f"missing numbered rows: {missing[:20]}" if missing else "questions 1..100 present")
        R.add("PASS" if ("trap" in rapid.lower() or "bonus" in rapid.lower()) else "WARN",
              "rapidfire-traps", "trap/bonus section present")


MCQ_BLOCK_RE = re.compile(r"^\*\*Q\s*(\d+)\.(\d+)\.?\*\*", re.M)
UNIT_H2_RE = re.compile(r"^#{1,2}\s*Unit\s+(\d+)\b.*$", re.M | re.I)
OPTION_RE = re.compile(r"^\s*[-*]\s*\*\*([A-D])[.)]\*\*\s*(.+?)\s*$", re.M)
ANSWER_RE = re.compile(r"^\s*\*\*Answer:\*\*\s*\(?([A-D])\)?\b", re.M)
EXPL_RE = re.compile(r"^\s*\*\*Explanation:\*\*\s*(.*)$", re.M)


def check_exam_mcq(R: Result, text: str | None, code: str, book_units: list[int], min_per_unit: int):
    if text is None:
        R.add("FAIL", "exam-mcq-file", "missing Exam MCQ Bank")
        return
    if code and code not in text[:5000]:
        R.add("FAIL", "exam-mcq-code", f"course code {code} missing from header")
    unit_heads = [(m.start(), int(m.group(1))) for m in UNIT_H2_RE.finditer(text)]
    heading_units = {u for _, u in unit_heads}
    matches = list(MCQ_BLOCK_RE.finditer(text))
    if not matches:
        R.add("FAIL", "exam-mcq-format", "no **Q<unit>.<n>.** blocks found")
        return
    counts: dict[int, int] = {}
    problems: list[str] = []
    stems: dict[str, str] = {}
    for i, m in enumerate(matches):
        unit, num = int(m.group(1)), int(m.group(2))
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        hm = re.search(r"^#{1,2}\s+", text[m.end():end], flags=re.M)
        if hm:
            end = m.end() + hm.start()
        body = text[m.end():end]
        line_no = text[: m.start()].count("\n") + 1
        loc = f"Q{unit}.{num} (line {line_no})"
        # Context must be under the matching Unit heading.
        prev_units = [u for pos, u in unit_heads if pos < m.start()]
        if unit not in heading_units:
            problems.append(f"{loc}: no '## Unit {unit}' heading")
        elif not prev_units or prev_units[-1] != unit:
            problems.append(f"{loc}: appears under Unit {prev_units[-1] if prev_units else '?'} heading")
        counts[unit] = counts.get(unit, 0) + 1

        stem = re.split(r"^\s*[-*]\s*\*\*[A-D][.)]\*\*", body, maxsplit=1, flags=re.M)[0].strip()
        if len(re.sub(r"\s+", " ", stem)) < 10:
            problems.append(f"{loc}: question stem missing/too short")
        key = re.sub(r"[^a-z0-9]+", " ", stem.lower()).strip()
        if key:
            if key in stems:
                problems.append(f"{loc}: duplicate question stem (also {stems[key]})")
            else:
                stems[key] = f"Q{unit}.{num}"

        opts = {letter: val.strip() for letter, val in OPTION_RE.findall(body)}
        for letter in "ABCD":
            if letter not in opts or len(opts[letter]) < 1:
                problems.append(f"{loc}: option {letter} missing/empty")
        if len(opts) == 4 and len({re.sub(r'\s+', ' ', v.lower()).strip() for v in opts.values()}) < 4:
            problems.append(f"{loc}: duplicate option text")
        ans = ANSWER_RE.search(body)
        if not ans:
            problems.append(f"{loc}: **Answer:** missing")
        else:
            letter = ans.group(1)
            if letter not in opts:
                problems.append(f"{loc}: answer {letter} has no matching option")
        expl = EXPL_RE.search(body)
        if not expl or len(expl.group(1).strip()) < 15:
            # allow explanation on the following line
            tail = body[expl.end():].strip() if expl else ""
            if len(tail) < 15:
                problems.append(f"{loc}: **Explanation:** missing/too short")
    if problems:
        for p in problems[:25]:
            R.add("FAIL", "exam-mcq-format", p)
        if len(problems) > 25:
            R.add("FAIL", "exam-mcq-format", f"... {len(problems) - 25} more format problems")
    else:
        R.add("PASS", "exam-mcq-format", f"{len(matches)} MCQs with options, answer, explanation")
    for u in book_units:
        c = counts.get(u, 0)
        if c < min_per_unit:
            R.add("FAIL", f"exam-mcq-unit-{u}", f"only {c} MCQs (< {min_per_unit})")
        else:
            R.add("PASS", f"exam-mcq-unit-{u}", f"{c} MCQs")
    if not book_units:
        R.add("WARN", "exam-mcq-units", "no textbook units available for coverage comparison")


THEORY_BLOCK_RE = re.compile(r"^###\s+Q(\d+)\.(\d+)\.?\s+(.+?)\s*$", re.M)
THEORY_UNIT_RE = re.compile(r"^#{1,2}\s*UNIT\s+(\d+)\b.*$", re.M | re.I)
ANSWER_PART_RE = re.compile(
    r"(?im)^\s*\*\*(Definition|Diagram|Formula|Key points|Key Points|Steps|Example|Comparison|Table|Conclusion|Algorithm|Working|Solution|Procedure|Note)\b"
)


def check_exam_theory(R: Result, text: str | None, code: str, book_units: list[int],
                      min_per_unit: int, min_chars: int, min_parts: int):
    if text is None:
        R.add("FAIL", "exam-theory-file", "missing Exam Theory Bank")
        return
    if code and code not in text[:5000]:
        R.add("FAIL", "exam-theory-code", f"course code {code} missing from header")
    unit_heads = [(m.start(), int(m.group(1))) for m in THEORY_UNIT_RE.finditer(text)]
    heading_units = {u for _, u in unit_heads}
    matches = list(THEORY_BLOCK_RE.finditer(text))
    if not matches:
        R.add("FAIL", "exam-theory-format", "no '### Q<unit>.<n>. <question>' blocks found")
        return
    counts: dict[int, int] = {}
    problems: list[str] = []
    for i, m in enumerate(matches):
        unit, num, question = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        hm = re.search(r"^#{1,2}\s+", text[m.end():end], flags=re.M)
        if hm:
            end = m.end() + hm.start()
        body = text[m.end():end]
        line_no = text[: m.start()].count("\n") + 1
        loc = f"Q{unit}.{num} (line {line_no})"
        prev_units = [u for pos, u in unit_heads if pos < m.start()]
        if unit not in heading_units:
            problems.append(f"{loc}: no UNIT {unit} heading")
        elif not prev_units or prev_units[-1] != unit:
            problems.append(f"{loc}: appears under UNIT {prev_units[-1] if prev_units else '?'} heading")
        counts[unit] = counts.get(unit, 0) + 1
        if len(question) < 10:
            problems.append(f"{loc}: question text too short")
        plain = re.sub(r"\s+", " ", body).strip()
        if len(plain) < min_chars:
            problems.append(f"{loc}: model answer too short ({len(plain)} chars < {min_chars})")
        parts = {m2.group(1).lower() for m2 in ANSWER_PART_RE.finditer(body)}
        if len(parts) < min_parts:
            problems.append(f"{loc}: only {len(parts)} labelled answer parts ({sorted(parts)}) < {min_parts}")
        if placeholder_lines(body):
            problems.append(f"{loc}: placeholder text in model answer")
    if problems:
        for p in problems[:25]:
            R.add("FAIL", "exam-theory-format", p)
        if len(problems) > 25:
            R.add("FAIL", "exam-theory-format", f"... {len(problems) - 25} more format problems")
    else:
        R.add("PASS", "exam-theory-format", f"{len(matches)} 10-mark model answers validated")
    for u in book_units:
        c = counts.get(u, 0)
        if c < min_per_unit:
            R.add("FAIL", f"exam-theory-unit-{u}", f"only {c} 10-mark questions (< {min_per_unit})")
        else:
            R.add("PASS", f"exam-theory-unit-{u}", f"{c} 10-mark questions")


def check_links_and_transcripts(R: Result, out: Path, code: str, transcripts: Path,
                                min_video_q: int) -> tuple[list[int], list[dict] | None]:
    book_dir = out / "_work" / "book"
    book_units = books_unit_numbers(book_dir)
    meta = read_json(book_dir / "meta.json", {}) or {}
    if not book_units and meta.get("units"):
        book_units = sorted(int(u["unit"]) for u in meta["units"] if "unit" in u)
    if book_units:
        R.add("PASS", "book-units", f"{len(book_units)} textbook units extracted")
    else:
        R.add("FAIL", "book-units", "no extracted textbook units (_work/book/units)")

    lessons_json = out / f"{code}_youtube_lessons.json"
    links_txt = out / "links.txt"
    lesson_urls = []
    if not lessons_json.exists():
        R.add("FAIL", "lessons-json", f"missing {lessons_json}")
    else:
        data = read_json(lessons_json)
        if not isinstance(data, list) or not data:
            R.add("FAIL", "lessons-json", "invalid/empty lessons JSON")
        else:
            bad = []
            for u in data:
                if not isinstance(u, dict) or not isinstance(u.get("lectures"), list) or not u["lectures"]:
                    bad.append(f"unit {u.get('unit') if isinstance(u, dict) else '?'} empty/invalid")
                    continue
                for lec in u["lectures"]:
                    url = str(lec.get("url", "")) if isinstance(lec, dict) else ""
                    if not re.fullmatch(r"https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)[A-Za-z0-9_-]{11}", url):
                        bad.append(f"unit {u.get('unit')} bad URL {url!r}")
                    lesson_urls.append(url)
            if bad:
                R.add("FAIL", "lessons-json", "; ".join(bad[:5]))
            elif len(set(lesson_urls)) != len(lesson_urls):
                R.add("FAIL", "lessons-json", f"duplicate URLs: {len(lesson_urls)} rows, {len(set(lesson_urls))} unique")
            else:
                R.add("PASS", "lessons-json", f"{len(data)} units, {len(lesson_urls)} unique lectures")
    if not links_txt.exists():
        R.add("FAIL", "links-txt", "missing links.txt")
    else:
        text = links_txt.read_text(encoding="utf-8")
        ids_in_links = []
        for line in text.split("\n"):
            body = line.split("#", 1)[0].strip()
            if not body:
                continue
            for tok in body.split():
                m = re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})", tok)
                if m:
                    ids_in_links.append(m.group(1))
        if not ids_in_links:
            R.add("FAIL", "links-txt", "no YouTube URLs found")
        elif len(set(ids_in_links)) != len(ids_in_links):
            R.add("FAIL", "links-txt", "duplicate URLs in links.txt")
        else:
            R.add("PASS", "links-txt", f"{len(ids_in_links)} unique URLs")
        missing_from_txt = [u for u in lesson_urls if u.split("v=")[-1] not in set(ids_in_links)]
        if lesson_urls and missing_from_txt:
            R.add("FAIL", "links-txt-coverage", f"{len(missing_from_txt)} lesson URLs missing from links.txt")

    idx_path = transcripts / "_index.json"
    if not idx_path.exists():
        R.add("FAIL", "transcripts-index", f"missing {idx_path}")
        return book_units, None
    index = read_json(idx_path, [])
    if not isinstance(index, list):
        R.add("FAIL", "transcripts-index", "invalid JSON list")
        return book_units, None
    good = [e for e in index if isinstance(e, dict) and not e.get("error")]
    errs = [e for e in index if isinstance(e, dict) and e.get("error")]
    R.add("PASS" if good else "FAIL", "transcripts-index",
          f"{len(good)} fetched videos, {len(errs)} error entries")
    for e in errs:
        R.add("WARN", f"transcript-error-{e.get('id')}", str(e.get("error"))[:120])

    report = read_json(transcripts / "fetch-report.json", {}) or {}
    if report:
        if report.get("pending"):
            R.add("FAIL", "transcripts-pending", f"{len(report['pending'])} unfetched pending videos")
        else:
            R.add("PASS", "transcripts-pending", "no pending videos in fetch report")
        if report.get("rate_limited") and report.get("pending"):
            R.add("FAIL", "transcripts-rate-limit", f"fetch was rate limited with pending videos: {str(report.get('rate_limit_message', ''))[:100]}")
        elif report.get("rate_limited"):
            R.add("WARN", "transcripts-rate-limit", "previous fetch reported rate limit, but no pending videos remain")
    else:
        R.add("WARN", "transcripts-report", "fetch-report.json missing; pending state inferred from links/index comparison")

    if lesson_urls:
        index_ids = {str(e.get("id")) for e in index if isinstance(e, dict)}
        missing_index = [u.split("v=")[-1] for u in lesson_urls if u.split("v=")[-1] not in index_ids]
        if missing_index:
            R.add("FAIL", "transcripts-coverage", f"{len(missing_index)} lesson links have no transcript/error entry: {missing_index[:5]}")
        else:
            R.add("PASS", "transcripts-coverage", f"all {len(lesson_urls)} lesson links have an index entry")

    manifest = read_json(transcripts / "translation-manifest.json")
    if manifest is None:
        R.add("WARN", "translation-manifest", "translation-manifest.json missing (direct translation validation still runs)")
    elif not manifest.get("complete", False):
        R.add("FAIL", "translation-manifest", f"incomplete: missing={manifest.get('missing')} invalid={manifest.get('invalid')}")
    else:
        R.add("PASS", "translation-manifest", f"{manifest.get('needs_translation', 0)} Hindi translations complete")

    needs_total = ok_total = 0
    for e in good:
        n, vid = int(e.get("n", 0) or 0), str(e.get("id", ""))
        plain = transcripts / f"{n:02d}_{vid}.plain.txt"
        if not plain.exists() or plain.stat().st_size == 0:
            R.add("FAIL", f"transcript-{n:02d}", f"missing/empty plain transcript {plain.name}")
        if not (e.get("needs_translation") or e.get("devanagari")):
            continue
        needs_total += 1
        target = transcripts / "english" / f"{n:02d}_{vid}_EN.md"
        if not target.exists():
            R.add("FAIL", f"translation-{n:02d}", f"missing English translation {target.name}")
            continue
        text = target.read_text(encoding="utf-8", errors="replace")
        source_chars = plain.stat().st_size if plain.exists() else e.get("chars")
        probs, _stats = translation_problems(text, e, source_chars)
        if probs:
            R.add("FAIL", f"translation-{n:02d}", "; ".join(probs))
        else:
            ok_total += 1
            R.add("PASS", f"translation-{n:02d}", f"English translation valid ({len(text)} chars)")
    if needs_total:
        R.add("PASS" if ok_total == needs_total else "FAIL", "translations-summary",
              f"{ok_total}/{needs_total} Hindi lectures translated and valid")
    else:
        R.add("PASS", "translations-summary", "no Hindi lectures requiring translation")
    return book_units, index


def check_pdfs(R: Result, out: Path, code: str, md_texts: dict[str, str | None]):
    definitions = {
        "viva_bank": f"{code}_Viva_Question_Bank",
        "viva_cheatsheet": f"{code}_Viva_CheatSheet",
        "rapidfire": f"{code}_RapidFire_100",
        "exam_mcq": f"{code}_Exam_MCQ_Bank",
        "exam_theory": f"{code}_Exam_Theory_Bank",
        "model_papers": f"{code}_Exam_Model_Papers",
    }
    pdf_info = {}
    for key, stem in definitions.items():
        text = md_texts.get(key)
        if text is None and key == "model_papers":
            continue
        if text is None:
            continue  # missing required markdown handled elsewhere
        pdf = out / f"{stem}.pdf"
        if not pdf.exists():
            R.add("FAIL", f"pdf-{key}", f"missing {pdf.name}")
            continue
        size = pdf.stat().st_size
        if size < 10_000:
            R.add("FAIL", f"pdf-{key}", f"too small ({size} bytes)")
            continue
        if FITZ_OK:
            try:
                doc = fitz.open(str(pdf))
                pages = doc.page_count
                full = "".join(doc[i].get_text() for i in range(pages))
                pdf_info[key] = {"pages": pages, "bytes": size}
                if pages < 1 or not full.strip():
                    R.add("FAIL", f"pdf-{key}", "empty PDF text")
                elif code and code not in full[:8000]:
                    R.add("FAIL", f"pdf-{key}", f"{pages} pages but course code {code} not found in PDF text")
                elif key == "viva_bank" and "PART G" in text and "PART G" not in full:
                    R.add("FAIL", f"pdf-{key}", f"{pages} pages but PART G text missing")
                else:
                    R.add("PASS", f"pdf-{key}", f"{pages} pages, {size / 1024:.0f} KB")
            except Exception as exc:  # noqa: BLE001
                R.add("FAIL", f"pdf-{key}", f"cannot open: {exc}")
        else:
            R.add("WARN", f"pdf-{key}", f"{size / 1024:.0f} KB (PyMuPDF unavailable; pages/text not checked)")
    return pdf_info


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify complete LPU master prep pack")
    ap.add_argument("--config", default=None)
    ap.add_argument("--dir", default=None)
    ap.add_argument("--code", default=None)
    ap.add_argument("--min-video-q", type=int, default=6)
    ap.add_argument("--min-mcq-per-unit", type=int, default=10)
    ap.add_argument("--min-theory-per-unit", type=int, default=5)
    ap.add_argument("--min-theory-chars", type=int, default=600)
    ap.add_argument("--min-theory-parts", type=int, default=4)
    args = ap.parse_args()

    cfg = load_config(args.config) if args.config else {}
    code = (args.code or cfg.get("subject") or "").strip().upper()
    out_str = args.dir or cfg.get("out_dir")
    if not code or not out_str:
        raise SystemExit("Provide --config, or --dir and --code.")
    out = Path(out_str).expanduser().resolve()
    transcripts = out / "transcripts"
    if cfg.get("out_dir") and Path(cfg["out_dir"]).resolve() != out:
        transcripts = Path(cfg["out_dir"]).resolve() / "transcripts"

    paths_meta = master_paths(code, out)
    R = Result()
    md_texts: dict[str, str | None] = {}
    for key in list(REQUIRED_OUTPUTS) + list(OPTIONAL_OUTPUTS):
        p = paths_meta[key]
        if key == "model_papers" and not p.exists():
            md_texts[key] = None
            continue
        if not p.exists():
            R.add("FAIL", f"{key}-file", f"missing {p}")
            md_texts[key] = None
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        md_texts[key] = text
        R.add("PASS", f"{key}-file", f"{p.name} ({len(text) / 1024:.1f} KB)")
        common_md_checks(R, key, text)

    book_units, index = check_links_and_transcripts(R, out, code, transcripts, args.min_video_q)
    if md_texts.get("viva_bank") is not None:
        check_viva(R, md_texts, code, book_units, index or [], transcripts, args.min_video_q)
        check_cheatsheets(R, md_texts)
    if md_texts.get("exam_mcq") is not None:
        check_exam_mcq(R, md_texts["exam_mcq"], code, book_units, args.min_mcq_per_unit)
    if md_texts.get("exam_theory") is not None:
        check_exam_theory(R, md_texts["exam_theory"], code, book_units,
                          args.min_theory_per_unit, args.min_theory_chars, args.min_theory_parts)
    pdf_info = check_pdfs(R, out, code, md_texts)

    print("\n=== LPU MASTER PACK VERIFICATION ===")
    for row in R.rows:
        if row["level"] != "PASS":
            print(f"[{row['level']}] {row['check']}: {row['detail']}")
    summary = {"pass": R.count("PASS"), "warn": R.count("WARN"), "fail": R.count("FAIL")}
    print(f"PASS={summary['pass']}  WARN={summary['warn']}  FAIL={summary['fail']}  PDFs={pdf_info}")
    report = {
        "schema": "lpu-master-prep-verification/1",
        "subject": code,
        "out_dir": str(out),
        "files": {k: str(paths_meta[k]) for k in list(REQUIRED_OUTPUTS) + list(OPTIONAL_OUTPUTS)},
        "pdfs": pdf_info,
        "summary": summary,
        "checks": R.rows,
    }
    report_path = out / "verification-report.json"
    write_json(report_path, report)
    print("Report:", report_path)
    return 1 if summary["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
