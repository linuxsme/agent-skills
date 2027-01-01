---
name: lpu-viva-builder
description: Build an LPU Online MCA viva preparation pack (question bank, cheat sheet, 100-question rapid-fire test, print-ready PDFs) for any course/subject from its textbook PDF and public YouTube lecture links. Use whenever the user asks to prepare viva questions, a viva question bank, a cheat sheet, rapid-fire questions or revision material for an LPU Online course, update an existing question bank with new lecture links, or publish the finished PDFs.
---

# LPU Online MCA Viva Builder

Turns raw course inputs into a consistent, tested study pack. Helper scripts, prompts, and templates are bundled in this skill folder; run commands from the skill directory or use paths relative to this `SKILL.md`.

## Quick start

- **New subject:**
  > Prepare viva for ECAP458 — PDF at `<subject>/book.pdf`, links in `<subject>/links.txt`
- **Add videos to an existing bank:**
  > Update the ECAP457 question bank with these links: ...
- **Publish:**
  > Upload the finished PDFs and give me the public links.
- Or invoke `/lpu-viva-builder`.

## Inputs to collect

Ask only for what is missing:

- Course code and name, programme (e.g. LPU Online MCA), semester, and viva date if known
- Textbook PDF path
- YouTube links: pasted list, a `links.txt` file, or a playlist URL
- If updating existing material: path of the existing `*_Viva_Question_Bank.md`

## Subject folder layout

Use a subject folder chosen by the user:

```text
<subject>/
  <textbook>.pdf
  links.txt                 # one YouTube URL or 11-char video ID per line
  transcripts/              # s02 output: NN_<id>.txt / .plain.txt / .json / _index.json / english/
  _work/book/               # s01 output: units/unitNN.txt, headings.txt, endmatter.txt, meta.json
  <CODE>_Viva_Question_Bank.md / .pdf
  <CODE>_Viva_CheatSheet.md / .pdf
  <CODE>_RapidFire_100.md / .pdf
  verification-report.json
```

## Step 1 — Extract the textbook

```bash
python scripts/s01_extract_book.py --pdf "<pdf>" --out-dir "<subject>/_work/book"
```

Read `headings.txt` and `endmatter.txt` fully — they give unit titles, numbered headings, keywords, self-assessment and review questions (the examinable scope). Open `units/unitNN.txt` only for sections needing exact wording, formulas, or numbers. If `pdftotext` is missing, the script can use PyMuPDF.

## Step 2 — Fetch YouTube transcripts

```bash
python scripts/s02_fetch_youtube.py --out "<subject>/transcripts" --links "<subject>/links.txt"
# alternatives: --urls "url1 url2 ..."  or  --playlist "<playlist url>"
```

The fetcher is resumable and cache-safe; new links appended later continue numbering. Read `_index.json` for each video's title, language, character count, and `devanagari` flag. Report errors such as private videos or missing captions.

If YouTube reports IP blocking / rate limits, do **not** retry in a tight loop. Wait for a cooldown or use another network or machine you are authorized to use to fetch the missing transcripts, copy the `NN_<id>.*` files into `<subject>/transcripts/`, then rerun `s02` with cached links to rebuild `_index.json`. Use a conservative `--sleep` value. This skill ships no remote-host credentials or private keys.

## Step 3 — Hindi (Devanagari) lectures to English

For every entry with `devanagari: true`:

1. Read `NN_<id>.plain.txt`.
2. Write a cleaned, faithful English translation to `<subject>/transcripts/english/NN_<id>_EN.md`.
   Include the video URL, id, a note that it is translated from Hindi auto-captions, paragraphs, English technical terms, and restored garbled terms.
3. In Part G, mark the heading with *(lecture in Hindi → English translation)* and cite the English file.

## Step 4 — Summarise English transcripts in parallel

Launch 3 background subagents, splitting the English transcripts into batches of 3–5. Give them `prompts/summarize_video.md` with `{{COURSE_CODE}}`, `{{COURSE_NAME}}`, and `{{FILE_LIST}}` filled in (paths of `.plain.txt` files and titles). Do Step 3 yourself while they run. Each returns per-video notes plus 8–10 exam-ready Q&A. Review their output critically for garbled terms before using it.

## Step 5 — Write the markdown docs

Follow `templates/output-spec.md` for structure, naming, and style.

- **New subject:** create all three files — Question Bank, CheatSheet, and RapidFire 100.
- **Update:** append a new section (next Part letter) to the existing Question Bank, update its header and "Sources used" note, and do not rewrite existing parts. Regenerate PDFs only for changed files.
- Ground every answer in the textbook or transcripts; do not fabricate. Where textbook facts are outdated, give the textbook version first and add a short note with the modern fact.
- Part G per video: source URL, `Transcript: NN_<id>.txt`, unit/topic, one-line summary, then 8–24 Q&A grounded in the lecture.
- Include every textbook review question in the unit sections, 12–15 comparison tables, a practical/command section where the subject has tools or commands, a mock viva, and common mistakes.

## Step 6 — Lint, convert to PDF, verify

```bash
python scripts/s03_check_md.py --dir "<subject>"
python scripts/s04_md2pdf.py --dir "<subject>"
```

Fix every error from `s03` (table column mismatch, pipes inside inline code in table cells, unbalanced code fences). Then verify page counts and visually check 2–3 pages with PyMuPDF, for example:

```bash
python -c "import fitz; d=fitz.open(r'<pdf>'); print(d.page_count); d[0].get_pixmap(dpi=95).save(r'<subject>/pdf_build/check1.png')"
```

Read the PNG previews, then delete them.

## Step 7 — Verification

1. **Automated structural verification:**

   ```bash
   python scripts/s05_verify_pack.py --dir "<subject>" --code <CODE>
   ```

   Checks that required Parts are present, every textbook unit has a `### UNIT N` section, every video in `_index.json` has a `### Video NN` section with its id/URL, transcript reference, Hindi note for Devanagari entries, and at least the configured number of questions, plus rapid-fire coverage, cheat-sheet sections, table lint, and PDF sanity. Writes `<subject>/verification-report.json`. Exit code 1 means fix every FAIL and re-run.

2. **Independent content review:** run a fresh review agent (not a summariser) with `prompts/verify_pack.md` filled in (bank markdown, book directory, transcripts directory). Apply confirmed WRONG / NEEDS-NOTE fixes, reword unsupported items, then rerun `s05` and regenerate changed PDFs.

3. In the final report state plainly what was machine-verified, what the independent reviewer sampled, what fixes were made, and what was not verified. Never claim "fully verified".

## Step 8 — Report

List output paths, PDF page counts, question counts per part, any Hindi translations created, and any textbook-vs-modern flags. Mention skipped videos (e.g. no captions) and include the verification summary.

## Step 9 — Optional publishing

Only publish when the user asks. Use the user's configured object storage/CDN and do not print credentials. For Cloudflare R2, the separate `linuxsme-r2-upload` skill can upload with overwrite protection and verify the public URL and SHA-256. Never overwrite existing objects without permission, and give a public link only after verifying the download.

## Requirements

- Python 3.10+ with `youtube-transcript-api`, `markdown`, and `pymupdf`
- `pdftotext` optional
- Chrome or Edge for headless PDF conversion
- Public YouTube videos with captions/transcripts

After editing files in cloud-synced folders, check for conflict copies and restore the intended filename if a sync tool renames files.
