#!/usr/bin/env python3
"""Step 4 - fetch public YouTube transcripts for the subject's lesson links.

Usage:
  python s04_fetch_transcripts.py --config "<out-dir>/master-config.json"
  python s04_fetch_transcripts.py --links "<out-dir>/links.txt" --out "<out-dir>/transcripts"

Safety / resumability:
  - Existing NN_<id>.json + .plain.txt files are reused; reruns never refetch cached videos.
  - Default batch limit is 8 new videos and default gap is 30 s to avoid YouTube blocks.
  - On a rate-limit/IP-block error the script stops cleanly instead of retrying in a tight loop.
  - Exit codes: 0 complete, 3 pending (batch limit reached; wait cooldown and rerun),
    2 rate-limited, 1 fatal.

Outputs in --out:
  NN_<id>.txt         header + timestamped transcript lines
  NN_<id>.plain.txt   plain transcript text
  NN_<id>.json        metadata + snippets
  _index.json         fetched/cached entries with language, devanagari/needs_translation
  fetch-report.json   totals, pending IDs, errors, rate-limit state
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from common import devanagari_ratio, load_config, now_iso, read_json, write_json

ID_RE = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})")
RATE_LIMIT_MARKERS = ("ipblocked", "requestblocked", "toomanyrequests", "too many requests", "429", "captcha", "blocked")


def extract_ids(text: str) -> tuple[list[str], dict[str, int]]:
    """Return (ordered unique IDs, unit number per ID parsed from '# Unit N' comments)."""
    ids: list[str] = []
    unit_by_id: dict[str, int] = {}
    current_unit: int | None = None
    for raw in text.split("\n"):
        stripped = raw.strip()
        m_unit = re.match(r"^#\s*Unit\s+0*(\d+)\b", stripped, flags=re.I)
        if m_unit:
            current_unit = int(m_unit.group(1))
            continue
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        for tok in line.split():
            m = ID_RE.search(tok)
            vid = m.group(1) if m else (tok if re.fullmatch(r"[A-Za-z0-9_-]{11}", tok) else None)
            if not vid:
                continue
            if vid not in ids:
                ids.append(vid)
            if current_unit is not None:
                unit_by_id[vid] = current_unit
    return ids, unit_by_id


def fetch_title(vid: str) -> str:
    try:
        url = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(
            f"https://www.youtube.com/watch?v={vid}", safe="")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as response:
            return str(json.load(response).get("title", ""))
    except Exception as exc:  # noqa: BLE001
        return f"(title unavailable: {type(exc).__name__})"


def fmt_ts(sec: float) -> str:
    sec_i = int(sec)
    return f"{sec_i // 3600:02d}:{(sec_i % 3600) // 60:02d}:{sec_i % 60:02d}"


def pick_transcript(tracks):
    prefs = [("en", False), ("en", True), ("hi", False), ("hi", True)]
    for lang, generated in prefs:
        for t in tracks:
            if t.language_code == lang and bool(t.is_generated) == generated:
                return t
        if lang == "en":
            for t in tracks:
                if str(t.language_code).lower().startswith("en") and bool(t.is_generated) == generated:
                    return t
        if lang == "hi":
            for t in tracks:
                if str(t.language_code).lower().startswith("hi") and bool(t.is_generated) == generated:
                    return t
    return next(iter(tracks))


def is_rate_limit_error(exc: Exception) -> bool:
    text = f"{type(exc).__name__} {exc}".lower()
    return any(marker in text for marker in RATE_LIMIT_MARKERS)


def scan_cache(out_dir: Path, old_index_by_id: dict) -> dict[str, dict]:
    """Return {video_id: {n, base, entry}} for cached transcript files."""
    cache: dict[str, dict] = {}
    for jf in sorted(out_dir.glob("*_*.json")):
        m = re.match(r"^(\d+)_([A-Za-z0-9_-]{11})\.json$", jf.name)
        if not m:
            continue
        n, vid = int(m.group(1)), m.group(2)
        base = out_dir / jf.name[:-5]
        if not (base.with_suffix(".plain.txt")).exists():
            continue
        raw = read_json(jf, {}) or {}
        entry = dict(raw.get("meta") or old_index_by_id.get(vid) or {})
        entry.update({"n": n, "id": vid, "url": f"https://www.youtube.com/watch?v={vid}"})
        entry.setdefault("title", "")
        entry.setdefault("devanagari", False)
        entry.setdefault("needs_translation", bool(entry.get("devanagari")))
        entry["cached"] = True
        cache[vid] = {"n": n, "base": base, "entry": entry}
    return cache


def fetch_one(api, vid: str, n: int, base: Path, unit: int | None) -> dict:
    tracks = api.list(vid)
    chosen = pick_transcript(tracks)
    transcript = api.fetch(vid, languages=[chosen.language_code])
    snippets = list(transcript)
    plain = " ".join(s.text.replace("\n", " ") for s in snippets)
    dev = devanagari_ratio(plain) > 0.20
    lang = str(chosen.language_code)
    needs_translation = dev or lang.lower().startswith("hi")
    title = fetch_title(vid)
    entry = {
        "n": n, "id": vid, "url": f"https://www.youtube.com/watch?v={vid}",
        "available": [(t.language_code, bool(t.is_generated)) for t in tracks],
        "lang": lang, "generated": bool(chosen.is_generated), "snippets": len(snippets),
        "chars": len(plain), "devanagari": needs_translation, "needs_translation": needs_translation,
        "title": title, "cached": False,
    }
    if unit is not None:
        entry["unit"] = unit
    (Path(str(base) + ".txt")).write_text(
        f"# VIDEO {n:02d} | {vid} | {title}\n"
        f"# URL: https://www.youtube.com/watch?v={vid}\n"
        f"# Language: {lang} ({'auto-generated' if chosen.is_generated else 'manual'})\n"
        + ("# NOTE: Hindi/Devanagari captions - translate to English before writing Q&A.\n" if needs_translation else "")
        + "\n" + "".join(f"[{fmt_ts(s.start)}] {s.text}\n" for s in snippets),
        encoding="utf-8", newline="\n",
    )
    (Path(str(base) + ".plain.txt")).write_text(plain, encoding="utf-8", newline="\n")
    write_json(Path(str(base) + ".json"), {
        "meta": entry,
        "snippets": [{"start": s.start, "duration": s.duration, "text": s.text} for s in snippets],
    })
    return entry


def main() -> int:
    ap = argparse.ArgumentParser(description="Fetch YouTube transcripts safely and resumably")
    ap.add_argument("--config", default=None)
    ap.add_argument("--links", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--max-new", type=int, default=8, help="Maximum number of uncached videos to fetch this run (default 8; 0 = cache check only)")
    ap.add_argument("--sleep", type=float, default=30.0, help="Delay between new fetches in seconds (default 30)")
    ap.add_argument("--force", action="store_true", help="Refetch cached videos (not recommended; consumes quota)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    cfg = load_config(args.config) if args.config else {}
    links_path = Path(args.links or (str(Path(cfg["out_dir"]) / "links.txt") if cfg.get("out_dir") else "")).expanduser()
    out_dir = Path(args.out or (str(Path(cfg["out_dir"]) / "transcripts") if cfg.get("out_dir") else "")).expanduser()
    if not args.links and not cfg.get("out_dir"):
        raise SystemExit("Provide --config, or --links and --out.")
    if not links_path.is_file():
        raise SystemExit(f"Links file not found: {links_path}")
    if args.max_new < 0:
        raise SystemExit("--max-new must be >= 0")
    out_dir.mkdir(parents=True, exist_ok=True)

    ids, unit_by_id = extract_ids(links_path.read_text(encoding="utf-8"))
    if not ids:
        raise SystemExit(f"No YouTube IDs found in {links_path}")

    idx_path = out_dir / "_index.json"
    old_index = read_json(idx_path, []) or []
    old_by_id = {e.get("id"): e for e in old_index if isinstance(e, dict) and e.get("id")}

    cache = scan_cache(out_dir, old_by_id)
    if args.force:
        cache = {}
    cached_ids = [vid for vid in ids if vid in cache]

    # Preserve old error entries for IDs that are still in links (so history isn't lost).
    error_entries = {
        vid: e for vid, e in old_by_id.items()
        if vid in ids and vid not in cache and e.get("error")
    }

    uncached = [vid for vid in ids if vid not in cache]
    to_fetch = uncached[: args.max_new]
    pending = uncached[args.max_new:]

    entries: dict[str, dict] = {}
    for vid in ids:
        if vid in cache:
            entries[vid] = cache[vid]["entry"]
        elif vid in error_entries:
            entries[vid] = error_entries[vid]

    next_n = max([cache[vid]["n"] for vid in cache] + [e.get("n", 0) for e in error_entries.values()] + [0]) + 1
    fetched_this_run = 0
    rate_limited = False
    rate_limit_message = ""
    errors_this_run: list[dict] = []

    if to_fetch:
        try:
            from youtube_transcript_api import YouTubeTranscriptApi
        except Exception as exc:  # noqa: BLE001
            write_json(out_dir / "fetch-report.json", {
                "schema": "lpu-master-prep-transcripts/1", "total_links": len(ids),
                "cached": len(cached_ids), "fetched_this_run": 0, "pending": pending,
                "errors_this_run": [], "rate_limited": False,
                "fatal": "youtube-transcript-api is not installed (pip install youtube-transcript-api)",
                "generated_at": now_iso(),
            })
            raise SystemExit("youtube-transcript-api is not installed. Run: pip install youtube-transcript-api") from exc
        api = YouTubeTranscriptApi()
        for idx, vid in enumerate(to_fetch):
            n = next_n
            next_n += 1
            base = out_dir / f"{n:02d}_{vid}"
            try:
                entry = fetch_one(api, vid, n, base, unit_by_id.get(vid))
                if args.force:
                    entry["cached"] = False
                entries[vid] = entry
                fetched_this_run += 1
                if not args.quiet:
                    print(f"{n:02d} {vid} | {entry['lang']}{'*' if entry['generated'] else ''}"
                          f"{' (HI->translate)' if entry['needs_translation'] else ''} | {entry['chars']} chars | {entry['title'][:60]}")
            except SystemExit:
                raise
            except Exception as exc:  # noqa: BLE001
                if is_rate_limit_error(exc):
                    rate_limited = True
                    rate_limit_message = f"{type(exc).__name__}: {str(exc)[:240]}"
                    # Put this ID and the rest back into pending (nothing cached for them).
                    pending = [vid] + to_fetch[idx + 1:] + pending
                    if not args.quiet:
                        print(f"RATE LIMIT at {vid}: {rate_limit_message}", file=sys.stderr)
                    break
                err_entry = {
                    "n": n, "id": vid, "url": f"https://www.youtube.com/watch?v={vid}",
                    "error": f"{type(exc).__name__}: {str(exc)[:240]}",
                    "unit": unit_by_id.get(vid),
                }
                entries[vid] = err_entry
                errors_this_run.append({"id": vid, "error": err_entry["error"]})
                if not args.quiet:
                    print(f"{n:02d} {vid} | ERROR {err_entry['error']}")
            if idx < len(to_fetch) - 1 and not rate_limited and args.sleep > 0:
                time.sleep(args.sleep)

    # Keep only current links' entries in _index.json, ordered by n then link order.
    order = {vid: i for i, vid in enumerate(ids)}
    index = sorted(entries.values(), key=lambda e: (e.get("n", 9999), order.get(e.get("id"), 9999)))
    for e in index:
        if e.get("id") and e.get("id") in unit_by_id and "unit" not in e:
            e["unit"] = unit_by_id[e["id"]]
    write_json(idx_path, index)

    report = {
        "schema": "lpu-master-prep-transcripts/1",
        "links_file": str(links_path),
        "out_dir": str(out_dir),
        "total_links": len(ids),
        "unique_ids": len(set(ids)),
        "cached": len(cached_ids),
        "fetched_this_run": fetched_this_run,
        "pending": pending,
        "errors_in_index": [
            {"id": e.get("id"), "n": e.get("n"), "error": e.get("error")}
            for e in index if e.get("error")
        ],
        "errors_this_run": errors_this_run,
        "rate_limited": rate_limited,
        "rate_limit_message": rate_limit_message,
        "batch_limit": args.max_new,
        "sleep_seconds": args.sleep,
        "generated_at": now_iso(),
        "files": {"index": str(idx_path)},
    }
    write_json(out_dir / "fetch-report.json", report)

    print(f"Links: {len(ids)}  cached: {len(cached_ids)}  fetched this run: {fetched_this_run}  "
          f"errors: {len(errors_this_run)}  pending: {len(pending)}")
    if pending:
        print(f"PENDING {len(pending)} video(s). Wait a cooldown (45-60 minutes after any fetching, longer if "
              f"rate-limited) and rerun the same command; cached videos are reused.")
    if rate_limited:
        print(f"RATE LIMITED: {rate_limit_message}. Stop fetching and wait at least 45-60 minutes before retrying.", file=sys.stderr)
        print("Blocked? Ask the user to export the missing transcripts with a browser/external tool such as NoteGPT, "
              "then import the folder/ZIP with: python scripts/s04b_import_transcripts.py --config \"<master-config.json>\" "
              "--source \"<folder-or-zip>\" --source-name NoteGPT", file=sys.stderr)
        report["suggested_fallback"] = (
            "Use an external transcript export (e.g., NoteGPT) and run s04b_import_transcripts.py "
            "--config <master-config.json> --source <folder-or-zip> --source-name NoteGPT"
        )
        write_json(out_dir / "fetch-report.json", report)
    if args.quiet:
        pass
    print(f"Index: {idx_path}")
    print(f"Report: {out_dir / 'fetch-report.json'}")
    if rate_limited:
        return 2
    if pending:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
