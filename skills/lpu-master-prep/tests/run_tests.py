#!/usr/bin/env python3
"""Self-test suite for the LPU Master Prep skill.

Run:
  python tests/run_tests.py

Uses a synthetic subject (DEMO101), a tiny generated PDF textbook, synthetic cached
transcripts (no network/YouTube access), and temporary folders. Requires Python 3.10+,
PyMuPDF, python-markdown, and Chrome/Edge/Chromium for the PDF stage. Skips only the
PDF-conversion portion if PyMuPDF/Chrome is unavailable, but all structural tests still run.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import common  # noqa: E402
import s02_extract_book as s02  # noqa: E402
import s04_fetch_transcripts as s04  # noqa: E402
import s04b_import_transcripts as s04b  # noqa: E402


def run_script(name: str, *args: str, timeout: int = 300) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-X", "utf8", str(SCRIPTS / name), *args]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def ok(proc: subprocess.CompletedProcess, msg: str = ""):
    if proc.returncode != 0:
        raise AssertionError(f"{msg}\nCMD failed rc={proc.returncode}\nSTDOUT:\n{proc.stdout[-3000:]}\nSTDERR:\n{proc.stderr[-3000:]}")


def make_textbook_pdf(path: Path):
    import fitz  # PyMuPDF
    doc = fitz.open()
    pages = [
        "CONTENT\nUnit 1: Demo Unit One 1\nUnit 2: Demo Unit Two 5\n",
        "Unit 01: Demo Unit One\nCONTENTS\nObjectives\n1.1 Topic Alpha\nBody of unit one.\nSummary\nKeywords\nSelf Assessment\nReview Questions\nWhat is alpha?",
        "Unit one continued. Alpha is a basic demo concept used for testing.",
        "Unit- 02: Demo Unit Two\nCONTENTS\nObjectives\n2.1 Topic Beta\nBody of unit two.\nSummary\nKeywords\nSelf Assessment\nReview Questions\nWhat is beta?",
        "Unit two continued. Beta is the second demo concept used for testing.",
    ]
    for text in pages:
        page = doc.new_page()
        page.insert_text((50, 60), text, fontsize=10)
    doc.save(str(path))
    doc.close()


def write_fixture_docs(out: Path, code: str = "DEMO101"):
    """Write valid synthetic viva/exam/cheatsheet/rapidfire markdown into out."""
    # Viva Question Bank
    viva = [
        f"# {code} - Demo Subject - LPU Online MCA Viva Question Bank",
        "",
        "**Course:** DEMO101 - Demo Subject (MCA Sem 1, LPU Online)",
        "**Sources used:** LPU e-textbook Demo Subject + 2 lecture transcripts",
        "",
        "## PART A - UNIT-WISE QUESTION BANK",
        "",
        "### UNIT 1 - Demo Unit One",
        "**Q1.** What is alpha?",
        "Alpha is the first demo concept. It is used only in this synthetic test fixture.",
        "",
        "### UNIT 2 - Demo Unit Two",
        "**Q2.** What is beta?",
        "Beta is the second demo concept. It builds on alpha in the test fixture.",
        "",
        "## PART B - COMPARISON TABLES",
        "| Item | Alpha | Beta |",
        "|---|---|---|",
        "| Meaning | first | second |",
        "",
        "## PART C - PRACTICAL & FORMULA QUESTIONS",
        "Formula: beta = alpha + 1.",
        "",
        "## PART D - SCENARIO QUESTIONS",
        "Scenario: choose alpha or beta appropriately.",
        "",
        "## PART E - FULL MOCK VIVA",
        "Examiner: Define alpha. Student: It is the first demo concept.",
        "",
        "## PART F - COMMON MISTAKES TO AVOID",
        "1. Do not confuse alpha with beta.",
        "",
        "## PART G - QUESTIONS FROM THE VIDEO LESSONS",
        "",
        "### Video 01 - U01L01 - Demo Lecture One",
        "**Source:** https://www.youtube.com/watch?v=AAAAAAAAAAA - Transcript: `01_AAAAAAAAAAA.txt` - **Unit 1 - Alpha**",
        "*In one line:* Introduces alpha for the synthetic test.",
        "",
    ]
    for i in range(1, 7):
        viva += [f"**Q{i}.** Viva question {i} about alpha?", f"Answer {i} is grounded in the demo transcript."]
    viva += [
        "",
        "### Video 02 - U01L02 - Demo Lecture Two *(lecture in Hindi -> English translation)*",
        "**Source:** https://www.youtube.com/watch?v=BBBBBBBBBBB - Transcript: `02_BBBBBBBBBBB.txt` - Translated transcript: `english/02_BBBBBBBBBBB_EN.md` - **Unit 2 - Beta**",
        "*In one line:* Introduces beta from a Hindi lecture translated to English.",
        "",
    ]
    for i in range(7, 13):
        viva += [f"**Q{i}.** Viva question {i} about beta?", f"Answer {i} is grounded in the translated demo lecture."]
    (out / f"{code}_Viva_Question_Bank.md").write_text("\n".join(viva) + "\n", encoding="utf-8")

    # Cheat sheet: >= 8 H2 sections
    cheat = [f"# {code} Visual Cheat Sheet", ""]
    for i in range(1, 10):
        cheat += [f"## Section {i} - Key Point", f"- Point {i} about demo concepts.", ""]
    (out / f"{code}_Viva_CheatSheet.md").write_text("\n".join(cheat) + "\n", encoding="utf-8")

    # Rapid-fire 100 rows + trap section
    rapid = [f"# {code} RapidFire 100", "", "## Questions", "", "| # | Question | Answer |", "|---|---|---|"]
    for i in range(1, 101):
        rapid.append(f"| {i} | Rapid question {i}? | Answer {i}. |")
    rapid += ["", "## Trap / Bonus Questions", "", "| Question | Correct answer |", "|---|---|", "| Trap 1? | Yes. |", ""]
    (out / f"{code}_RapidFire_100.md").write_text("\n".join(rapid) + "\n", encoding="utf-8")

    # Exam MCQ bank: 10 per unit
    mcq = [f"# {code} - Demo Subject: Exam MCQ Bank", "",
           "**Course:** DEMO101 - Demo Subject (LPU Online MCA)", "",
           "## How to use this bank", "Attempt one unit at a time and read every explanation.", ""]
    for unit, title, concept in ((1, "Demo Unit One", "alpha"), (2, "Demo Unit Two", "beta")):
        mcq += [f"## Unit {unit} - {title} (10 MCQs)", ""]
        for j in range(1, 11):
            mcq += [
                f"**Q{unit}.{j}.** Question {j} about {concept} in demo unit {unit}?",
                f"- **A.** wrong option one for {concept} {j}",
                f"- **B.** correct option for {concept} {j}",
                f"- **C.** wrong option two for {concept} {j}",
                f"- **D.** wrong option three for {concept} {j}",
                "**Answer:** B",
                f"**Explanation:** Option B correctly states the fact about {concept} from the demo textbook.",
                "",
            ]
    (out / f"{code}_Exam_MCQ_Bank.md").write_text("\n".join(mcq) + "\n", encoding="utf-8")

    # 10-mark theory bank: 5 per unit, >= 600 chars and 5 labelled parts per answer
    theory = [f"# {code} - Demo Subject: 10-Mark Theory Question Bank", "",
              "**Course:** DEMO101 - Demo Subject (LPU Online MCA)", "",
              "## How to write a 10-mark answer", "Use headings and a diagram or formula.", ""]
    filler = ("This model answer explains the concept in simple exam-oriented language with a clear "
              "definition, labelled diagram or formula, detailed key points, a concrete example, and a "
              "closing conclusion suitable for a ten-mark LPU examination answer. ") * 4
    for unit, title, concept in ((1, "Demo Unit One", "alpha"), (2, "Demo Unit Two", "beta")):
        theory += [f"# UNIT {unit} - {title}", "", "## 10-mark questions", ""]
        for j in range(1, 6):
            theory += [
                f"### Q{unit}.{j}. Explain {concept} question {j} with a diagram and example.",
                f"**Definition.** {concept} is a demo concept for unit {unit}.",
                "**Diagram.**",
                "```",
                f"{concept} -> topic -> example",
                "```",
                "**Key points.**",
                f"- **Point 1:** {filler}",
                f"- **Point 2:** This is a distinct point for question {j}.",
                "**Example.** A short worked example using the demo textbook values.",
                "**Conclusion.** This concludes the ten-mark answer for the question.",
                "",
            ]
    (out / f"{code}_Exam_Theory_Bank.md").write_text("\n".join(theory) + "\n", encoding="utf-8")

    # Hindi-to-English translation fixture
    (out / "transcripts" / "english").mkdir(parents=True, exist_ok=True)
    translation = (
        "# Video 02 - Demo Lecture Two\n\n"
        "**URL:** https://www.youtube.com/watch?v=BBBBBBBBBBB\n"
        "**Source:** Hindi auto-captions, translated into English. Technical terms are kept in English.\n\n"
        "Welcome to the lecture. Today we explain beta, which builds on alpha from the previous lecture. "
        "The definition of beta is given in the textbook and is useful for exam answers.\n\n"
        "**Key points.** Beta has a clear structure, an example, and a conclusion. This paragraph is long enough "
        "to validate paragraph structure and content completeness without being a placeholder.\n"
    )
    (out / "transcripts" / "english" / "02_BBBBBBBBBBB_EN.md").write_text(translation, encoding="utf-8")


class MasterSkillTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lpu_master_test_"))
        self.root = self.tmp / "courses"
        self.subject_dir = self.root / "DEMO101"
        self.subject_dir.mkdir(parents=True)
        self.pdf = self.subject_dir / "7973_DEMO101_DEMO_SUBJECT.pdf"
        make_textbook_pdf(self.pdf)
        self.links = self.subject_dir / "DEMO101_youtube_lessons.json"
        links = [
            {"unit": 1, "header": "unit-01", "rows_total": 2, "lectures": [
                {"lecture": "1. Lecture-01", "title": "Demo Lecture One", "duration": "10.00",
                 "url": "https://www.youtube.com/watch?v=AAAAAAAAAAA"}]},
            {"unit": 2, "header": "unit-02", "rows_total": 2, "lectures": [
                {"lecture": "1. Lecture-02", "title": "Demo Lecture Two", "duration": "12.00",
                 "url": "https://www.youtube.com/watch?v=BBBBBBBBBBB"}]},
        ]
        self.links.write_text(json.dumps(links), encoding="utf-8")
        self.out = self.tmp / "out"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def seed_transcripts(self):
        tdir = self.out / "transcripts"
        tdir.mkdir(parents=True, exist_ok=True)
        plain_en = "Welcome to the synthetic demo lecture about alpha. " * 20
        plain_hi = "नमस्ते विद्यार्थियों आज हम बीटा के बारे में पढ़ेंगे। " * 20
        (tdir / "01_AAAAAAAAAAA.plain.txt").write_text(plain_en, encoding="utf-8")
        (tdir / "01_AAAAAAAAAAA.txt").write_text(plain_en, encoding="utf-8")
        meta_en = {"n": 1, "id": "AAAAAAAAAAA", "url": "https://www.youtube.com/watch?v=AAAAAAAAAAA",
                   "lang": "en", "generated": True, "chars": len(plain_en), "devanagari": False,
                   "needs_translation": False, "title": "Demo Lecture One"}
        (tdir / "01_AAAAAAAAAAA.json").write_text(json.dumps({"meta": meta_en, "snippets": []}), encoding="utf-8")
        (tdir / "02_BBBBBBBBBBB.plain.txt").write_text(plain_hi, encoding="utf-8")
        (tdir / "02_BBBBBBBBBBB.txt").write_text(plain_hi, encoding="utf-8")
        meta_hi = {"n": 2, "id": "BBBBBBBBBBB", "url": "https://www.youtube.com/watch?v=BBBBBBBBBBB",
                   "lang": "hi", "generated": True, "chars": len(plain_hi), "devanagari": True,
                   "needs_translation": True, "title": "Demo Lecture Two"}
        (tdir / "02_BBBBBBBBBBB.json").write_text(json.dumps({"meta": meta_hi, "snippets": []}), encoding="utf-8")

    def build_prepared(self):
        ok(run_script("s01_prepare_subject.py", "--subject", "DEMO101", "--root", str(self.root),
                      "--out-dir", str(self.out)), "s01")
        cfg = self.out / "master-config.json"
        ok(run_script("s02_extract_book.py", "--config", str(cfg)), "s02")
        ok(run_script("s03_collect_lms_links.py", "--config", str(cfg), "--quiet"), "s03")
        self.seed_transcripts()
        ok(run_script("s04_fetch_transcripts.py", "--config", str(cfg), "--max-new", "0", "--quiet"), "s04 cache")
        write_fixture_docs(self.out)
        ok(run_script("s05_translation_manifest.py", "--config", str(cfg), "--strict"), "s05")
        return cfg

    def test_common_helpers(self):
        self.assertGreater(common.devanagari_ratio("नमस्ते"), 0.8)
        self.assertEqual(common.devanagari_ratio("hello"), 0.0)
        self.assertEqual(common.lint_tables("| A | B |\n|---|---|\n| 1 | 2 |\n"), [])
        self.assertTrue(common.lint_tables("| A | B |\n|---|---|\n| 1 |\n"))
        problems, _ = common.translation_problems(
            "# Video 1 - demo\n**URL:** https://www.youtube.com/watch?v=AAAAAAAAAAA\n"
            "Hindi auto-captions translated into English.\n\nOne paragraph of translated lecture text.",
            {"n": 1, "id": "AAAAAAAAAAA"}, 100)
        self.assertFalse(problems)

    def test_s01_resolution_and_ambiguity(self):
        r1 = run_script("s01_prepare_subject.py", "--subject", "DEMO101", "--root", str(self.root),
                        "--out-dir", str(self.out))
        ok(r1, "s01")
        cfg = json.loads((self.out / "master-config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["subject"], "DEMO101")
        self.assertEqual(cfg["course_name"], "Demo Subject")
        self.assertEqual(Path(cfg["pdf"]).resolve(), self.pdf.resolve())
        self.assertEqual(Path(cfg["links_json"]).resolve(), self.links.resolve())
        # Ambiguity: a second textbook-like PDF in the same subject folder must fail without --pdf.
        second = self.subject_dir / "9999_DEMO101_OTHER_BOOK.pdf"
        make_textbook_pdf(second)
        r2 = run_script("s01_prepare_subject.py", "--subject", "DEMO101", "--root", str(self.root),
                        "--out-dir", str(self.tmp / "out2"))
        self.assertNotEqual(r2.returncode, 0)
        self.assertIn("Multiple textbook PDF candidates", r2.stderr + r2.stdout)

    def test_extraction_both_engines_and_mislabeled_heading(self):
        out1 = self.tmp / "book_text"
        ok(run_script("s02_extract_book.py", "--pdf", str(self.pdf), "--out-dir", str(out1), "--engine", "pdftotext"),
           "pdftotext")
        meta1 = json.loads((out1 / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual([u["unit"] for u in meta1["units"]], [1, 2])
        out2 = self.tmp / "book_mupdf"
        ok(run_script("s02_extract_book.py", "--pdf", str(self.pdf), "--out-dir", str(out2), "--engine", "pymupdf"),
           "pymupdf")
        meta2 = json.loads((out2 / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual([u["unit"] for u in meta2["units"]], [1, 2])
        # Reuse path is idempotent.
        r3 = run_script("s02_extract_book.py", "--pdf", str(self.pdf), "--out-dir", str(out1), "--engine", "pdftotext")
        ok(r3, "reuse")
        self.assertIn("Reusing existing extraction", r3.stdout)
        # Mislabeled duplicate unit heading is mapped sequentially with a warning.
        pages = [
            "Unit 01: First\nCONTENTS\nSummary Keywords Review Questions",
            "Unit 02: Second\nCONTENTS\nSummary Keywords Review Questions",
            "Unit 02: Third duplicate\nCONTENTS\nSummary Keywords Review Questions",
            "Unit 04: Fourth\nCONTENTS\nSummary Keywords Review Questions",
        ]
        starts, warnings = s02.find_unit_starts(pages)
        self.assertEqual([u for _, u, _ in starts], [1, 2, 3, 4])
        self.assertTrue(any("Mislabeled" in w for w in warnings))

    def test_transcript_helpers(self):
        self.assertTrue(s04.is_rate_limit_error(RuntimeError("IpBlocked: too many requests 429")))
        self.assertFalse(s04.is_rate_limit_error(ValueError("Transcripts disabled")))
        ids, units = s04.extract_ids("# Unit 1\nhttps://www.youtube.com/watch?v=AAAAAAAAAAA\n# Unit 2\nBBBBBBBBBBB\n")
        self.assertEqual(ids, ["AAAAAAAAAAA", "BBBBBBBBBBB"])
        self.assertEqual(units, {"AAAAAAAAAAA": 1, "BBBBBBBBBBB": 2})
        self.assertTrue(s04.is_rate_limit_error(RuntimeError("RequestBlocked")))

    def test_s04_pending_and_cache(self):
        cfg = self.out / "master-config.json"
        ok(run_script("s01_prepare_subject.py", "--subject", "DEMO101", "--root", str(self.root),
                      "--out-dir", str(self.out)), "s01")
        ok(run_script("s02_extract_book.py", "--config", str(cfg)), "s02")
        ok(run_script("s03_collect_lms_links.py", "--config", str(cfg), "--quiet"), "s03")
        # No cache and max-new 0 -> pending exit 3, no network attempted.
        r = run_script("s04_fetch_transcripts.py", "--config", str(cfg), "--max-new", "0", "--quiet")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        report = json.loads((self.out / "transcripts" / "fetch-report.json").read_text(encoding="utf-8"))
        self.assertEqual(len(report["pending"]), 2)
        self.seed_transcripts()
        r2 = run_script("s04_fetch_transcripts.py", "--config", str(cfg), "--max-new", "0", "--quiet")
        ok(r2, "cache reuse")
        report2 = json.loads((self.out / "transcripts" / "fetch-report.json").read_text(encoding="utf-8"))
        self.assertEqual(report2["cached"], 2)
        self.assertEqual(report2["pending"], [])
        # Manifest catches a missing Hindi translation in strict mode.
        r3 = run_script("s05_translation_manifest.py", "--config", str(cfg), "--strict")
        self.assertEqual(r3.returncode, 1)
        self.assertIn("missing", r3.stdout.lower())

    def test_external_import_noteGPT_fallback_after_block(self):
        cfg = self.out / "master-config.json"
        ok(run_script("s01_prepare_subject.py", "--subject", "DEMO101", "--root", str(self.root),
                      "--out-dir", str(self.out)), "s01")
        ok(run_script("s02_extract_book.py", "--config", str(cfg)), "s02")
        ok(run_script("s03_collect_lms_links.py", "--config", str(cfg), "--quiet"), "s03")
        self.seed_transcripts()
        # Simulate a YouTube block: video 2 never fetched, fetch-report marks it pending.
        for p in (self.out / "transcripts").glob("02_BBBBBBBBBBB*"):
            p.unlink()
        r = run_script("s04_fetch_transcripts.py", "--config", str(cfg), "--max-new", "0", "--quiet")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        report = json.loads((self.out / "transcripts" / "fetch-report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["pending"], ["BBBBBBBBBBB"])

        # Helpers: safe ZIP paths and NoteGPT timestamp parsing.
        self.assertTrue(s04b.safe_zip_name("folder/transcript.txt"))
        self.assertFalse(s04b.safe_zip_name("../evil.txt"))
        chunks = s04b.parse_external_file(
            "note.txt", "00:00:01 - 00:00:10\n" + "नमस्ते विद्यार्थियों " * 12 + "\n")
        self.assertEqual(len(chunks), 1)
        self.assertGreater(len(chunks[0][2]), 40)

        # User exports the missing lecture with NoteGPT (filename has title/code, no ID).
        src = self.tmp / "notegpt_export"
        src.mkdir()
        (src / "NoteGPT_Transcript_DEMO101 - U02L01 - Demo Lecture Two.txt").write_text(
            "00:00:01 - 00:01:00\n" + ("नमस्ते विद्यार्थियों आज हम बीटा के बारे में पढ़ेंगे। " * 12) + "\n\n"
            "00:01:01 - 00:02:00\n" + ("यह दूसरा भाग है और इसमें बीटा के उदाहरण दिए गए हैं। " * 12) + "\n",
            encoding="utf-8")
        r_imp = run_script("s04b_import_transcripts.py", "--config", str(cfg), "--source", str(src),
                           "--source-name", "NoteGPT")
        ok(r_imp, "s04b NoteGPT fallback")
        self.assertIn("BBBBBBBBBBB", r_imp.stdout)
        import_report = json.loads((self.out / "transcripts" / "transcript-import-report.json").read_text(encoding="utf-8"))
        self.assertEqual(len(import_report["imported"]), 1)
        self.assertEqual(import_report["imported"][0]["id"], "BBBBBBBBBBB")
        self.assertTrue(import_report["imported"][0]["needs_translation"])
        self.assertIn(import_report["imported"][0]["match_method"], {"video-id-filename", "title-match"})
        idx = json.loads((self.out / "transcripts" / "_index.json").read_text(encoding="utf-8"))
        by_id = {e["id"]: e for e in idx}
        self.assertEqual(set(by_id), {"AAAAAAAAAAA", "BBBBBBBBBBB"})
        self.assertEqual(by_id["BBBBBBBBBBB"]["source"], "NoteGPT external transcript")
        self.assertEqual(by_id["AAAAAAAAAAA"]["source"] if "source" in by_id["AAAAAAAAAAA"] else "", "")
        report2 = json.loads((self.out / "transcripts" / "fetch-report.json").read_text(encoding="utf-8"))
        self.assertEqual(report2["pending"], [])
        self.assertIn("external_import", report2)
        self.assertTrue((self.out / "transcripts" / "02_BBBBBBBBBBB.plain.txt").exists())

        # Imported Hindi must still pass the strict translation gate before content generation.
        r_s05 = run_script("s05_translation_manifest.py", "--config", str(cfg), "--strict")
        self.assertEqual(r_s05.returncode, 1)
        translation = (
            "# Video 02 - Demo Lecture Two\n\n"
            "**URL:** https://www.youtube.com/watch?v=BBBBBBBBBBB\n"
            "**Source:** Hindi auto-captions, translated into English. Technical terms are kept in English.\n\n"
            "Welcome students. Today we learn about beta and its examples. The first part defines beta clearly "
            "and connects it to the earlier lecture about alpha.\n\n"
            "The second part gives worked examples and exam points for beta. This completes the English "
            "translation of the imported NoteGPT lecture."
        )
        (self.out / "transcripts" / "english" / "02_BBBBBBBBBBB_EN.md").write_text(translation, encoding="utf-8")
        ok(run_script("s05_translation_manifest.py", "--config", str(cfg), "--strict"), "s05 after import")

    def test_external_import_zip_and_explicit_map(self):
        import zipfile
        cfg = self.out / "master-config.json"
        ok(run_script("s01_prepare_subject.py", "--subject", "DEMO101", "--root", str(self.root),
                      "--out-dir", str(self.out)), "s01")
        ok(run_script("s02_extract_book.py", "--config", str(cfg)), "s02")
        ok(run_script("s03_collect_lms_links.py", "--config", str(cfg), "--quiet"), "s03")
        zpath = self.tmp / "external_transcripts.zip"
        plain1 = "Welcome to the demo lecture about alpha. " * 12
        plain2 = "Welcome to the demo lecture about beta. " * 12
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("exports/random name for alpha.txt", plain1)
            zf.writestr("exports/BBBBBBBBBBB.txt", plain2)
        map_path = self.tmp / "map.json"
        map_path.write_text(json.dumps({
            "AAAAAAAAAAA": {"file": "exports/random name for alpha.txt", "title": "Mapped Alpha Lecture", "lang": "en"}
        }), encoding="utf-8")
        r = run_script("s04b_import_transcripts.py", "--config", str(cfg), "--source", str(zpath),
                       "--source-name", "NoteGPT", "--map", str(map_path))
        ok(r, "s04b ZIP + map")
        idx = json.loads((self.out / "transcripts" / "_index.json").read_text(encoding="utf-8"))
        by_id = {e["id"]: e for e in idx}
        self.assertEqual(set(by_id), {"AAAAAAAAAAA", "BBBBBBBBBBB"})
        self.assertEqual(by_id["AAAAAAAAAAA"]["title"], "Mapped Alpha Lecture")
        self.assertEqual(by_id["AAAAAAAAAAA"]["source_file"], "exports/random name for alpha.txt")
        self.assertEqual(by_id["BBBBBBBBBBB"]["source_file"], "exports/BBBBBBBBBBB.txt")
        imp = json.loads((self.out / "transcripts" / "transcript-import-report.json").read_text(encoding="utf-8"))
        methods = {r["id"]: r["match_method"] for r in imp["imported"]}
        self.assertEqual(methods["AAAAAAAAAAA"], "explicit-map")
        self.assertEqual(methods["BBBBBBBBBBB"], "video-id-filename")
        self.assertEqual(imp["unfilled_ids"], [])

    def test_s04b_no_match_reports_guidance(self):
        cfg = self.out / "master-config.json"
        ok(run_script("s01_prepare_subject.py", "--subject", "DEMO101", "--root", str(self.root),
                      "--out-dir", str(self.out)), "s01")
        ok(run_script("s02_extract_book.py", "--config", str(cfg)), "s02")
        ok(run_script("s03_collect_lms_links.py", "--config", str(cfg), "--quiet"), "s03")
        src = self.tmp / "unknown_source"
        src.mkdir()
        (src / "something_unrelated.txt").write_text("Unrelated transcript text that will not match any lecture title. " * 5, encoding="utf-8")
        r = run_script("s04b_import_transcripts.py", "--config", str(cfg), "--source", str(src))
        self.assertEqual(r.returncode, 1)
        self.assertIn("No transcript files matched", r.stderr + r.stdout)
        self.assertIn("--map", r.stderr + r.stdout)
        rep = json.loads((self.out / "transcripts" / "transcript-import-report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep["imported"], [])
        self.assertEqual(set(rep["unfilled_ids"]), {"AAAAAAAAAAA", "BBBBBBBBBBB"})

    def test_end_to_end_and_negative_verification(self):
        chrome = any(p and os.path.exists(p) for p in [
            os.environ.get("CHROME_PATH"),
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "/usr/bin/google-chrome", "/usr/bin/chromium",
        ])
        try:
            import markdown  # noqa: F401
            import fitz  # noqa: F401
            have_pdf = True
        except Exception:  # noqa: BLE001
            have_pdf = False
        cfg = self.build_prepared()
        ok(run_script("s06_check_md.py", "--config", str(cfg)), "s06")
        if not (have_pdf and chrome):
            self.skipTest("PyMuPDF/markdown/Chrome unavailable; skipped PDF conversion + full s08 pass")
        ok(run_script("s07_md2pdf.py", "--config", str(cfg), timeout=600), "s07")
        r = run_script("s08_verify_master_pack.py", "--config", str(cfg))
        ok(r, "s08 pass")
        report = json.loads((self.out / "verification-report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["summary"]["fail"], 0)
        self.assertGreater(report["summary"]["pass"], 20)
        self.assertTrue(report["pdfs"])

        # Negative 1: malformed MCQ (answer removed) must fail verification.
        mcq_path = self.out / "DEMO101_Exam_MCQ_Bank.md"
        original = mcq_path.read_text(encoding="utf-8")
        broken = original.replace("**Answer:** B", "**Answer:**", 1)
        mcq_path.write_text(broken, encoding="utf-8")
        r_bad = run_script("s08_verify_master_pack.py", "--config", str(cfg))
        self.assertEqual(r_bad.returncode, 1)
        self.assertIn("exam-mcq-format", r_bad.stdout)
        mcq_path.write_text(original, encoding="utf-8")

        # Negative 2: missing Hindi translation must fail verification.
        trans = self.out / "transcripts" / "english" / "02_BBBBBBBBBBB_EN.md"
        backup = trans.read_text(encoding="utf-8")
        trans.unlink()
        r_missing = run_script("s08_verify_master_pack.py", "--config", str(cfg))
        self.assertEqual(r_missing.returncode, 1)
        self.assertIn("translation-02", r_missing.stdout)
        trans.write_text(backup, encoding="utf-8")

        # Negative 3: too few MCQs per unit must fail verification.
        thin = original.replace("**Q1.10.**", "**Q1.10.**", 1)
        # Remove one complete Q1.10 block by truncating from its marker to the next Unit heading.
        start = original.index("**Q1.10.**")
        end = original.index("## Unit 2")
        mcq_path.write_text(original[:start] + original[end:], encoding="utf-8")
        r_thin = run_script("s08_verify_master_pack.py", "--config", str(cfg))
        self.assertEqual(r_thin.returncode, 1)
        self.assertIn("exam-mcq-unit-1", r_thin.stdout)
        mcq_path.write_text(original, encoding="utf-8")


if __name__ == "__main__":
    unittest.main(verbosity=2)
