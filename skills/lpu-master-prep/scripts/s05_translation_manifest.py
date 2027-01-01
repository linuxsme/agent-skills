#!/usr/bin/env python3
"""Step 5 - list Hindi lectures that need English translation and validate translations.

Usage:
  python s05_translation_manifest.py --config "<out-dir>/master-config.json"
  python s05_translation_manifest.py --transcripts "<out-dir>/transcripts" --strict

Expected translation file for entry Video NN / id:
  <transcripts>/english/NN_<id>_EN.md

The manifest lists every needs_translation entry with status ok/missing/invalid,
source transcript path, target path, and validation problems. --strict exits 1
when any required translation is missing or invalid (use as a gate before content
generation and in final verification).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from common import load_config, now_iso, read_json, translation_problems, write_json


def build_manifest(transcripts_dir: Path) -> dict:
    idx_path = transcripts_dir / "_index.json"
    if not idx_path.exists():
        raise SystemExit(f"Transcript index not found: {idx_path}. Run s04_fetch_transcripts.py first.")
    index = read_json(idx_path, [])
    if not isinstance(index, list):
        raise SystemExit(f"Invalid transcript index: {idx_path}")

    english_dir = transcripts_dir / "english"
    english_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    ok = missing = invalid = 0
    errors = []
    for entry in index:
        if not isinstance(entry, dict):
            continue
        n = int(entry.get("n", 0) or 0)
        vid = str(entry.get("id", ""))
        if entry.get("error"):
            errors.append({"n": n, "id": vid, "error": entry["error"]})
            continue
        needs = bool(entry.get("needs_translation") or entry.get("devanagari"))
        if not needs:
            continue
        source_plain = transcripts_dir / f"{n:02d}_{vid}.plain.txt"
        source_chars = entry.get("chars")
        if source_plain.exists():
            source_chars = len(source_plain.read_text(encoding="utf-8", errors="replace"))
        target = english_dir / f"{n:02d}_{vid}_EN.md"
        row = {
            "n": n, "id": vid, "title": entry.get("title", ""), "url": entry.get("url", f"https://www.youtube.com/watch?v={vid}"),
            "unit": entry.get("unit"), "source_plain": str(source_plain), "source_chars": source_chars,
            "translation_path": str(target),
        }
        if not target.exists():
            row["status"] = "missing"
            row["problems"] = ["translation file missing"]
            missing += 1
        else:
            text = target.read_text(encoding="utf-8", errors="replace")
            problems, stats = translation_problems(text, entry, source_chars)
            row["stats"] = stats
            if problems:
                row["status"] = "invalid"
                row["problems"] = problems
                invalid += 1
            else:
                row["status"] = "ok"
                row["problems"] = []
                ok += 1
        rows.append(row)

    total_idx = len([e for e in index if isinstance(e, dict) and not e.get("error")])
    return {
        "schema": "lpu-master-prep-translations/1",
        "generated_at": now_iso(),
        "transcripts_dir": str(transcripts_dir),
        "index_path": str(idx_path),
        "total_indexed_videos": total_idx,
        "needs_translation": len(rows),
        "ok": ok,
        "missing": missing,
        "invalid": invalid,
        "index_errors": errors,
        "complete": missing == 0 and invalid == 0,
        "entries": rows,
    }


def write_tasks_md(path: Path, manifest: dict) -> None:
    pending = [r for r in manifest["entries"] if r["status"] != "ok"]
    lines = [
        "# Hindi Lecture Translation Tasks",
        "",
        f"Needs translation: **{manifest['needs_translation']}** | "
        f"OK: **{manifest['ok']}** | Pending/invalid: **{manifest['missing'] + manifest['invalid']}**",
        "",
        "For each task: read the source plain transcript completely, then write a faithful, complete English",
        "translation to the translation path. Follow `prompts/translate_hindi.md`.",
        "Include the video URL/id, a Hindi-source translation note, and keep technical terms in English.",
        "",
    ]
    if not pending:
        lines.append("All Hindi lectures have a valid English translation.")
    else:
        lines += ["| # | Video | ID | Title | Source | Write to | Problems |", "|---|---|---|---|---|---|---|"]
        for r in pending:
            lines.append(
                f"| {r['n']} | Video {r['n']:02d} | {r['id']} | {str(r.get('title', '')).replace('|', '/')} | "
                f"`{r['source_plain']}` | `{r['translation_path']}` | {'; '.join(r.get('problems', []))} |"
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="Hindi translation manifest and validator")
    ap.add_argument("--config", default=None)
    ap.add_argument("--transcripts", default=None)
    ap.add_argument("--strict", action="store_true", help="Exit 1 if any required translation is missing/invalid")
    args = ap.parse_args()

    cfg = load_config(args.config) if args.config else {}
    transcripts = args.transcripts or (str(Path(cfg["out_dir"]) / "transcripts") if cfg.get("out_dir") else None)
    if not transcripts:
        raise SystemExit("Provide --config or --transcripts.")
    tdir = Path(transcripts).expanduser().resolve()
    manifest = build_manifest(tdir)
    manifest_path = tdir / "translation-manifest.json"
    write_json(manifest_path, manifest)
    write_tasks_md(tdir / "translation-tasks.md", manifest)

    print(f"Indexed videos: {manifest['total_indexed_videos']}  Hindi needing translation: {manifest['needs_translation']}")
    print(f"Translations OK: {manifest['ok']}  missing: {manifest['missing']}  invalid: {manifest['invalid']}")
    for row in manifest["entries"]:
        if row["status"] != "ok":
            print(f"  [{row['status'].upper()}] Video {row['n']:02d} ({row['id']}): {'; '.join(row['problems'])}")
            print(f"    source: {row['source_plain']}")
            print(f"    write:  {row['translation_path']}")
    if manifest["index_errors"]:
        print(f"Note: {len(manifest['index_errors'])} transcript index error entries (see fetch-report.json)")
    print(f"Manifest: {manifest_path}")
    print(f"Tasks: {tdir / 'translation-tasks.md'}")
    if args.strict and not manifest["complete"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
