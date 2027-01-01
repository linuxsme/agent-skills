# Optional Model Exam Papers Specification

This file is optional for the master pack. Generate `<CODE>_Exam_Model_Papers.md` (and its
PDF) when the user asks for mock exams or timed practice papers. `s07_md2pdf.py` converts
it when present and `s08_verify_master_pack.py` checks its PDF/lint.

Recommended pattern for a 70-mark, 2-hour mock (clearly label it as a mock and tell the
student to confirm the official LPU end-term pattern):

- **Section A - Objective (MCQ):** 30 questions x 1 mark = 30
- **Section B - Long answers:** 6 questions printed, attempt any 4 x 10 marks = 40

Produce 2-3 model papers. Draw questions only from the subject's MCQ and 10-mark theory
banks/textbook, keeping answers hidden in a final section:

```markdown
# <CODE> - <Course Name>: Model Exam Papers

**Pattern used (mock):** Time 2 hours - Maximum marks 70
**Instructions:** Answer all Section A questions. Attempt any four Section B questions.
Draw labelled diagrams wherever necessary.

# MODEL PAPER 1

**<CODE> - <Course Name>**
**Time: 2 Hours** - **Max. Marks: 70**

## Section A - Objective (30 x 1 = 30)

**1.** ...
(A) ...  (B) ...  (C) ...  (D) ...

## Section B - Long answers (Attempt any 4 x 10 = 40)
...
# ANSWER KEYS AND MODEL ANSWERS
## Model Paper 1 - Answer key
...
```

Do not invent a marking scheme as official; mark it as a mock pattern. Ensure every
question has a matching answer key/model answer, and every Section B answer follows the
10-mark answer format.
