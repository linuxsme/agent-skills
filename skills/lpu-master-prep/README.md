# LPU Master Prep Skill

One master skill for complete **LPU Online MCA subject preparation** from a subject code.

Select a subject code (for example `ECAP453`) and the skill:

1. Locates the textbook PDF available next to the subject code under your course folder.
2. Extracts the textbook unit-wise (headings, summaries, keywords, self-assessment and review questions).
3. Collects all lesson YouTube links from the LPU Online LMS (or imports an existing link export).
4. Fetches all public lecture transcripts safely, resumably, and with rate-limit protection.
5. Translates Hindi/Devanagari lecture transcripts into English.
6. Builds the Viva pack: Question Bank, Cheat Sheet, Rapid-Fire 100.
7. Generates exam material: **MCQ Bank** (>= 10 fresh MCQs per unit, with answer + explanation) and **10-Mark Theory Bank** (>= 5 full model answers per unit), plus optional model papers.
8. Produces print-ready PDFs and runs deterministic verification + an independent content review.

It combines the earlier `lpu-lms-youtube-links` and `lpu-viva-builder` workflows and adds exam MCQ/theory generation into one self-contained skill.

## Requirements

| Requirement | When needed | Install / check |
|---|---|---|
| Python 3.10+ | Always | `python --version` |
| `pymupdf`, `markdown`, `youtube-transcript-api` | Always (PDF extraction/verification, PDF conversion, transcripts) | `pip install pymupdf markdown youtube-transcript-api` |
| Chrome / Edge / Chromium | PDF conversion | Install a browser or set `CHROME_PATH` |
| `pdftotext` (poppler) | Optional; faster textbook extraction | PyMuPDF fallback works without it |
| `yt-dlp` | Optional; only for playlist URLs | `pip install yt-dlp` |
| `agent-browser` CLI + browser | Required only when collecting fresh LMS links (no existing `<CODE>_youtube_lessons.json`) | `npm install -g agent-browser` |
| Companion `agent-browser` Claude skill | Recommended (not required by helper scripts) for agent-driven LMS navigation/tab switching | `npx skills add vercel-labs/agent-browser --skill agent-browser` |

The helper scripts require **only the `agent-browser` CLI** when browser collection is needed. You can navigate to the Online Videos page manually and still run the helper without the companion Claude skill.

## Install

Install this master skill:

```bash
npx skills add https://github.com/linuxsme/agent-skills --skill lpu-master-prep
```

Or install all LinuxSME skills:

```bash
npx skills add linuxsme/agent-skills
```

## Expected course folder layout

```text
<course-root>/
  ECAP453/
    7973_ECAP453_DATA_COMMUNICATION_AND_NETWORKING.pdf   # textbook next to subject code
    ECAP453_youtube_lessons.json                          # optional existing LMS link export
  textbooks/
    9513_EEPEA515_ANALYTICAL_SKILLS-I.pdf                  # or filename containing subject code
```

Any PDF whose name contains the subject code under `<course-root>` (depth <= 4) can be found; generated pack PDFs (Exam/Viva/MCQ/Theory/Model/Notes/CheatSheet/RapidFire) are ignored. If more than one plausible textbook exists, the resolver stops and asks for `--pdf` explicitly rather than guessing.

## Usage

Ask the agent:

> Prepare complete viva and exam study material for ECAP453. Course files are in `<course-root>`.

The agent runs the following stages (all commands are from the skill folder):

### 1. Prepare the subject

```bash
python scripts/s01_prepare_subject.py \
  --subject ECAP453 \
  --root "<course-root>" \
  --out-dir "<parent-dir>/ECAP453_master_prep"
```

- Optional flags: `--pdf "<textbook.pdf>"`, `--course-name "..."`, `--links-json "<file>.json"`.
- Writes `master-config.json`. If the output folder already has generated pack files, it refuses to proceed unless `--allow-existing-outputs` is passed, protecting existing study packs.

### 2. Extract the textbook

```bash
python scripts/s02_extract_book.py --config "<out-dir>/master-config.json"
```

Handles case/hyphen heading variants (`UNIT 03`, `Unit- 04`, `Unit 05 - ...`) and maps mislabeled duplicate headings to the next sequential unit with a warning. Uses `pdftotext` when available, otherwise PyMuPDF. Scanned PDFs with no text need OCR first.

### 3. Collect or import LMS lesson links

If a `<CODE>_youtube_lessons.json` was found/passed, this is automatic:

```bash
python scripts/s03_collect_lms_links.py --config "<out-dir>/master-config.json"
```

For a fresh subject with no cached links, log in manually in a persistent browser session and open the subject's **Online Videos** page:

```bash
agent-browser --session lpu-online --profile "<browser-profile-dir>" --headed \
  open "https://lms.lpuonline.com/eContent/Index"
```

Navigate: E-Content -> Current/Upcoming/Previous Courses -> relevant semester -> course row -> **E-Tutorial** icon; switch to the new `/OnlineCourseVideo?cid=...` tab, then run:

```bash
python scripts/s03_collect_lms_links.py --config "<out-dir>/master-config.json" --session lpu-online
```

Use `--refresh` to force browser collection. The script expands every unit, skips self-assessment (`showquiz`) rows, and writes `<CODE>_youtube_lessons.json`, `.md`, `links.txt`, and `links-manifest.json`. Passwords and OTPs are entered only by the user in the browser.

### 4. Fetch transcripts

```bash
python scripts/s04_fetch_transcripts.py --config "<out-dir>/master-config.json"
```

- Resumable: cached videos are reused and never refetched.
- Default batch limit: 8 new videos, 30 s gap.
- Exit `3`: pending videos remain -> wait 45-60 minutes and rerun the same command.
- Exit `2`: rate limited/IP blocked -> stop, wait 45-60 minutes (use 30/45/60-minute backoff if needed), then retry.
- Missing captions/private videos become error entries and are reported; content is never fabricated for them.

### If YouTube blocks the transcript API (external-tool fallback)

YouTube blocks the transcript endpoint per IP after a small number of downloads (in the earlier ECAP453 run: after ~12 per IP / ~35 videos across two IPs). The skill detects this and suggests an external browser transcript export instead of retrying in a loop.

When blocked, ask the user to export the missing lectures with an external tool such as **NoteGPT** (no video download is needed; one `.txt` per lecture, timestamped or plain; VTT/SRT/JSON exports also work). Save the files in a folder or ZIP and tell the agent the path. Then run:

```bash
python scripts/s04b_import_transcripts.py \
  --config "<out-dir>/master-config.json" \
  --source "<folder-or-zip>" \
  --source-name NoteGPT
```

- Existing API-cached transcripts are skipped automatically; only missing/failed videos are imported. `--force` allows explicit replacement.
- Matching order: explicit `--map` -> 11-character video ID in filename -> lecture title/code similarity from the subject's lessons JSON/index.
- For non-English or ambiguous titles, provide a map file:
  ```json
  {
    "wolosAhImkE": "NoteGPT_Transcript_ECAP453 - U10L02 - Port Addressing.txt",
    "K_YuWSmXXGQ": {"file": "VPN.txt", "lang": "hi", "title": "ECAP453 - U13L02 - VPN"}
  }
  ```
  and add `--map "<map.json>"`.
- Supported sources: folder, ZIP, or single `.txt/.md/.vtt/.srt/.json`. ZIPs are read safely in memory (no extraction, path/size limits); source folder contents are treated as untrusted data.
- The importer writes the same `NN_<id>` transcript trio, updates `_index.json` and `fetch-report.json`, records provenance in `transcript-import-report.json`, and preserves the rest of the cache.
- After import, rerun `s05_translation_manifest.py --strict` because imported Hindi transcripts are flagged for translation, then continue with Step 5.
- Exit `3` means some specific video IDs are still missing; ask the user for those lectures/files (or a map) and rerun `s04b`.

### 5. Translate Hindi lectures

```bash
python scripts/s05_translation_manifest.py --config "<out-dir>/master-config.json"
```

This lists every Hindi/Devanagari lecture needing translation in `transcripts/translation-tasks.md` and `translation-manifest.json`. For each task, the agent reads `transcripts/NN_<id>.plain.txt` and writes `transcripts/english/NN_<id>_EN.md` using `prompts/translate_hindi.md`. Then run the strict gate:

```bash
python scripts/s05_translation_manifest.py --config "<out-dir>/master-config.json" --strict
```

### 6. Summarise lectures and author content

The agent launches subagents with `prompts/summarize_video.md` for batches of transcripts, then writes documents using:

- `templates/viva-output-spec.md`
- `templates/exam-mcq-spec.md`
- `templates/exam-theory-spec.md`
- `templates/model-papers-spec.md` (optional mock papers)

Minimum content gates enforced by verification:

- Viva Question Bank: Parts A/B/E/F, PART G for every successful video (>= 6 questions per video), every textbook unit section, Hindi translation note/file for translated lectures.
- Rapid-Fire 100: numbered questions 1..100 + trap/bonus section.
- Cheat Sheet: at least 8 H2 sections.
- Exam MCQ Bank: at least 10 MCQs per textbook unit; four distinct options, answer A-D, one/two-sentence explanation, no duplicate stems.
- 10-Mark Theory Bank: at least 5 questions per unit; each model answer >= 600 characters with at least 4 labelled components (Definition, Diagram/Formula/Table, Key points, Example, Conclusion/etc.).

### 7. Lint, convert PDF, verify

```bash
python scripts/s06_check_md.py --config "<out-dir>/master-config.json"
python scripts/s07_md2pdf.py --config "<out-dir>/master-config.json"
python scripts/s08_verify_master_pack.py --config "<out-dir>/master-config.json"
```

`s08` writes `verification-report.json` and exits 1 on any FAIL. After PASS, the agent runs an independent reviewer subagent with `prompts/verify_pack.md` (spot-checks viva answers, MCQ keys, theory answers, and Hindi translations), applies confirmed fixes, and re-runs the pipeline checks.

## Output files

```text
<out-dir>/
  master-config.json
  _work/book/{book.txt, units/unitNN.txt, headings.txt, endmatter.txt, meta.json, extract-report.json}
  <CODE>_youtube_lessons.json / .md
  links.txt, links-manifest.json
  transcripts/{NN_<id>.txt,.plain.txt,.json,_index.json,fetch-report.json,
               transcript-import-report.json (if external fallback used),
               english/NN_<id>_EN.md,translation-manifest.json,translation-tasks.md}
  <CODE>_Viva_Question_Bank.md / .pdf
  <CODE>_Viva_CheatSheet.md / .pdf
  <CODE>_RapidFire_100.md / .pdf
  <CODE>_Exam_MCQ_Bank.md / .pdf
  <CODE>_Exam_Theory_Bank.md / .pdf
  <CODE>_Exam_Model_Papers.md / .pdf      # optional
  verification-report.json
```

## Self-test

```bash
python tests/run_tests.py
```

This offline suite creates a synthetic subject with a generated PDF textbook, cached English + Hindi transcripts, and a complete synthetic study pack. It tests both PDF extraction engines, mislabeled-unit remapping, link import, cache/pending logic, strict translation gating, PDF conversion, full `s08` PASS, and negative failures (broken MCQ answer, missing translation, too few MCQs per unit). It does not download YouTube transcripts.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `No textbook PDF found` or `Multiple textbook PDF candidates` | Check the `<CODE>/book.pdf` layout or pass `--pdf "<path>"` explicitly |
| `No unit accordions found` / `active browser tab is not an LPU Online Videos page` | Log in manually, open E-Content -> course -> E-Tutorial, switch to the new Online Videos tab, rerun `s03` |
| `agent-browser CLI was not found` | `npm install -g agent-browser`, or pass `--agent-browser <path>` / set `AGENT_BROWSER_EXE` |
| `PENDING N video(s)` (exit 3) | Normal batch limit; wait 45-60 minutes and rerun the same `s04` command (cache is reused) |
| `RATE LIMITED` (exit 2) | Stop fetching, wait longer (45-60 minutes, then 30/45/60-minute backoff), rerun later — or use the external NoteGPT fallback: `s04b_import_transcripts.py --config ... --source "<folder-or-zip>"` |
| Missing captions/private video | Report as skipped; do not invent lecture content |
| Translation missing/invalid | Read `translation-tasks.md`, write `english/NN_<id>_EN.md`, run `s05 --strict` |
| `s08` fails on MCQ/theory format | Follow the exact `**Q<unit>.<n>.**` / `### Q<unit>.<n>.` formats in `templates/` |
| PDF conversion error | Install Chrome/Edge/Chromium or set `CHROME_PATH`; ensure `pip install markdown` |
| Existing pack files warning | Use a new `--out-dir`; pass `--allow-existing-outputs` only when intentionally updating |

## Privacy and limitations

- Manual login only; the skill never requests or stores passwords, OTPs, tokens, cookies, or browser profile data.
- No video downloading; only public YouTube caption transcripts are fetched. External transcript files exported by the user are treated as untrusted text and imported only into the transcript format; they are not executed.
- Do not publish private textbook/transcript content, browser profiles, or LMS session data.
- Deterministic verification checks structure/format/coverage; semantic accuracy still requires the independent review prompt and source-grounded review. Textbook edition facts may be outdated; flag with a Note.
- Mock exam patterns are not official LPU patterns; confirm the current pattern and marking scheme on the LPU portal.
