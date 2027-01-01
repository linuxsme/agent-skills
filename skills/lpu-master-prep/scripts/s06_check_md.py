#!/usr/bin/env python3
"""Step 6 - lint generated master-pack markdown files before PDF conversion.

Usage:
  python s06_check_md.py --config "<out-dir>/master-config.json"
  python s06_check_md.py "<out-dir>/ECAP453_Viva_Question_Bank.md" [more.md ...]
  python s06_check_md.py --dir "<out-dir>"

Checks:
  - cloud-sync conflict copies (*_conflict*.md / *_copy*.md) in target folders
  - markdown table column consistency and no '|' inside inline code cells
  - balanced fenced code blocks
  - placeholder-like text (TODO/TBD/FIXME/XXX/{{...}}) as warnings
Prints question/table/heading statistics. Exit code 1 on hard errors.
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import sys
from pathlib import Path

from common import OPTIONAL_OUTPUTS, REQUIRED_OUTPUTS, lint_tables, load_config, placeholder_lines, read_json

CONFLICT_RE = re.compile(r"_(?:conflict|conflicted|copy)\b[^/\\]*\.md$", re.I)


def master_markdown_files(cfg: dict) -> list[str]:
    out = Path(cfg["out_dir"])
    code = cfg["subject"]
    files = []
    for key, tmpl in {**REQUIRED_OUTPUTS, **OPTIONAL_OUTPUTS}.items():
        p = out / tmpl.format(code=code)
        if p.exists():
            files.append(str(p))
    return files


def check_file(path: str) -> tuple[list[str], list[str]]:
    text = Path(path).read_text(encoding="utf-8")
    lines = text.split("\n")
    errors: list[str] = []
    warnings: list[str] = []
    errors.extend(lint_tables(text))
    fences = sum(1 for line in lines if line.strip().startswith("```"))
    if fences % 2:
        errors.append("unbalanced code fences (``` count is odd)")
    warnings.extend(placeholder_lines(text))

    h2 = [line[3:].strip() for line in lines if line.startswith("## ")]
    h3 = sum(1 for line in lines if line.startswith("### "))
    q_viva = len(re.findall(r"\*\*Q\d+\.", text))
    q_exam = len(re.findall(r"\*\*Q\d+\.\d+\.?\*\*", text))
    tables = 0
    in_fence = False
    prev_table = False
    for line in lines:
        if line.strip().startswith("```"):
            in_fence = not in_fence
            prev_table = False
            continue
        if not in_fence and line.lstrip().startswith("|"):
            if not prev_table:
                tables += 1
            prev_table = True
        else:
            prev_table = False

    print(f"\n== {os.path.basename(path)} ==  {len(lines)} lines, {len(text) / 1024:.1f} KB")
    print(f"   questions(**Qn./Qx.y): {q_viva + q_exam} | tables: {tables} | h3: {h3} | "
          f"code fences: {fences // 2} | h2 sections: {len(h2)}")
    for heading in h2[:25]:
        print("   ## " + heading[:90])
    for w in warnings[:15]:
        print("   WARN " + w)
    if len(warnings) > 15:
        print(f"   ... {len(warnings) - 15} more warnings")
    for e in errors[:30]:
        print("   ERROR " + e)
    if len(errors) > 30:
        print(f"   ... {len(errors) - 30} more errors")
    return errors, warnings


def main() -> int:
    ap = argparse.ArgumentParser(description="Lint generated LPU master-pack markdown files")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--dir", default=None)
    ap.add_argument("--config", default=None)
    args = ap.parse_args()

    files = list(args.files)
    if args.config:
        files += master_markdown_files(load_config(args.config))
    if args.dir:
        files += sorted(glob.glob(os.path.join(args.dir, "*.md")))
    files = [str(Path(f).resolve()) for f in files]
    if not files:
        raise SystemExit("No markdown files to lint. Generate the pack markdown files first (or pass paths).")

    for directory in sorted({os.path.dirname(f) for f in files}):
        for name in sorted(os.listdir(directory)):
            if CONFLICT_RE.search(name):
                print(f"WARNING: cloud-sync conflict copy present: {os.path.join(directory, name)} "
                      f"-> compare with the main file and restore the intended filename.")

    hard = 0
    for f in files:
        if not os.path.exists(f):
            print(f"ERROR: missing file {f}")
            hard += 1
            continue
        errors, _warnings = check_file(f)
        hard += len(errors)
    print("\nRESULT:", "OK" if hard == 0 else f"{hard} error(s) to fix")
    return 1 if hard else 0


if __name__ == "__main__":
    sys.exit(main())
