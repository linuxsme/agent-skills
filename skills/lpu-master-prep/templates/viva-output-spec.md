# Viva Pack Output Specification

Create three markdown files in the subject output folder, then convert them to PDF
and verify with `scripts/s08_verify_master_pack.py`:

- `<CODE>_Viva_Question_Bank.md`
- `<CODE>_Viva_CheatSheet.md`
- `<CODE>_RapidFire_100.md`

Style: exam-ready, short answers (2-4 sentences), bullet lists, **key terms in bold**,
tables with a header row. Never put a `|` character inside inline code in a table cell
(use `|` escaped or a Unicode bar instead). Use the 4-step answer formula:
one-line definition -> 2-3 key points -> example/diagram -> closing line. When the
textbook is outdated versus current facts, give the textbook version first and add a
short "*Note:*" with the current value.

---

## 1. Question Bank (`<CODE>_Viva_Question_Bank.md`)

Required structure (the verifier checks PART A/B/E/F, PART G when transcripts exist, every
textbook unit, every fetched video, and >= 6 `**Qn.**` questions per video section):

```
# <CODE> - <Course Name> - LPU Online MCA Viva Question Bank
**Course:** ... (MCA Sem N, LPU Online)
**Sources used:** LPU e-textbook <title> (<pages>, <units>, author) + <N> lecture transcripts
**Prepared:** <date>

## 0. HOW TO USE THIS BANK
  table Day | Focus | What to do; answer formula; viva tips

## 1. TOP 25 "SURE-SHOT" QUESTIONS
  table: # | Question | 20-second answer | Unit

## PART A - UNIT-WISE QUESTION BANK
### UNIT 1 - <Textbook unit title>
**Q1.** ...?
...model answer...

(one `### UNIT N` section for every textbook unit; include every textbook Review Question
and useful Self-Assessment items; add "Probe:" follow-ups where helpful)

## PART B - COMPARISON TABLES
12-15 "differentiate between" tables

## PART C - PRACTICAL & COMMAND-LINE QUESTIONS
(include when the subject has commands/tools/formulas; otherwise include worked numerical
or formula-based questions here)

## PART D - SCENARIO & TROUBLESHOOTING QUESTIONS

## PART E - FULL MOCK VIVA
examiner/student dialogue, 15-20 questions with model answers

## PART F - COMMON MISTAKES TO AVOID
15-20 numbered items

## PART G - QUESTIONS FROM THE VIDEO LESSONS
### Video NN - UxxLyy - <lecture title>
**Source:** <youtube url> - Transcript: `NN_<id>.txt` - Translated transcript: `english/NN_<id>_EN.md` - **Unit X - <topic>**
*In one line:* ...
**Q1.** ...?
... 8-24 questions grounded in the lecture ...
```

Rules for PART G:
- One `### Video NN ...` section for every successful video in `transcripts/_index.json`.
- Include the 11-character video ID / URL and `NN_<id>` transcript filename.
- For every Hindi/Devanagari lecture (`needs_translation: true` or `devanagari: true`),
  write `*(lecture in Hindi -> English translation)*` in the section and cite
  `english/NN_<id>_EN.md`. Do not write questions directly from untranslated Hindi captions.
- Use the full lecture content, not only the first few minutes.

## 2. Cheat Sheet (`<CODE>_Viva_CheatSheet.md`)

Read 30 minutes before the viva. At least 8 H2 sections (`## ...`), compact tables and
memory hooks: subject-specific core characteristics, key numbers/limits, architecture
diagram (ASCII in a fenced block), core topic in one breath, component tables,
commands/syntax/formulas, quick differentiate one-liners, formulas/algorithms per unit,
tools/frameworks, last-minute one-liners.

## 3. Rapid-Fire 100 (`<CODE>_RapidFire_100.md`)

- Header: how to use, scoring bands.
- 100 numbered questions grouped by unit in a markdown table
  (`| # | Question | Answer |`), rows numbered 1..100, one-breath answers.
- A 10-12 question "trap/bonus" table targeting common mistakes.
- Target distribution: about 8-10 questions per unit, adjusted to unit count.

## Quality checklist

- [ ] every textbook unit has a `### UNIT N` section in the Question Bank
- [ ] every fetched video has a `### Video NN` section with URL, transcript ref, Hindi translation note/ref when needed
- [ ] all facts grounded in the textbook or English/translated transcripts; no invented facts
- [ ] formula/math calculations checked; outdated textbook facts flagged with a Note
- [ ] no `|` inside inline code in table cells; every table has consistent columns
- [ ] no TODO/TBD/FIXME/{{placeholders}}; code fences balanced
- [ ] `s06_check_md.py`, `s07_md2pdf.py`, and `s08_verify_master_pack.py` pass
