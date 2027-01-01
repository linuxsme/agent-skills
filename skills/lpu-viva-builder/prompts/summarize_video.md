# Subagent prompt — transcript summariser (fill the {{placeholders}})

I am preparing an LPU Online MCA viva question bank for the course **{{COURSE_CODE}} — {{COURSE_NAME}}**. Below are plain-text auto-generated YouTube lecture transcripts (English). Read each file COMPLETELY using the Read tool, then return structured study notes in English that I can turn into viva questions and answers.

Files (read all):
{{FILE_LIST}}
<!-- e.g.:
- <subject>/transcripts/01_<id>.plain.txt  (title: ECAP458 - U03L01 - <title>)
- <subject>/transcripts/02_<id>.plain.txt  (title: ...)
-->

For EACH video, output a section like:

## NN — <video id> — <title>
- **Topic / learning outcomes** (1-2 lines, from the lecturer's opening "after this lecture you will be able to…")
- **Core definitions** (key terms defined in the lecture, concise)
- **Key points, lists, steps, syntax, commands, formulas** (everything enumerated - types, components, architecture layers, operators with syntax, query clauses, process steps, formulas, numbers)
- **Examples used in the lecture** (worked examples, sample data/queries/code, company examples, numbers)
- **Exam-ready Q&A** - 8 to 10 viva questions with concise 1-3 sentence answers grounded strictly in what the lecturer says; include likely follow-ups and "what is the difference between" questions.
- **Garbled / uncertain parts** (anything the auto-captions mangled, and your best guess in brackets)

Rules:
- Be faithful to the lecture; do NOT invent facts. Where the lecture gives a specific list, definition, formula or number, capture its exact items.
- If the lecture says something that differs from standard textbook facts, still report what the lecture says and mark it "(lecture wording)".
- Keep each video's notes roughly 600-1000 words.
- Output the notes directly as your final answer (markdown), no preamble.
