#!/usr/bin/env python3
"""Step 3 - collect unit-wise YouTube lesson links from LPU LMS (or import existing JSON).

Usage:
  python s03_collect_lms_links.py --config "<out-dir>/master-config.json" --session lpu-online
  python s03_collect_lms_links.py --config "<out-dir>/master-config.json" --import-json "<file>.json"
  python s03_collect_lms_links.py --subject ECAP453 --out-dir "<dir>" --session lpu-online --refresh

Browser mode requires agent-browser CLI and an already logged-in active tab on the
LPU Online Videos page (/OnlineCourseVideo?cid=...). The script never handles
passwords/OTPs. If no browser mode is needed, existing <CODE>_youtube_lessons.json
is imported/reused automatically (use --refresh to force browser collection).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from common import load_config, now_iso, read_json, write_json, YOUTUBE_URL_RE

YOUTUBE_ID_RE = re.compile(r"(?:youtube\.com/watch\?v=|youtu\.be/)([A-Za-z0-9_-]{11})")


def find_agent_browser(override: str | None) -> list[str]:
    if override:
        return [override]
    env_override = os.environ.get("AGENT_BROWSER_EXE")
    if env_override:
        return [env_override]
    if sys.platform == "win32":
        cmd = shutil.which("agent-browser.cmd") or shutil.which("agent-browser")
        if cmd:
            bin_dir = Path(cmd).parent / "node_modules" / "agent-browser" / "bin"
            for exe_name in ("agent-browser-win32-x64.exe", "agent-browser-win32-arm64.exe"):
                exe_path = bin_dir / exe_name
                if exe_path.exists():
                    return [str(exe_path)]
            return ["cmd", "/c", cmd]
    exe = shutil.which("agent-browser")
    if exe:
        return [exe]
    raise SystemExit(
        "agent-browser CLI was not found. Install it (npm install -g agent-browser) "
        "or pass --agent-browser <path>."
    )


def parse_eval_output(stdout: str, stderr: str = ""):
    for text in ([stdout] + ([stderr] if stderr else [])):
        text = (text or "").strip()
        if not text:
            continue
        try:
            value = json.loads(text)
            if isinstance(value, str):
                try:
                    return json.loads(value)
                except json.JSONDecodeError:
                    return value
            return value
        except json.JSONDecodeError:
            pass
        for start_ch in ('"', "{", "["):
            idx = text.find(start_ch)
            if idx < 0:
                continue
            try:
                value, _ = json.JSONDecoder().raw_decode(text[idx:])
            except json.JSONDecodeError:
                continue
            if isinstance(value, str):
                try:
                    return json.loads(value)
                except json.JSONDecodeError:
                    return value
            return value
    raise RuntimeError(f"Could not parse agent-browser eval output: {stdout or stderr!r}")


class AgentBrowser:
    def __init__(self, argv_prefix: list[str], session: str, timeout: int = 90):
        self.argv_prefix = argv_prefix
        self.session = session
        self.timeout = timeout

    def eval(self, js: str):
        cmd = self.argv_prefix + ["--session", self.session, "eval", js]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=self.timeout)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"agent-browser eval timed out after {self.timeout}s") from exc
        out, err = (proc.stdout or "").strip(), (proc.stderr or "").strip()
        if proc.returncode != 0:
            raise RuntimeError(f"agent-browser eval failed (exit {proc.returncode}): {err or out or 'no output'}")
        return parse_eval_output(out, err)


PAGE_INFO_JS = """JSON.stringify({
  url: location.href,
  title: document.title,
  headings: [...document.querySelectorAll('h1,h2,h3,h4,h5')]
    .map(e => e.innerText.trim().replace(/\\s+/g, ' ')).filter(Boolean).slice(0, 25)
})"""

UNITS_JS = """JSON.stringify([...document.querySelectorAll('.lecture-title[href]')]
  .map((el, idx) => {
    const href = el.getAttribute('href') || '';
    const m = href.match(/^#collapse(\\d+)$/);
    if (!m) return null;
    const panel = document.getElementById('collapse' + m[1]);
    return {idx, unit: Number(m[1]), href,
      header: (el.innerText || '').trim().replace(/\\s+/g, ' '),
      rows: panel ? panel.querySelectorAll('a.cc-a').length : 0};
  }).filter(Boolean).sort((a, b) => a.unit - b.unit))"""


def unit_rows_js(unit: int) -> str:
    return f"""JSON.stringify([...document.querySelectorAll('#collapse{unit} a.cc-a')]
  .map(a => ({{
    text: (a.innerText || '').trim().replace(/\\s+/g, ' '),
    unitName: ((a.querySelector('.unit-name') || {{}}).innerText || '').trim().replace(/\\s+/g, ' '),
    onclick: a.getAttribute('onclick') || '',
    desc: a.getAttribute('data-topicdescription') || '',
    topic: a.getAttribute('data-topic') || '',
    dur: a.getAttribute('data-topicdur') || ''
  }})))"""


def click_unit_js(unit: int) -> str:
    return f"""(() => {{
  const el = document.querySelector('.lecture-title[href="#collapse{unit}"]');
  if (!el) return JSON.stringify({{clicked: false, reason: 'title not found'}});
  el.click();
  return JSON.stringify({{clicked: true}});
}})()"""


def normalize_label(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def scrape_course(ab: AgentBrowser, expand_timeout: float, verbose: bool) -> tuple[list[dict], dict]:
    info = ab.eval(PAGE_INFO_JS)
    if not isinstance(info, dict):
        raise RuntimeError(f"Unexpected page info: {info!r}")
    page_url = str(info.get("url", ""))
    if "/OnlineCourseVideo" not in page_url:
        raise SystemExit(
            "The active browser tab is not an LPU Online Videos page.\n"
            f"Current URL: {page_url}\n"
            "Log in manually, open E-Content -> your course -> E-Tutorial/Online Videos, "
            "select that tab, then rerun this command."
        )
    units_meta = ab.eval(UNITS_JS)
    if not isinstance(units_meta, list) or not units_meta:
        raise SystemExit("No unit accordions found (.lecture-title[href='#collapseN']). Wait for page load.")

    units, warnings = [], []
    total_rows, skipped_assessments = 0, 0
    for meta in units_meta:
        unit_no = int(meta["unit"])
        header = str(meta.get("header", "")).strip()
        rows = int(meta.get("rows") or 0)
        if rows == 0:
            ab.eval(click_unit_js(unit_no))
            for _attempt in range(2):
                deadline = time.time() + expand_timeout
                while time.time() < deadline:
                    time.sleep(0.5)
                    try:
                        rows = int(ab.eval(f"document.querySelectorAll('#collapse{unit_no} a.cc-a').length"))
                    except (TypeError, ValueError):
                        rows = 0
                    if rows > 0:
                        break
                if rows > 0:
                    break
                ab.eval(click_unit_js(unit_no))
            if rows == 0:
                warnings.append(f"Unit {unit_no}: accordion produced no rows after expansion")
        raw_rows = ab.eval(unit_rows_js(unit_no))
        if not isinstance(raw_rows, list):
            raw_rows = []
        total_rows += len(raw_rows)
        lectures = []
        for row in raw_rows:
            onclick = str(row.get("onclick", ""))
            if "showquiz" in onclick.lower():
                skipped_assessments += 1
                continue
            m = YOUTUBE_ID_RE.search(onclick)
            if not m:
                warnings.append(f"Unit {unit_no}: skipped row without YouTube link ({row.get('unitName') or row.get('text') or 'row'})")
                continue
            lecture = normalize_label(row.get("unitName") or row.get("text") or "")
            if not lecture:
                lecture = normalize_label(row.get("topic") or f"lecture-{len(lectures) + 1:02d}")
            lectures.append({
                "lecture": lecture,
                "title": str(row.get("desc") or row.get("topic") or "").strip(),
                "duration": str(row.get("dur") or "").strip(),
                "url": f"https://www.youtube.com/watch?v={m.group(1)}",
            })
        units.append({"unit": unit_no, "header": header, "rows_total": len(raw_rows), "lectures": lectures})
        if verbose:
            print(f"Unit {unit_no}: {len(lectures)} lectures ({len(raw_rows)} rows)")
    meta_out = {
        "page_url": page_url, "page_title": info.get("title", ""), "headings": info.get("headings", []),
        "total_rows": total_rows, "skipped_assessments": skipped_assessments, "warnings": warnings,
    }
    return units, meta_out


def normalize_lessons(data) -> tuple[list[dict], list[str]]:
    """Validate/normalize an existing lessons JSON list; return (units, warnings)."""
    warnings: list[str] = []
    if not isinstance(data, list) or not data:
        raise SystemExit("Lessons JSON must be a non-empty list of unit objects.")
    out_units = []
    seen_units = set()
    for idx, unit in enumerate(data):
        if not isinstance(unit, dict):
            raise SystemExit(f"Lessons JSON unit #{idx + 1} is not an object.")
        try:
            unit_no = int(unit.get("unit"))
        except (TypeError, ValueError):
            raise SystemExit(f"Lessons JSON unit #{idx + 1} has invalid unit number.")
        if unit_no in seen_units:
            raise SystemExit(f"Duplicate unit {unit_no} in lessons JSON.")
        seen_units.add(unit_no)
        lectures_in = unit.get("lectures")
        if not isinstance(lectures_in, list) or not lectures_in:
            warnings.append(f"Unit {unit_no}: no lectures in lessons JSON")
            lectures_in = []
        lectures = []
        for j, lec in enumerate(lectures_in, start=1):
            if not isinstance(lec, dict):
                raise SystemExit(f"Unit {unit_no} lecture #{j} is not an object.")
            url = str(lec.get("url", "")).strip()
            m = YOUTUBE_ID_RE.search(url)
            if not m:
                raise SystemExit(f"Unit {unit_no} lecture #{j} has invalid YouTube URL: {url!r}")
            lectures.append({
                "lecture": str(lec.get("lecture") or lec.get("topic") or f"lecture-{j:02d}").strip(),
                "title": str(lec.get("title") or lec.get("description") or "").strip(),
                "duration": str(lec.get("duration") or "").strip(),
                "url": f"https://www.youtube.com/watch?v={m.group(1)}",
            })
        out_units.append({
            "unit": unit_no,
            "header": str(unit.get("header") or f"unit-{unit_no:02d}").strip(),
            "rows_total": int(unit.get("rows_total") or len(lectures_in)),
            "lectures": lectures,
        })
    out_units.sort(key=lambda u: u["unit"])
    return out_units, warnings


def escape_md_cell(value: str) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def write_lessons_md(path: Path, subject: str, course_name: str, units: list[dict]) -> None:
    lines = [f"# {subject} - {course_name}" if course_name and course_name != subject else f"# {subject}", ""]
    lines.append("YouTube lecture links collected from the LPU LMS Online Videos page (unit-wise). Self-assessment entries are excluded.")
    lines += ["", "## Summary", "", "| Unit | Lectures |", "|---|---:|"]
    for u in units:
        lines.append(f"| Unit {u['unit']} | {len(u['lectures'])} |")
    total = sum(len(u["lectures"]) for u in units)
    lines += ["", f"**Total lectures:** {total}", ""]
    for u in units:
        lines += [f"## Unit {u['unit']} ({len(u['lectures'])} lectures)", "",
                  "| # | Lecture | Duration | Topic | YouTube link |", "|---|---|---|---:|---|"]
        for i, lec in enumerate(u["lectures"], start=1):
            dur = f"{lec['duration']} min" if lec["duration"] else ""
            url = lec["url"]
            lines.append("| " + " | ".join([
                str(i), escape_md_cell(lec["lecture"]), escape_md_cell(dur),
                escape_md_cell(lec["title"]), f"[{url}]({url})",
            ]) + " |")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def write_links_txt(path: Path, subject: str, units: list[dict]) -> None:
    lines = [f"# {subject} lesson links (unit-wise, deduplicated, order preserved)"]
    seen = set()
    for u in units:
        lines.append(f"# Unit {u['unit']} - {u['header']}")
        for lec in u["lectures"]:
            if lec["url"] in seen:
                lines.append(f"# duplicate skipped: {lec['url']}")
                continue
            seen.add(lec["url"])
            lines.append(lec["url"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="Collect LPU LMS YouTube links or import existing lessons JSON")
    ap.add_argument("--config", default=None)
    ap.add_argument("--subject", default=None)
    ap.add_argument("--course-name", default=None)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--session", default="lpu-online")
    ap.add_argument("--agent-browser", default=None)
    ap.add_argument("--expand-timeout", type=float, default=20.0)
    ap.add_argument("--import-json", default=None, help="Import an existing unit-wise lessons JSON")
    ap.add_argument("--refresh", action="store_true", help="Ignore cached lessons JSON and collect from browser")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    cfg = load_config(args.config) if args.config else {}
    subject = (args.subject or cfg.get("subject") or "").strip().upper()
    if not subject:
        raise SystemExit("Provide --config or --subject.")
    out_dir = Path(args.out_dir or cfg.get("out_dir") or ".").expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    course_name = args.course_name or cfg.get("course_name") or subject
    out_json = out_dir / f"{subject}_youtube_lessons.json"
    out_md = out_dir / f"{subject}_youtube_lessons.md"
    links_txt = out_dir / "links.txt"
    manifest_path = out_dir / "links-manifest.json"

    source = None
    warnings: list[str] = []
    meta: dict = {}
    units: list[dict] = []

    if args.import_json:
        source = ("import", Path(args.import_json).expanduser().resolve())
    elif not args.refresh and out_json.exists():
        source = ("cached-output", out_json)
    elif not args.refresh and cfg.get("links_json") and Path(cfg["links_json"]).exists():
        source = ("config-links", Path(cfg["links_json"]))
    else:
        source = ("browser", None)

    if source[0] in ("import", "cached-output", "config-links"):
        src_path = source[1]
        data = read_json(src_path)
        if data is None:
            raise SystemExit(f"Could not read lessons JSON: {src_path}")
        units, warnings = normalize_lessons(data)
        meta = {"source": source[0], "imported_from": str(src_path), "warnings": warnings}
    else:
        ab = AgentBrowser(find_agent_browser(args.agent_browser), args.session)
        units, meta = scrape_course(ab, args.expand_timeout, verbose=not args.quiet)
        meta["source"] = "browser"
        warnings = meta.get("warnings", [])
        meta["warnings"] = warnings

    urls = [lec["url"] for u in units for lec in u["lectures"]]
    unique_urls = sorted(set(urls))
    if not urls:
        raise SystemExit("No YouTube lecture links were found; nothing written.")
    if len(unique_urls) != len(urls):
        warnings.append(f"Found {len(urls)} lecture rows but {len(unique_urls)} unique YouTube URLs")
    invalid = [u for u in urls if not YOUTUBE_URL_RE.fullmatch(u)]
    if invalid:
        raise SystemExit(f"Invalid normalized URLs found: {invalid[:3]}")
    if any(not u["lectures"] for u in units):
        warnings.append("One or more units have zero lectures")

    out_json.write_text(json.dumps(units, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    write_lessons_md(out_md, subject, course_name, units)
    write_links_txt(links_txt, subject, units)

    manifest = {
        "schema": "lpu-master-prep-links/1",
        "subject": subject,
        "course_name": course_name,
        "source": meta.get("source"),
        "source_path": meta.get("imported_from") or meta.get("page_url"),
        "units": len(units),
        "lectures": len(urls),
        "unique_urls": len(unique_urls),
        "per_unit": {str(u["unit"]): len(u["lectures"]) for u in units},
        "skipped_assessments": meta.get("skipped_assessments"),
        "warnings": warnings,
        "generated_at": now_iso(),
        "files": {"json": str(out_json), "markdown": str(out_md), "links_txt": str(links_txt)},
    }
    write_json(manifest_path, manifest)

    print(f"Subject: {subject}")
    print(f"Source: {meta.get('source')}" + (f" ({meta.get('imported_from')})" if meta.get("imported_from") else ""))
    print(f"Units: {len(units)}  Lectures: {len(urls)}  Unique URLs: {len(unique_urls)}")
    for u in units:
        print(f"  Unit {u['unit']}: {len(u['lectures'])} lectures / {u['rows_total']} rows")
    print(f"JSON: {out_json}")
    print(f"Markdown: {out_md}")
    print(f"links.txt: {links_txt}")
    for w in warnings:
        print("WARN: " + w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
