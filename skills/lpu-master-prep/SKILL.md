---
name: lpu-master-prep
description: End-to-end LPU Online MCA subject preparation master skill. Given a subject code, it locates the textbook PDF next to the subject, collects all LMS YouTube lesson links, fetches transcripts, translates Hindi lectures to English, builds the viva pack, and generates exam MCQ and 10-mark theory banks with PDFs and verification. Use when the user selects an LPU subject code and asks for complete viva + exam preparation material, textbook-based MCQs, 10-mark questions, lecture links/translations, or a full study pack.
---

# LPU Master Prep (Subject Code -> Complete Viva + Exam Pack)

Master pipeline that combines the LPU LMS YouTube link collector and the LPU Viva Builder, then adds English translation of Hindi lectures, an exam MCQ bank, and a 10-mark theory bank. The agent orchestrates the steps; deterministic helper scripts handle discovery, extraction, fetching, validation, PDF conversion, and verification.

## Master plan (what happens for a subject)

1. **Select subject code** (for example `ECAP453`) and locate the textbook PDF next to the code under the course root.
2. **Extract the textbook** unit-wise (headings, end-matter, review questions).
3. **Collect all lesson links** from LPU Online LMS (or reuse an existing `<CODE>_youtube_lessons.json`).
4. **Fetch all lecture transcripts** safely and resumably (cached, batch-limited, rate-limit aware).
5. **Translate Hindi lectures to English** where captions are Hindi/Devanagari.
6. **Summarise lectures** and **build the Viva pack**: Question Bank, Cheat Sheet, Rapid-Fire 100.
7. **Generate exam material**: MCQ Bank (>= 10 per unit) and 10-Mark Theory Bank (>= 5 per unit), with optional model papers.
8. **Lint -> PDF -> deterministic verification -> independent content review -> final report**.
9. Optional: publish the finished PDFs when the user asks (use `linuxsme-r2-upload`).

Interpret "MCA and 10 marks" in the user request as **MCQs and 10-mark descriptive questions**. Ask only if the user explicitly means something else by MCA.

## Quick start

> Prepare complete study material for ECAP453. Course files are in `<course-root>`.

Or invoke `/lpu-master-prep`.

Set the output folder explicitly so existing packs are never overwritten:

```bash
OUT="<parent-dir>/ECAP453_master_prep"
```

Run commands from this skill folder (or use paths relative to this `SKILL.md`).

## Requirements

- **Python 3.10+**
- Python packages: `pymupdf`, `markdown`, `youtube-transcript-api` (required); `yt-dlp` only if using playlist URLs.
- **Chrome / Edge / Chromium** for headless PDF conversion (or set `CHROME_PATH`).
- `pdftotext` (poppler) optional; PyMuPDF fallback is built in.
- **For fresh LMS link collection only:** `agent-browser` CLI (`npm install -g agent-browser`) plus a browser, and manual login to `https://lms.lpuonline.com/`. The companion `agent-browser` Claude skill is recommended for navigation but is not required by the helper scripts. If an existing `<CODE>_youtube_lessons.json` is present, no browser is needed.
- Internet access to YouTube for uncached transcripts and oEmbed titles.

Never put passwords, OTPs, cookies, tokens, or local secret paths into skill files or chat.

## Inputs and subject layout

The resolver (`s01`) expects one of these layouts under `--root`:

```text
<course-root>/
  ECAP453/
    7973_ECAP453_DATA_COMMUNICATION_AND_NETWORKING.pdf   # textbook next to subject code
    ECAP453_youtube_lessons.json                          # optional existing LMS link export
  textbooks/
    9513_EEPEA515_ANALYTICAL_SKILLS-I.pdf                  # filename containing the code also works
```

Generated study-pack PDFs (names containing Exam/Viva/MCQ/Theory/Model/Notes/CheatSheet/RapidFire/etc.) are ignored. If several textbook candidates remain, the script stops and asks for `--pdf` instead of guessing.

## Step 1 - Resolve the subject and textbook

```bash
python scripts/s01_prepare_subject.py \
  --subject ECAP453 \
  --root "<course-root>" \
  --out-dir "<parent-dir>/ECAP453_master_prep"
```

Optional: `--pdf "<textbook.pdf>"`, `--course-name "..."`, `--links-json "<...>_youtube_lessons.json>"`. Re-run with the same arguments to resume; existing generated pack files trigger a safety stop unless `--allow-existing-outputs` is passed.

This writes `<out-dir>/master-config.json` with subject, course name, textbook path/hash, out folder, and discovered links JSON.

## Step 2 - Extract the textbook

```bash
python scripts/s02_extract_book.py --config "<out-dir>/master-config.json"
```

Outputs go to `<out-dir>/_work/book/`: `book.txt`, `units/unitNN.txt`, `headings.txt`, `endmatter.txt`, `meta.json`, `extract-report.json`. Read `headings.txt` and `endmatter.txt` fully; open unit files only for exact wording/formulas/numbers.

The extractor handles case/hyphen variants (`UNIT 03`, `Unit- 04`, `Unit 05 - ...`), maps mislabeled duplicate headings to the next sequential unit with a warning, and falls back between `pdftotext` and PyMuPDF. If it reports zero units, inspect the warning and do not proceed blindly. Scanned/image-only textbooks need OCR first.

## Step 3 - Collect or import all LMS lesson links

If `s01` found an existing `<CODE>_youtube_lessons.json` (or you pass `--import-json`), this step imports/normalizes it and writes `links.txt` without needing a browser:

```bash
python scripts/s03_collect_lms_links.py --config "<out-dir>/master-config.json"
```

For a fresh subject with no cached links:

1. Open the LMS in a persistent visible browser session:
   ```bash
   agent-browser --session lpu-online --profile "<browser-profile-dir>" --headed \
     open "https://lms.lpuonline.com/eContent/Index"
   ```
2. Ask the user to log in and complete any OTP manually. Never ask for or store credentials.
3. Navigate to the requested subject: Current/Upcoming/Previous Courses -> relevant semester -> course row -> **E-Tutorial** icon. This opens the Online Videos page (`/OnlineCourseVideo?cid=...`) usually in a new tab; switch to that tab.
4. Run:
   ```bash
   python scripts/s03_collect_lms_links.py \
     --config "<out-dir>/master-config.json" \
     --session lpu-online
   ```

Use `--refresh` to force browser collection even if a cached JSON exists. The script expands every unit accordion, extracts YouTube links/topics/durations, skips `showquiz` self-assessments, and writes `<CODE>_youtube_lessons.json`, `.md`, `links.txt`, and `links-manifest.json`. Confirm every unit has lectures and unique URL count equals lecture count.

## Step 4 - Fetch all transcripts safely

```bash
python scripts/s04_fetch_transcripts.py --config "<out-dir>/master-config.json"
```

- Default batch limit is 8 new videos with a 30 s gap. Exit code **3** means pending videos remain: wait a 45-60 minute cooldown and rerun the same command; cached videos are reused and never refetched.
- Exit code **2** means YouTube rate-limited/IP-blocked the fetch. Stop; wait longer (memory rule: 45-60 minutes, with 30/45/60-minute backoff if needed); do not tight-loop retry.
- Missing/private captions become error entries in `fetch-report.json`/`_index.json`; report skipped videos honestly and never fabricate their content. If captions are unavailable or the API stays blocked, use the external-tool fallback below instead of fabricating content.
- `--max-new 0` checks cache/pending without fetching (useful for verification).

Outputs: `transcripts/NN_<id>.txt`, `.plain.txt`, `.json`, `_index.json`, `fetch-report.json`.

### If YouTube blocks the transcript API (external-tool fallback)

YouTube's transcript endpoint rate-limits per IP (the earlier ECAP453 run was blocked after ~12
downloads per IP / ~35 videos across two IPs). When `s04` exits **2** or repeated attempts stay
blocked, suggest the user export only the missing lecture transcripts with an external browser
tool such as **NoteGPT** (no video download needed; one `.txt` per lecture, timestamped or plain,
named with the video ID or lecture title; VTT/SRT/JSON exports also work), save them in a folder
or ZIP, and give you the path. Then import them with the fallback script:

```bash
python scripts/s04b_import_transcripts.py \
  --config "<out-dir>/master-config.json" \
  --source "<folder-or-zip>" \
  --source-name NoteGPT
```

- Existing cached API transcripts are preserved; only missing/failed videos are filled (use `--force` only if the user wants replacements).
- Files auto-match by 11-character video ID in the filename, then by lecture title/code similarity. If a title is non-English, generic, or ambiguous, create a JSON map and pass `--map "<map.json>"`:
  `{"<VIDEO_ID>": "file.txt", "<VIDEO_ID2>": {"file": "sub/clip.txt", "lang": "hi", "title": "..."}}`
- The importer writes the same `NN_<id>` file trio, updates `_index.json` and clears imported IDs from `fetch-report.json` pending state, and records provenance in `transcript-import-report.json`.
- After import, rerun `s05_translation_manifest.py --strict` (imported Hindi transcripts are flagged for translation) and continue with Step 5. If any IDs remain unfilled, request those specific files/IDs from the user and rerun `s04b`.

## Step 5 - Translate Hindi lectures to English

```bash
python scripts/s05_translation_manifest.py --config "<out-dir>/master-config.json"
```

This writes `transcripts/translation-manifest.json` and `transcripts/translation-tasks.md`. For every entry with `needs_translation`/`devanagari` true (and status `missing` or `invalid`):

1. Read the source `transcripts/NN_<id>.plain.txt` completely.
2. Write a faithful, complete English translation to `transcripts/english/NN_<id>_EN.md` using `prompts/translate_hindi.md` (can batch subagents 3-5 at a time).
3. Include `# Video NN - <title>`, the YouTube URL/id, a note that it is translated from Hindi auto-captions, multiple paragraphs, English technical terms, and restored garbled terms. Do not summarize or invent content.
4. Re-run and gate strictly:
   ```bash
   python scripts/s05_translation_manifest.py --config "<out-dir>/master-config.json" --strict
   ```
   Do not author viva/exam content from untranslated Hindi captions; fix all missing/invalid translations first.

## Step 6 - Summarise lectures

Launch 2-3 background subagents in batches of 3-5 videos using `prompts/summarize_video.md` with `{{COURSE_CODE}}`, `{{COURSE_NAME}}`, and `{{FILE_LIST}}` filled with `.plain.txt` files and validated English translations for Hindi lectures. Review their output critically for garbled terms before writing any document.

## Step 7 - Author the study pack

Use the templates in `templates/`:

- `templates/viva-output-spec.md` -> `<CODE>_Viva_Question_Bank.md`, `<CODE>_Viva_CheatSheet.md`, `<CODE>_RapidFire_100.md`
- `templates/exam-mcq-spec.md` -> `<CODE>_Exam_MCQ_Bank.md` (minimum 10 fresh MCQs per textbook unit; 4 options, answer, explanation)
- `templates/exam-theory-spec.md` -> `<CODE>_Exam_Theory_Bank.md` (minimum 5 ten-mark questions per unit; full model answers with >= 4 labelled components and >= 600 characters)
- `templates/model-papers-spec.md` -> optional `<CODE>_Exam_Model_Papers.md` when mock exams are requested

Ground all facts in the textbook or English/translated transcripts. Flag outdated textbook facts with a short "*Note:*". Keep every unit in textbook order and cover every video in PART G. If the output folder already has final markdown files, do not overwrite them without explicit user approval; update in place only when the user asks.

## Step 8 - Lint, convert to PDF, verify

```bash
python scripts/s06_check_md.py --config "<out-dir>/master-config.json"
python scripts/s07_md2pdf.py --config "<out-dir>/master-config.json"
python scripts/s08_verify_master_pack.py --config "<out-dir>/master-config.json"
```

`s08` deterministically checks: textbook extraction/unit coverage, lesson-link artifacts, transcript cache/pending/rate-limit state, Hindi translations, viva Parts A/B/E/F/G + per-video sections/questions, rapid-fire 1..100, cheat-sheet sections, MCQ format/answers/explanations/unit minimums/duplicates, 10-mark answer length/components/unit minimums, table/fence/placeholder lint, and PDF sanity. It writes `<out-dir>/verification-report.json` and exits 1 on any FAIL.

After automated PASS, run an independent reviewer subagent (not a summariser) with `prompts/verify_pack.md`, filling the document/source paths. It samples viva answers, MCQ keys, 10-mark answers, and Hindi translations. Apply confirmed WRONG/UNSUPPORTED/NEEDS-NOTE fixes, regenerate PDFs if markdown changed, and re-run `s06`/`s07`/`s08`. Final report must state what was machine-verified, what the independent reviewer sampled, what was fixed, and what remained unverified. Never claim "fully verified".

## Step 9 - Report and optional publishing

List output paths, PDF page counts, unit/lecture/MCQ/10-mark/video-question counts, number of Hindi translations created, skipped videos/errors, extraction warnings, and verification summary. Mention limitations (caption quality, textbook edition, official exam pattern). Optional R2 publishing only when the user asks; use `linuxsme-r2-upload` with overwrite protection and verify the public URL/SHA-256.

## Output layout

```text
<out-dir>/
  master-config.json
  _work/book/{book.txt, units/unitNN.txt, headings.txt, endmatter.txt, meta.json}
  <CODE>_youtube_lessons.json/.md
  links.txt
  links-manifest.json
  transcripts/{NN_<id>.txt,.plain.txt,.json,_index.json,fetch-report.json,transcript-import-report.json,english/NN_<id>_EN.md,translation-manifest.json,translation-tasks.md}
  <CODE>_Viva_Question_Bank.md/.pdf
  <CODE>_Viva_CheatSheet.md/.pdf
  <CODE>_RapidFire_100.md/.pdf
  <CODE>_Exam_MCQ_Bank.md/.pdf
  <CODE>_Exam_Theory_Bank.md/.pdf
  <CODE>_Exam_Model_Papers.md/.pdf   # optional
  verification-report.json
```

## Self-test

```bash
python tests/run_tests.py
```

The suite builds a synthetic subject with a generated PDF textbook, cached English/Hindi transcripts (no network), and a complete synthetic pack; it tests both extraction engines, mislabeled unit headings, link import, cache/pending logic, strict translation gates, PDF conversion, full `s08` PASS, and negative failures (broken MCQ answer, missing Hindi translation, too few MCQs per unit).

## Safety and limits

- Manual LMS login only; the skill never handles passwords/OTP/tokens or bypasses access controls.
- No video downloading; transcripts are fetched only from public YouTube captions.
- Do not publish private textbook/transcript content or browser profile/session data.
- Deterministic verification checks structure/format; semantic accuracy still needs the independent review prompt and careful agent review. Never invent facts to fill missing sources.
- Mock exam patterns are not official LPU patterns; tell the user to confirm the latest pattern on the LPU portal.
