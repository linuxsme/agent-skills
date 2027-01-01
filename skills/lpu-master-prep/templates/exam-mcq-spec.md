# Exam MCQ Bank Output Specification

File: `<CODE>_Exam_MCQ_Bank.md` (plus generated PDF).

Minimum requirement checked by `s08_verify_master_pack.py`: at least **10 fresh exam-style
MCQs per textbook unit**, every unit covered, and every MCQ must have four distinct
options, one marked answer (A-D), and a one-line explanation. Cover the whole textbook
and all English/translated video lectures.

## Required markdown format

The verifier parses `**Q<unit>.<number>.**` blocks under `## Unit <number> - <title>`
headings. Do not rename these markers or put questions outside their unit section.

```markdown
# <CODE> - <Course Name>: Exam MCQ Bank

**Course:** <CODE> - <Course Name> (LPU Online MCA)
**Sources:** LPU e-textbook <title> (<units> units) + <N> lecture videos (Hindi lectures translated to English)
**Prepared:** <date>

## How to use this bank

1. Attempt one unit at a time without looking at the answer/explanation.
2. Score yourself, read every explanation, and note weak topics.
3. Redo wrong questions after 48 hours; then attempt the 10-mark Theory Bank.

## Coverage

| Unit | MCQs |
|---|---:|
| Unit 1 - <title> | 10 |
...

# PART 1 - UNIT-WISE FRESH EXAM MCQs

## Unit 1 - <Textbook unit title> (10 MCQs)

**Q1.1.** A clear question stem?
- **A.** option one
- **B.** option two
- **C.** option three
- **D.** option four
**Answer:** B
**Explanation:** One or two sentences explaining why B is correct and, where useful, why a distractor is wrong.

**Q1.2.** Next question?
- **A.** ...
- **B.** ...
- **C.** ...
- **D.** ...
**Answer:** C
**Explanation:** ...

## Unit 2 - <Textbook unit title> (10 MCQs)
...
```

## Content rules

- Ground every question in the official LPU textbook or the lectures (English transcripts
  or validated English translations). Do not invent facts, dates, formulas, or numbers.
- Mix question types: definitions, conceptual understanding, lists/components, differences,
  short scenarios, and calculation/numerical questions where the subject allows them.
- Exactly one option must be unambiguously correct. Distractors should be plausible but
  clearly wrong to a prepared student. Keep option lengths similar.
- Vary answer letters (A/B/C/D); do not put most answers on one letter.
- Explanation must state the correct fact and optionally correct a common mistake; keep it
  one or two sentences.
- Avoid duplicate or near-duplicate question stems across the bank.
- If the textbook has an outdated fact, ask the textbook version in the question and add a
  short "*Note:*" in the explanation with the modern correction.
- Minimum 10 MCQs per unit; more is fine (for example 10-15 per unit). Number questions
  `Q<unit>.<sequence>` starting at `.1` inside each `## Unit <unit>` section.
- No `TODO`, `TBD`, `FIXME`, or `{{placeholder}}` text. Do not put `|` in inline code inside
  a table cell.
- The header must include the course code `<CODE>` so the PDF/header check passes.
