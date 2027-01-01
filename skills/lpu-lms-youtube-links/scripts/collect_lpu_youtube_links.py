#!/usr/bin/env python3
"""Collect YouTube lecture links from an open LPU Online LMS Online Videos page.

Prerequisites:
  - agent-browser is installed and on PATH (or pass --agent-browser).
  - A browser session is already logged in to the LPU Online LMS and the active
    tab is the course's Online Videos page (/OnlineCourseVideo?cid=...).

The script never handles credentials. It expands each unit accordion, reads the
lesson rows, skips self-assessments, and writes JSON + Markdown files.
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

YOUTUBE_ID_RE = re.compile(r"(?:youtube\.com/watch\?v=|youtu\.be/)([A-Za-z0-9_-]{11})")
COLLAPSE_HREF_RE = re.compile(r"^#collapse(\d+)$")
YOUTUBE_URL_RE = re.compile(r"https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)[A-Za-z0-9_-]{11}")


def find_agent_browser(override: str | None) -> list[str]:
    """Return the argv prefix used to run agent-browser."""
    if override:
        return [override]

    env_override = os.environ.get("AGENT_BROWSER_EXE")
    if env_override:
        return [env_override]

    if sys.platform == "win32":
        cmd = shutil.which("agent-browser.cmd") or shutil.which("agent-browser")
        if cmd:
            shim_dir = Path(cmd).parent
            bin_dir = shim_dir / "node_modules" / "agent-browser" / "bin"
            for exe_name in (
                "agent-browser-win32-x64.exe",
                "agent-browser-win32-arm64.exe",
            ):
                exe_path = bin_dir / exe_name
                if exe_path.exists():
                    return [str(exe_path)]
            return ["cmd", "/c", cmd]

    exe = shutil.which("agent-browser")
    if exe:
        return [exe]
    raise SystemExit(
        "agent-browser was not found. Install it first (for example: npm install -g agent-browser) "
        "or pass --agent-browser <path>."
    )


class AgentBrowser:
    def __init__(self, argv_prefix: list[str], session: str, timeout: int = 90) -> None:
        self.argv_prefix = argv_prefix
        self.session = session
        self.timeout = timeout

    def eval(self, js: str):
        cmd = self.argv_prefix + ["--session", self.session, "eval", js]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"agent-browser eval timed out after {self.timeout}s") from exc
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        if proc.returncode != 0:
            raise RuntimeError(
                f"agent-browser eval failed (exit {proc.returncode}): {err or out or 'no output'}"
            )
        return parse_eval_output(out, err)


def parse_eval_output(stdout: str, stderr: str = ""):
    """Parse agent-browser's eval output, tolerating warning lines and JSON strings."""
    candidates = [stdout]
    if stderr:
        candidates.append(stderr)
    for text in candidates:
        text = text.strip()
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


PAGE_INFO_JS = """JSON.stringify({
  url: location.href,
  title: document.title,
  headings: [...document.querySelectorAll('h1,h2,h3,h4,h5')]
    .map(e => e.innerText.trim().replace(/\\s+/g, ' '))
    .filter(Boolean).slice(0, 25)
})"""

UNITS_JS = """JSON.stringify([...document.querySelectorAll('.lecture-title[href]')]
  .map((el, idx) => {
    const href = el.getAttribute('href') || '';
    const m = href.match(/^#collapse(\\d+)$/);
    if (!m) return null;
    const panel = document.getElementById('collapse' + m[1]);
    return {
      idx,
      unit: Number(m[1]),
      href,
      header: (el.innerText || '').trim().replace(/\\s+/g, ' '),
      rows: panel ? panel.querySelectorAll('a.cc-a').length : 0
    };
  })
  .filter(Boolean)
  .sort((a, b) => a.unit - b.unit))"""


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


def count_rows_js(unit: int) -> str:
    return f"document.querySelectorAll('#collapse{unit} a.cc-a').length"


def normalize_label(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def extract_youtube_id(onclick: str) -> str | None:
    match = YOUTUBE_ID_RE.search(onclick or "")
    return match.group(1) if match else None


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
            "select that tab, then rerun this script."
        )

    units_meta = ab.eval(UNITS_JS)
    if not isinstance(units_meta, list) or not units_meta:
        raise SystemExit(
            "No unit accordions were found. Wait for the Online Videos page to finish loading "
            "and confirm the page contains .lecture-title[href='#collapseN'] elements."
        )

    units: list[dict] = []
    warnings: list[str] = []
    total_rows = 0
    skipped_assessments = 0

    for meta in units_meta:
        unit_no = int(meta["unit"])
        href = meta["href"]
        header = str(meta.get("header", "")).strip()
        rows = int(meta.get("rows") or 0)

        if rows == 0:
            clicked = ab.eval(click_unit_js(unit_no))
            if verbose:
                print(f"Unit {unit_no}: expanding accordion ({clicked})")
            deadline = time.time() + expand_timeout
            while time.time() < deadline:
                time.sleep(0.5)
                rows_val = ab.eval(count_rows_js(unit_no))
                try:
                    rows = int(rows_val)
                except (TypeError, ValueError):
                    rows = 0
                if rows > 0:
                    break
            if rows == 0:
                # One retry in case the first click landed while the page was busy.
                ab.eval(click_unit_js(unit_no))
                deadline = time.time() + expand_timeout
                while time.time() < deadline:
                    time.sleep(0.5)
                    rows_val = ab.eval(count_rows_js(unit_no))
                    try:
                        rows = int(rows_val)
                    except (TypeError, ValueError):
                        rows = 0
                    if rows > 0:
                        break
            if rows == 0:
                warnings.append(f"Unit {unit_no}: accordion produced no rows after expansion")
                if verbose:
                    print(f"Unit {unit_no}: WARNING no rows loaded")

        raw_rows = ab.eval(unit_rows_js(unit_no))
        if not isinstance(raw_rows, list):
            raw_rows = []
        total_rows += len(raw_rows)

        lectures: list[dict] = []
        for row in raw_rows:
            onclick = str(row.get("onclick", ""))
            if "showquiz" in onclick.lower():
                skipped_assessments += 1
                continue
            video_id = extract_youtube_id(onclick)
            if not video_id:
                label = row.get("unitName") or row.get("text") or "row"
                warnings.append(f"Unit {unit_no}: skipped row without YouTube link ({label})")
                continue
            url = f"https://www.youtube.com/watch?v={video_id}"
            lecture = normalize_label(row.get("unitName") or row.get("text") or "")
            if not lecture:
                lecture = normalize_label(row.get("topic") or f"lecture-{len(lectures) + 1:02d}")
            title = str(row.get("desc") or row.get("topic") or "").strip()
            duration = str(row.get("dur") or "").strip()
            lectures.append(
                {
                    "lecture": lecture,
                    "title": title,
                    "duration": duration,
                    "url": url,
                }
            )

        unit_entry = {
            "unit": unit_no,
            "header": header,
            "rows_total": len(raw_rows),
            "lectures": lectures,
        }
        units.append(unit_entry)
        if verbose:
            print(f"Unit {unit_no}: {len(lectures)} lectures ({len(raw_rows)} rows)")

    # Validate every extracted URL and report duplicates rather than hiding them.
    all_urls = [lec["url"] for unit in units for lec in unit["lectures"]]
    unique_urls = {u for u in all_urls if YOUTUBE_URL_RE.fullmatch(u)}
    if len(unique_urls) != len(all_urls):
        warnings.append(
            f"Found {len(all_urls)} lecture rows but {len(unique_urls)} unique valid YouTube URLs"
        )

    meta_out = {
        "page_url": page_url,
        "page_title": info.get("title", ""),
        "headings": info.get("headings", []),
        "total_rows": total_rows,
        "skipped_assessments": skipped_assessments,
        "lecture_count": len(all_urls),
        "unique_url_count": len(unique_urls),
        "warnings": warnings,
    }
    return units, meta_out


def escape_md_cell(value: str) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def write_markdown(path: Path, subject: str, course_name: str, units: list[dict], meta: dict) -> None:
    lines: list[str] = []
    title = f"# {subject} - {course_name}" if course_name and course_name != subject else f"# {subject}"
    lines.append(title)
    lines.append("")
    lines.append(
        "YouTube lecture links collected from the LPU LMS Online Videos page (unit-wise). "
        "Self-assessment entries are excluded."
    )
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| Unit | Lectures |")
    lines.append("|---|---:|")
    for unit in units:
        lines.append(f"| Unit {unit['unit']} | {len(unit['lectures'])} |")
    total = sum(len(u["lectures"]) for u in units)
    lines.append("")
    lines.append(f"**Total lectures:** {total}")
    lines.append("")
    for unit in units:
        lines.append(f"## Unit {unit['unit']} ({len(unit['lectures'])} lectures)")
        lines.append("")
        lines.append("| # | Lecture | Duration | Topic | YouTube link |")
        lines.append("|---|---|---|---:|---|")
        for idx, lec in enumerate(unit["lectures"], start=1):
            duration = f"{lec['duration']} min" if lec["duration"] else ""
            url = lec["url"]
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(idx),
                        escape_md_cell(lec["lecture"]),
                        escape_md_cell(duration),
                        escape_md_cell(lec["title"]),
                        f"[{url}]({url})",
                    ]
                )
                + " |"
            )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def sanitize_filename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip()).strip("_")
    return cleaned or "lpu_course"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract unit-wise YouTube lecture links from the active LPU LMS Online Videos tab."
    )
    parser.add_argument("--session", default="lpu-online", help="agent-browser session name (default: lpu-online)")
    parser.add_argument("--subject", default="", help="Course/subject code, e.g. ECAP453 (used in output filenames)")
    parser.add_argument("--course-name", default="", help="Optional human-readable course name for the Markdown title")
    parser.add_argument("--out-dir", default=".", help="Directory for generated JSON and Markdown files")
    parser.add_argument("--agent-browser", default=None, help="Path to agent-browser executable (optional)")
    parser.add_argument("--expand-timeout", type=float, default=20.0, help="Seconds to wait per unit accordion")
    parser.add_argument("--quiet", action="store_true", help="Only print the final summary")
    args = parser.parse_args()

    ab_prefix = find_agent_browser(args.agent_browser)
    ab = AgentBrowser(ab_prefix, args.session)

    units, meta = scrape_course(ab, args.expand_timeout, verbose=not args.quiet)

    subject = args.subject.strip()
    if not subject:
        for heading in meta.get("headings", []):
            match = re.search(r"\b[A-Z]{2,}[A-Z0-9]{2,}\d{2,}\b", str(heading))
            if match:
                subject = match.group(0)
                break
    if not subject:
        subject = "lpu_course"
    safe_subject = sanitize_filename(subject)

    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{safe_subject}_youtube_lessons.json"
    md_path = out_dir / f"{safe_subject}_youtube_lessons.md"

    json_path.write_text(json.dumps(units, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    write_markdown(md_path, subject, args.course_name.strip(), units, meta)

    print(f"Subject: {subject}")
    print(f"Units: {len(units)}")
    print(f"Lectures: {meta['lecture_count']} ({meta['unique_url_count']} unique valid YouTube URLs)")
    print(f"Skipped self-assessments: {meta['skipped_assessments']}")
    for unit in units:
        print(f"  Unit {unit['unit']}: {len(unit['lectures'])} lectures / {unit['rows_total']} rows")
    print(f"JSON: {json_path}")
    print(f"Markdown: {md_path}")
    if meta["warnings"]:
        print("Warnings:")
        for warning in meta["warnings"]:
            print(f"  - {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
