#!/usr/bin/env python3
"""Step 4b (fallback) - import user-downloaded transcripts after YouTube blocks the API.

Use this when `s04_fetch_transcripts.py` hits IpBlocked / rate-limit (exit 2) or when
some videos cannot be fetched. Ask the user to export the missing lecture transcripts
with an external browser tool (for example NoteGPT) and save them as a folder or ZIP.
No video download is needed. Existing cached API transcripts are never overwritten
unless `--force` is supplied.

Usage:
  python s04b_import_transcripts.py --config "<out-dir>/master-config.json" \
      --source "<folder-or-zip>" [--source-name NoteGPT] [--map map.json]

Supported source files: NoteGPT/plain .txt (timestamp ranges or plain text), .md,
.vtt, .srt, and transcript .json. Files are matched to lesson video IDs in this order:
  1. explicit --map (safest; useful when titles are unclear or non-English)
  2. 11-character video ID in the filename (e.g. 9tkBhuJKjjY.txt)
  3. lecture title/code similarity against the subject's lessons JSON/index titles

`map.json` forms:
  {"VIDEOID1234": "file.txt", "VIDEOID5678": {"file": "sub/clip.txt", "lang": "hi", "title": "..."}}
  [{"id": "VIDEOID1234", "file": "file.txt", "lang": "en", "title": "..."}]

Exit codes: 0 all lesson IDs now have transcript entries; 3 some lesson IDs still
need transcripts; 1 fatal (bad source/map or zero matches while files remain).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
import zipfile
from pathlib import Path

from common import devanagari_ratio, load_config, now_iso, read_json, write_json
from s04_fetch_transcripts import extract_ids, scan_cache

MAX_SOURCE_FILES = 500
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_TOTAL_BYTES = 200 * 1024 * 1024
ALLOWED_EXTS = {".txt", ".md", ".vtt", ".srt", ".json"}
TS_RANGE_RE = re.compile(r"^\s*(\d{1,2}):(\d{2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2}):(\d{2})\s*$")
VTT_SRT_TS_RE = re.compile(
    r"^\s*((?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})\s*-->\s*((?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})"
)
TAG_RE = re.compile(r"<[^>]+>")
STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "for", "on", "with", "using",
    "by", "from", "is", "are", "be", "as", "at", "that", "this", "it", "its", "types",
    "type", "part", "lecture", "notegpt", "transcript", "transcripts", "notes",
}


def parse_clock(value: str) -> float:
    value = value.strip().replace(",", ".")
    parts = value.split(":")
    if len(parts) == 2:
        m, s = parts
        return int(m) * 60 + float(s)
    if len(parts) == 3:
        h, m, s = parts
        return int(h) * 3600 + int(m) * 60 + float(s)
    raise ValueError(f"Bad timestamp: {value!r}")


def parse_vtt_or_srt(text: str, is_vtt: bool) -> list[tuple[float, float, str]]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    chunks: list[list] = []
    cur = None
    skip_block = False
    for raw in lines:
        line = raw.strip()
        if not line:
            cur = None
            skip_block = False
            continue
        if is_vtt and line.upper().startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            cur = None
            if not line.upper().startswith("WEBVTT"):
                skip_block = True
            continue
        if skip_block:
            continue
        m = VTT_SRT_TS_RE.match(line)
        if m:
            st, en = parse_clock(m.group(1)), parse_clock(m.group(2))
            cur = [st, en, []]
            chunks.append(cur)
            continue
        if cur is None:
            continue  # cue index/sequence number or stray metadata
        clean = html.unescape(TAG_RE.sub("", line)).strip()
        if clean:
            cur[2].append(re.sub(r"\s+", " ", clean))
    out = []
    for st, en, parts in chunks:
        joined = re.sub(r"\s+", " ", " ".join(parts)).strip()
        if joined:
            out.append((st, en, joined))
    return out


def parse_json_transcript(text: str) -> list[tuple[float, float, str]]:
    data = json.loads(text)
    if isinstance(data, dict):
        for key in ("snippets", "transcript", "segments", "events", "items", "body"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            raise ValueError("JSON transcript has no recognised snippet list")
    if not isinstance(data, list):
        raise ValueError("JSON transcript must contain a list of snippets")
    chunks = []
    for item in data:
        if isinstance(item, str):
            txt = item.strip()
            if txt:
                chunks.append((0.0, 0.0, re.sub(r"\s+", " ", txt)))
            continue
        if not isinstance(item, dict):
            continue
        txt = item.get("text") or item.get("utf8") or item.get("caption") or ""
        txt = html.unescape(TAG_RE.sub("", str(txt))).strip()
        if not txt:
            continue
        start = item.get("start", item.get("start_time", item.get("offset", 0)))
        if start is None and item.get("startMs") is not None:
            start = float(item["startMs"]) / 1000.0
        if start is None and item.get("start_ms") is not None:
            start = float(item["start_ms"]) / 1000.0
        try:
            start = parse_clock(str(start)) if isinstance(start, str) and ":" in str(start) else float(start or 0)
        except (TypeError, ValueError):
            start = 0.0
        dur = item.get("duration", item.get("dur", 0))
        if dur is None and item.get("durationMs") is not None:
            dur = float(item["durationMs"]) / 1000.0
        try:
            dur = float(dur or 0)
        except (TypeError, ValueError):
            dur = 0.0
        chunks.append((start, start + dur, re.sub(r"\s+", " ", txt)))
    return chunks


def parse_noteGPT_or_plain(text: str) -> list[tuple[float, float, str]]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    chunks: list[list] = []
    cur = None
    saw_ts = False
    for raw in text.split("\n"):
        s = raw.strip()
        if not s:
            continue
        m = TS_RANGE_RE.match(s)
        if m:
            saw_ts = True
            st = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            en = int(m.group(4)) * 3600 + int(m.group(5)) * 60 + int(m.group(6))
            cur = [st, en, []]
            chunks.append(cur)
        else:
            clean = html.unescape(TAG_RE.sub("", s)).strip()
            if not clean:
                continue
            if cur is None:
                if saw_ts:
                    continue  # stray text between timestamp chunks
                cur = [0.0, 0.0, []]
                chunks.append(cur)
            cur[2].append(clean)
    out = []
    for st, en, parts in chunks:
        joined = re.sub(r"\s+", " ", " ".join(parts)).strip()
        if joined:
            out.append((float(st), float(en), joined))
    return out


def parse_external_file(name: str, text: str) -> list[tuple[float, float, str]]:
    ext = Path(name).suffix.lower()
    if ext == ".json":
        try:
            chunks = parse_json_transcript(text)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"invalid JSON transcript: {exc}") from exc
    elif ext == ".vtt":
        chunks = parse_vtt_or_srt(text, True)
    elif ext == ".srt":
        chunks = parse_vtt_or_srt(text, False)
    else:
        chunks = parse_noteGPT_or_plain(text)
    if not chunks:
        raise ValueError("no transcript text parsed")
    plain = " ".join(c[2] for c in chunks)
    if len(re.sub(r"\s+", " ", plain).strip()) < 40:
        raise ValueError("transcript text is too short (fewer than 40 characters)")
    return chunks


def safe_zip_name(name: str) -> bool:
    norm = name.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        return False
    return ".." not in norm.split("/")


def load_source(source: Path) -> list[dict]:
    """Read transcript files from a folder/ZIP/single file without extracting archives."""
    records = []
    total = 0
    if source.is_dir():
        candidates = []
        for p in sorted(source.rglob("*")):
            if not p.is_file():
                continue
            rel_parts = p.relative_to(source).parts
            if any(part.startswith(".") or part == "__MACOSX" for part in rel_parts):
                continue
            if p.suffix.lower() not in ALLOWED_EXTS:
                continue
            candidates.append(p)
        for p in candidates[:MAX_SOURCE_FILES]:
            data = p.read_bytes()
            if len(data) > MAX_FILE_BYTES:
                raise SystemExit(f"Source file too large (>{MAX_FILE_BYTES} bytes): {p}")
            total += len(data)
            if total > MAX_TOTAL_BYTES:
                raise SystemExit("Source total size exceeds limit (200 MB).")
            records.append({"key": p.relative_to(source).as_posix(), "name": p.name,
                            "rel": p.relative_to(source).as_posix(), "text": data.decode("utf-8-sig", errors="replace")})
    elif source.is_file() and source.suffix.lower() == ".zip":
        try:
            zf = zipfile.ZipFile(source)
        except zipfile.BadZipFile as exc:
            raise SystemExit(f"Invalid ZIP file: {source}") from exc
        with zf:
            infos = [i for i in zf.infolist() if not i.is_dir()]
            if len(infos) > MAX_SOURCE_FILES:
                raise SystemExit(f"ZIP has too many files (> {MAX_SOURCE_FILES}).")
            for info in infos:
                if not safe_zip_name(info.filename):
                    raise SystemExit(f"Unsafe path in ZIP (refused): {info.filename}")
                parts = info.filename.replace("\\", "/").split("/")
                if any(part.startswith(".") or part == "__MACOSX" for part in parts):
                    continue
                if Path(info.filename).suffix.lower() not in ALLOWED_EXTS:
                    continue
                if info.file_size > MAX_FILE_BYTES:
                    raise SystemExit(f"ZIP member too large: {info.filename}")
                total += info.file_size
                if total > MAX_TOTAL_BYTES:
                    raise SystemExit("ZIP total size exceeds limit (200 MB).")
                with zf.open(info, "r") as fh:
                    data = fh.read(MAX_FILE_BYTES + 1)
                if len(data) > MAX_FILE_BYTES:
                    raise SystemExit(f"ZIP member too large: {info.filename}")
                records.append({"key": info.filename.replace("\\", "/"), "name": Path(info.filename).name,
                                "rel": info.filename.replace("\\", "/"),
                                "text": data.decode("utf-8-sig", errors="replace")})
    elif source.is_file() and source.suffix.lower() in ALLOWED_EXTS:
        data = source.read_bytes()
        if len(data) > MAX_FILE_BYTES:
            raise SystemExit("Source file too large.")
        records.append({"key": source.name, "name": source.name, "rel": source.name,
                        "text": data.decode("utf-8-sig", errors="replace")})
    else:
        raise SystemExit(f"Source is not a supported transcript folder/ZIP/file: {source}")
    if not records:
        raise SystemExit(f"No .txt/.md/.vtt/.srt/.json transcript files found in {source}")
    return records


def tokenize(text: str) -> set[str]:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii").lower()
    tokens = []
    for tok in re.findall(r"[a-z0-9]+", text):
        if len(tok) < 2 or tok in STOPWORDS:
            continue
        tokens.append(tok)
    return set(tokens)


def clean_source_title(name: str, vid: str) -> str:
    stem = Path(name).stem
    cleaned = re.sub(r"(?i)^(?:NoteGPT[_\-\s]*)?(?:Transcript[_\-\s]*)", "", stem).strip(" _-")
    if not cleaned or cleaned.lower() == vid.lower() or re.fullmatch(r"[A-Za-z0-9_-]{11}", cleaned):
        return ""
    return re.sub(r"\s+", " ", cleaned.replace("_", " ")).strip()


def load_explicit_map(path: Path, allowed_ids: set[str]) -> dict[str, dict]:
    data = read_json(path)
    result: dict[str, dict] = {}
    if isinstance(data, dict):
        items = list(data.items())
    elif isinstance(data, list):
        items = [(e.get("id"), e) for e in data if isinstance(e, dict)]
    else:
        raise SystemExit(f"Invalid --map JSON (expected object or list): {path}")
    for vid, val in items:
        vid = str(vid or "").strip()
        if vid not in allowed_ids:
            raise SystemExit(f"--map refers to unknown video ID {vid!r} (not in links.txt)")
        if isinstance(val, str):
            spec = {"file": val}
        elif isinstance(val, dict) and val.get("file"):
            spec = dict(val)
        else:
            raise SystemExit(f"--map entry for {vid} must be a filename string or object with 'file'")
        result[vid] = spec
    return result


def find_record(records: list[dict], wanted: str) -> dict:
    wanted = wanted.replace("\\", "/")
    exact = [r for r in records if r["key"] == wanted or r["rel"] == wanted]
    if len(exact) == 1:
        return exact[0]
    base = wanted.split("/")[-1].lower()
    by_base = [r for r in records if r["name"].lower() == base]
    if len(by_base) == 1:
        return by_base[0]
    if len(by_base) > 1:
        raise SystemExit(f"Ambiguous map filename {wanted!r}: matches {[r['rel'] for r in by_base]}")
    raise SystemExit(f"Map file not found in source: {wanted}")


def file_id_match(record: dict, target_ids: list[str]) -> list[str]:
    name = record["name"]
    found = [vid for vid in target_ids if re.search(rf"(?<![A-Za-z0-9_-]){re.escape(vid)}(?![A-Za-z0-9_-])", name)]
    if found:
        return found
    lower = name.lower()
    return [vid for vid in target_ids if re.search(rf"(?<![a-z0-9_-]){re.escape(vid.lower())}(?![a-z0-9_-])", lower)]


def write_transcript_trio(transcripts: Path, n: int, vid: str, title: str, chunks: list[tuple[float, float, str]],
                          lang: str, needs_translation: bool, source_name: str, source_file: str,
                          unit: int | None) -> dict:
    plain = " ".join(c[2] for c in chunks)
    plain = re.sub(r"\s+", " ", plain).strip()
    base = transcripts / f"{n:02d}_{vid}"
    (transcripts).mkdir(parents=True, exist_ok=True)
    entry = {
        "n": n, "id": vid, "url": f"https://www.youtube.com/watch?v={vid}",
        "available": [], "lang": lang, "generated": True, "snippets": len(chunks),
        "chars": len(plain), "devanagari": needs_translation, "needs_translation": needs_translation,
        "title": title, "cached": False, "source": f"{source_name} external transcript",
        "source_file": source_file, "imported_at": now_iso(),
    }
    if unit is not None:
        entry["unit"] = unit
    lines = [
        f"# VIDEO {n:02d} | {vid} | {title}",
        f"# URL: https://www.youtube.com/watch?v={vid}",
        f"# Language: {lang} (external transcript: {source_name}; file: {source_file})",
    ]
    if needs_translation:
        lines.append("# NOTE: Hindi/Devanagari captions - translate to English before writing Q&A.")
    lines.append("")
    lines.extend(f"[{int(st // 3600):02d}:{int((st % 3600) // 60):02d}:{int(st % 60):02d}] {txt}" for st, _en, txt in chunks)
    Path(str(base) + ".txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    Path(str(base) + ".plain.txt").write_text(plain, encoding="utf-8", newline="\n")
    write_json(Path(str(base) + ".json"), {
        "meta": entry,
        "snippets": [{"start": st, "duration": max(0.0, en - st), "text": txt} for st, en, txt in chunks],
    })
    return entry


def main() -> int:
    ap = argparse.ArgumentParser(description="Import external/NoteGPT transcripts as a YouTube-block fallback")
    ap.add_argument("--config", default=None)
    ap.add_argument("--links", default=None)
    ap.add_argument("--transcripts", default=None)
    ap.add_argument("--source", required=True, help="Folder, ZIP, or single transcript file from an external tool")
    ap.add_argument("--source-name", default="external", help="Label recorded in metadata (e.g. NoteGPT)")
    ap.add_argument("--map", default=None, help="Optional JSON mapping video ID -> transcript file")
    ap.add_argument("--force", action="store_true", help="Allow replacing already-cached transcripts")
    args = ap.parse_args()

    cfg = load_config(args.config) if args.config else {}
    out_dir = Path(cfg.get("out_dir") or ".").expanduser().resolve()
    links_path = Path(args.links or (out_dir / "links.txt")).expanduser().resolve()
    transcripts = Path(args.transcripts or (out_dir / "transcripts")).expanduser().resolve()
    if not links_path.is_file():
        raise SystemExit(f"links.txt not found: {links_path}. Run s03_collect_lms_links.py first.")
    ids, unit_by_id = extract_ids(links_path.read_text(encoding="utf-8"))
    if not ids:
        raise SystemExit(f"No YouTube IDs found in {links_path}")
    transcripts.mkdir(parents=True, exist_ok=True)

    idx_path = transcripts / "_index.json"
    old_index = read_json(idx_path, []) or []
    old_by_id = {e.get("id"): e for e in old_index if isinstance(e, dict) and e.get("id")}
    cache = scan_cache(transcripts, old_by_id)

    targets = [vid for vid in ids if args.force or vid not in cache]
    if not targets:
        print("All lesson videos already have cached transcripts; nothing to import.")
        return 0

    # Lesson metadata from the collected LMS links JSON.
    lesson_meta: dict[str, dict] = {}
    lessons_path = out_dir / f"{cfg.get('subject', '')}_youtube_lessons.json"
    lessons_data = read_json(lessons_path)
    if not isinstance(lessons_data, list) and cfg.get("links_json"):
        lessons_data = read_json(cfg["links_json"])
    if isinstance(lessons_data, list):
        for unit in lessons_data:
            if not isinstance(unit, dict):
                continue
            unit_no = unit.get("unit")
            for lec in unit.get("lectures", []) or []:
                if not isinstance(lec, dict):
                    continue
                m = re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})", str(lec.get("url", "")))
                if not m:
                    continue
                vid = m.group(1)
                label = str(lec.get("lecture") or "")
                lm = re.search(r"lecture[-\s]*0*(\d+)", label, flags=re.I)
                lec_num = int(lm.group(1)) if lm else None
                lesson_meta[vid] = {
                    "title": str(lec.get("title") or ""), "lecture": label,
                    "unit": unit_no, "lec_num": lec_num,
                    "code": f"u{int(unit_no):02d}l{lec_num:02d}" if isinstance(unit_no, int) and lec_num else None,
                }
    for vid, entry in old_by_id.items():
        if entry.get("title") and not str(entry["title"]).startswith("(title unavailable"):
            lesson_meta.setdefault(vid, {}).setdefault("index_title", str(entry["title"]))

    source = Path(args.source).expanduser().resolve()
    records = load_source(source)
    explicit = load_explicit_map(Path(args.map).expanduser().resolve(), set(ids)) if args.map else {}

    assigned: dict[str, dict] = {}
    used_keys: set[str] = set()
    skipped_cached_in_map: list[str] = []
    ambiguous_records: list[dict] = []

    for vid, spec in explicit.items():
        if vid not in targets:
            skipped_cached_in_map.append(vid)
            continue
        rec = find_record(records, spec["file"])
        if rec["key"] in used_keys and assigned.get(vid, {}).get("record", {}).get("key") != rec["key"]:
            # Same file mapped to two IDs is allowed only if explicitly requested; keep both.
            pass
        assigned[vid] = {"record": rec, "method": "explicit-map", "score": 1.0, "overrides": spec}
        used_keys.add(rec["key"])

    # Match remaining files by 11-char video ID in filename.
    for rec in records:
        if rec["key"] in used_keys:
            continue
        candidates = [vid for vid in file_id_match(rec, targets) if vid not in assigned]
        if len(candidates) == 1:
            assigned[candidates[0]] = {"record": rec, "method": "video-id-filename", "score": 1.0}
            used_keys.add(rec["key"])
        elif len(candidates) > 1:
            ambiguous_records.append({"file": rec["rel"], "reason": "multiple video IDs in filename", "ids": candidates})

    # Match remaining files by lecture title/code similarity.
    remaining_targets = [vid for vid in targets if vid not in assigned]
    remaining_records = [r for r in records if r["key"] not in used_keys]
    pairs = []
    for rec in remaining_records:
        file_tokens = tokenize(Path(rec["name"]).stem)
        for vid in remaining_targets:
            meta = lesson_meta.get(vid, {})
            expected_text = " ".join(str(meta.get(k, "")) for k in ("title", "lecture", "index_title"))
            expected_tokens = tokenize(expected_text)
            if not expected_tokens:
                continue
            code = meta.get("code")
            overlap = len(expected_tokens & file_tokens)
            recall = overlap / len(expected_tokens)
            code_match = bool(code and code in file_tokens)
            score = recall + (0.35 if code_match else 0.0)
            if score >= 0.60:
                pairs.append((score, recall, code_match, rec, vid))
    pairs.sort(key=lambda x: (-x[0], -x[1], x[3]["rel"], x[4]))
    for score, recall, code_match, rec, vid in pairs:
        if rec["key"] in used_keys or vid in assigned:
            continue
        # Ambiguity guard among still-unassigned targets for this file.
        other_scores = [p[0] for p in pairs if p[3]["key"] == rec["key"] and p[4] != vid and p[4] not in assigned]
        second = max(other_scores) if other_scores else 0.0
        if score - second < 0.12:
            ambiguous_records.append({
                "file": rec["rel"], "reason": "low confidence between titles",
                "best_id": vid, "best_score": round(score, 3), "second_score": round(second, 3),
            })
            continue
        assigned[vid] = {
            "record": rec, "method": "title-match", "score": round(score, 3),
            "recall": round(recall, 3), "code_match": code_match,
        }
        used_keys.add(rec["key"])

    if not assigned:
        write_json(transcripts / "transcript-import-report.json", {
            "schema": "lpu-master-prep-import/1", "source": str(source), "source_name": args.source_name,
            "generated_at": now_iso(), "imported": [], "unmatched_files": [r["rel"] for r in records],
            "unfilled_ids": remaining_targets, "ambiguous": ambiguous_records,
            "message": "No files matched. Use --map with explicit video IDs -> filenames.",
        })
        print("No transcript files matched the target videos.", file=sys.stderr)
        print("Files found: " + ", ".join(r["rel"] for r in records[:10]), file=sys.stderr)
        print("Unfilled video IDs: " + ", ".join(remaining_targets[:10]), file=sys.stderr)
        print("Create a JSON map ({'<video-id>': '<filename>', ...}) and rerun with --map <map.json>.", file=sys.stderr)
        return 1

    # Assign stable NN numbers: preserve cached numbers; imported IDs prefer link order position.
    used_n = {cache[v]["n"] for v in cache if v in ids}
    for vid in ids:
        if vid in old_by_id and old_by_id[vid].get("n"):
            used_n.add(int(old_by_id[vid]["n"]))
    imported_entries: dict[str, dict] = {}
    imported_report = []
    used_n_import = set()
    for vid in ids:
        if vid not in assigned:
            continue
        if vid in cache and args.force:
            n = int(cache[vid]["n"])
        elif vid in old_by_id and old_by_id[vid].get("n"):
            n = int(old_by_id[vid]["n"])
        else:
            desired = ids.index(vid) + 1
            if desired not in used_n and desired not in used_n_import:
                n = desired
            else:
                n = max(used_n | used_n_import | {0}) + 1
        used_n_import.add(n)
        rec = assigned[vid]["record"]
        overrides = assigned[vid].get("overrides", {})
        try:
            chunks = parse_external_file(rec["name"], rec["text"])
        except ValueError as exc:
            imported_report.append({"id": vid, "file": rec["rel"], "error": str(exc)})
            continue
        plain_preview = " ".join(c[2] for c in chunks)
        dev = devanagari_ratio(plain_preview)
        lang_override = str(overrides.get("lang") or "").strip().lower()
        if lang_override:
            lang = lang_override
            needs_translation = lang.startswith("hi") or dev > 0.20
        else:
            needs_translation = dev > 0.20
            lang = "hi" if needs_translation else "en"
        meta = lesson_meta.get(vid, {})
        title = str(overrides.get("title") or old_by_id.get(vid, {}).get("title") or "").strip()
        if not title or title.startswith("(title unavailable"):
            title = clean_source_title(rec["name"], vid)
        if not title:
            title = meta.get("title") or meta.get("lecture") or vid
        entry = write_transcript_trio(
            transcripts, n, vid, title, chunks, lang, needs_translation,
            args.source_name, rec["rel"], unit_by_id.get(vid),
        )
        imported_entries[vid] = entry
        imported_report.append({
            "n": n, "id": vid, "title": title, "source_file": rec["rel"],
            "match_method": assigned[vid]["method"], "match_score": assigned[vid].get("score"),
            "lang": lang, "needs_translation": needs_translation, "chars": entry["chars"],
        })

    # Merge index: current links only; imported entries replace old error/cached entries for their IDs.
    merged: dict[str, dict] = {}
    for vid in ids:
        if vid in imported_entries:
            merged[vid] = imported_entries[vid]
        elif vid in cache:
            merged[vid] = cache[vid]["entry"]
        elif vid in old_by_id:
            merged[vid] = old_by_id[vid]
    order = {vid: i for i, vid in enumerate(ids)}
    index = sorted(merged.values(), key=lambda e: (e.get("n", 9999), order.get(e.get("id"), 9999)))
    for e in index:
        if e.get("id") in unit_by_id and "unit" not in e:
            e["unit"] = unit_by_id[e["id"]]
    write_json(idx_path, index)

    # Update fetch report so pending/rate-limit state reflects the imported fallback.
    report_path = transcripts / "fetch-report.json"
    report = read_json(report_path, {}) or {}
    if not isinstance(report, dict):
        report = {}
    pending_now = [vid for vid in ids if vid not in merged]
    previous_rate_limited = bool(report.get("rate_limited"))
    report.update({
        "schema": report.get("schema", "lpu-master-prep-transcripts/1"),
        "links_file": str(links_path),
        "out_dir": str(transcripts),
        "total_links": len(ids),
        "unique_ids": len(set(ids)),
        "cached": sum(1 for e in index if isinstance(e, dict) and not e.get("error") and (e.get("id") in cache or e.get("cached"))),
        "pending": pending_now,
        "errors_in_index": [
            {"id": e.get("id"), "n": e.get("n"), "error": e.get("error")}
            for e in index if e.get("error")
        ],
        "rate_limited": bool(previous_rate_limited and pending_now),
        "previous_rate_limited": previous_rate_limited,
        "external_import": {
            "source_name": args.source_name, "source": str(source),
            "imported_ids": [r["id"] for r in imported_report if "error" not in r],
            "imported_count": sum(1 for r in imported_report if "error" not in r),
            "generated_at": now_iso(),
        },
        "generated_at": now_iso(),
        "files": {"index": str(idx_path)},
    })
    write_json(report_path, report)

    unfilled = [vid for vid in ids if vid not in merged]
    unmatched_files = [r["rel"] for r in records if r["key"] not in used_keys]
    result = {
        "schema": "lpu-master-prep-import/1",
        "generated_at": now_iso(),
        "source": str(source), "source_name": args.source_name,
        "imported": imported_report,
        "unmatched_files": unmatched_files,
        "unfilled_ids": unfilled,
        "ambiguous": ambiguous_records,
        "skipped_already_cached_map_ids": skipped_cached_in_map,
        "files": {"index": str(idx_path), "fetch_report": str(report_path),
                  "report": str(transcripts / "transcript-import-report.json")},
    }
    write_json(transcripts / "transcript-import-report.json", result)

    imported_ok = [r for r in imported_report if "error" not in r]
    print(f"Source: {source}  files: {len(records)}  imported: {len(imported_ok)}")
    for r in imported_report:
        if "error" in r:
            print(f"  ERROR {r['id']} {r.get('file')}: {r['error']}")
        else:
            print(f"  {r['n']:02d} {r['id']} | {r['match_method']} | {r['lang']}"
                  f"{' (translate to English)' if r['needs_translation'] else ''} | {r['chars']} chars | {r['title'][:60]}")
    if unmatched_files:
        print("Unmatched source files: " + ", ".join(unmatched_files[:10]))
    if unfilled:
        print(f"Still missing transcripts for {len(unfilled)} video(s): " + ", ".join(unfilled[:12]))
        print("Provide files for those IDs (or a --map JSON) and rerun this import command.")
    if not unfilled:
        print("All lesson videos now have transcript entries.")
    if any(r.get("needs_translation") for r in imported_ok):
        print("Next: run s05_translation_manifest.py to list/validate Hindi translations.")
    print(f"Report: {transcripts / 'transcript-import-report.json'}")
    if unfilled:
        return 3
    return 0 if imported_ok or all(vid in cache for vid in ids) else 1


if __name__ == "__main__":
    sys.exit(main())
