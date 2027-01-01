# Transcript Summariser Prompt (fill the {{placeholders}})

I am preparing a complete LPU Online MCA study pack (viva bank, MCQ bank, and 10-mark
theory bank) for **{{COURSE_CODE}} - {{COURSE_NAME}}**. Below are plain-text YouTube lecture
transcripts in English. For Hindi lectures, use the validated English translation file and
also note the source ID.

Read every file COMPLETELY with the Read tool, then return structured study notes in
English that I can turn into viva questions, MCQs, and 10-mark answers.

Files (read all):

{{FILE_LIST}}
<!-- Example:
- <subject>/transcripts/01_<id>.plain.txt (title: ECAP453 - U01L01 - <title>)
- <subject>/transcripts/english/03_<id>_EN.md (Hindi lecture translated to English)
-->

For EACH video, output a section:

## NN - <video id> - <title>
- **Unit / lecture tag** (if visible in the title or transcript)
- **Topic / learning outcomes** (1-2 lines)
- **Core definitions** (key terms defined in the lecture, concise)
- **Key points, lists, steps, syntax, commands, formulas, numbers** (capture every
  enumerated item exactly)
- **Examples and worked problems** (examples, calculations, tables, code/query samples)
- **Exam-ready viva Q&A** - 8-10 concise questions with 1-3 sentence answers grounded
  strictly in the lecture; include likely follow-ups and difference questions.
- **Potential MCQs** - 6-10 facts that make good multiple-choice questions (question idea,
  correct fact, plausible distractors, and why). Keep them grounded in the lecture.
- **Potential 10-mark questions** - 2-4 broad descriptive questions from this lecture with
  the main points a full answer should cover.
- **Garbled / uncertain parts** (anything the auto-captions mangled and your best guess).

Rules:
- Be faithful to the lecture; do NOT invent facts. Where the lecture gives a specific list,
  definition, formula, or number, capture its exact items.
- If the lecture differs from standard textbook facts, report what the lecture says and mark
  it "(lecture wording)".
- Target roughly 800-1200 words per video depending on lecture length.
- Output the notes directly as markdown, no preamble.
