# Output specification — LPU Online MCA viva pack

Three markdown files are produced per subject, then converted to PDF.

Naming (in the subject folder, e.g. `<subject>/`):
- `<CODE>_Viva_Question_Bank.md`
- `<CODE>_Viva_CheatSheet.md`
- `<CODE>_RapidFire_100.md`

Style: exam-ready, short answers (2-4 sentences), bullet lists, **key terms in bold**, tables with a header row. Never put a `|` character inside inline code in a table cell (use `│` instead). Use the 4-step answer formula: one-line definition → 2–3 key points → example/diagram → closing line. When the textbook is outdated vs current facts, give the textbook fact and a short "*Note:*" with the current value.

---

## 1. Question Bank structure

```
# <CODE> – <Course Name> — LPU Online MCA Viva Question Bank
**Course:** ... (MCA Sem N, LPU Online)
**Sources used:** LPU e-textbook <title> (<pages>, <units>, author) + <N> lecture transcripts + <M> additional YouTube lectures (PART G)
**Prepared:** <date> — viva in <N> days

## 0. HOW TO USE THIS BANK (3-DAY PLAN)
  table Day | Focus | What to do ; then "Part G (new)" note ; Golden rule 4-step formula ; viva etiquette

## 1. TOP 25 "SURE-SHOT" QUESTIONS
  table: # | Question | 20-second answer | Unit

## PART A — UNIT-WISE QUESTION BANK   (one ### UNIT N per textbook unit)
  Q1..Qn with model answers; sprinkle "Probe:" follow-ups; include every textbook Review Question;
  cover the Self Assessment MCQs as one-liners where useful.

## PART B — COMPARISON TABLES          (12–15 "differentiate between" tables)

## PART C — PRACTICAL & COMMAND-LINE QUESTIONS (only if the subject has commands/tools)
  command sequences, syntax, "what happens when you run…" scenarios. Reference the lecture transcripts.

## PART D — SCENARIO & TROUBLESHOOTING QUESTIONS

## PART E — FULL MOCK VIVA   (examiner/ student dialogue, 15–20 Q with model answers)

## PART F — COMMON MISTAKES TO AVOID   (15–20 numbered items)

## PART G — QUESTIONS FROM THE ADDITIONAL VIDEO LESSONS
  one ### Video NN — UxxLyy — <title> per extra lecture:
    **Source:** <url> · Transcript: `NN_<id>.txt` · **Unit X – <topic>**
    *In one line:* ...
    Q1..Qn (8–24 per video depending on length)
```

## 2. Cheat Sheet structure (`<CODE>_Viva_CheatSheet.md`)

Read 30 minutes before the viva. Compact tables and memory hooks:
1. The core characteristics / 5 V's equivalent (subject-specific) + key numbers table
2. Key numbers / limits / sizes / ports table
3. Architecture diagram to draw (ASCII in a code block)
4. Core topic in one breath (bullets)
5. Next topic(s) in one breath with component tables
6. Command/syntax cheat sheet (code block)
7. Quick "differentiate" one-liners table
8. Formulas / algorithms / query syntax per unit
9. Tools / frameworks table
10. Last-minute one-liners

## 3. Rapid-Fire 100 structure (`<CODE>_RapidFire_100.md`)

- Header: how to use (cover the answer column), scoring bands.
- 100 numbered questions grouped by unit (table: # | Question | Answer), one-breath answers.
- Bonus: 10–12 "trap" questions table (Q | Correct answer) targeting the mistakes in Part F.
- Target distribution: ~8–10 questions per unit (adjust to unit count).

## 4. Quality checklist (run s03_check_md.py and s05_verify_pack.py)

- [ ] every textbook unit has a section; every Review Question is covered
- [ ] Part G has a section for every fetched video, with source URL + transcript filename
- [ ] Hindi (Devanagari) lectures: English translation saved in `<transcripts>/english/NN_<id>_EN.md` and stated in Part G heading
- [ ] all facts grounded in textbook/transcripts; outdated textbook facts flagged with Note
- [ ] no `|` inside inline code in table cells; tables have consistent columns; code fences balanced
- [ ] PDFs generated and page count sanity-checked (render 2–3 sample pages to PNG with PyMuPDF)
- [ ] `s05_verify_pack.py --dir <subject> --code <CODE>` exits 0 (see `verification-report.json`)
- [ ] independent reviewer subagent (`prompts/verify_pack.md`) returned no unfixed WRONG items; its sample + verdicts are quoted in the report
