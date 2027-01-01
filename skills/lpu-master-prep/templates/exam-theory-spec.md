# 10-Mark Theory Question Bank Output Specification

File: `<CODE>_Exam_Theory_Bank.md` (plus generated PDF).

Minimum requirement checked by `s08_verify_master_pack.py`: at least **5 ten-mark questions
per textbook unit**, every unit covered, and every model answer must be substantial
(at least 600 characters), have at least 4 labelled answer components (Definition, Diagram/
Formula, Key points/Steps, Example, Comparison/Table, Conclusion/Algorithm/etc.), and
contain no placeholders. Target about 350-600 words per 10-mark answer so it is useful in
an exam.

## Required markdown format

The verifier parses `### Q<unit>.<number>. <question>` blocks under `# UNIT <number> - <title>`
(or `## UNIT <number> - <title>`) headings.

```markdown
# <CODE> - <Course Name>: 10-Mark Theory Question Bank

**Course:** <CODE> - <Course Name> (LPU Online MCA)
**Sources:** LPU e-textbook <title> (<units> units) + <N> video transcripts (Hindi lectures translated to English)
**Prepared:** <date>

## How to write a 10-mark answer (exam technique)

1. **Definition (1-2 lines):** use the textbook's wording.
2. **Diagram/Formula/Table:** draw and label the diagram, or write the formula/table; it earns marks quickly.
3. **Headed points (4-6):** explain each point in 1-2 sentences under a bold heading.
4. **Example:** a concrete example, protocol name, number, or small calculation.
5. **Conclusion:** one line that directly answers the question.

Time guide: about 12-15 minutes per 10-mark answer, roughly 1.5-2 pages.

# UNIT 1 - <Textbook unit title>

## 10-mark questions

### Q1.1. What is ...? Explain ... with a diagram and example.

**Definition.** ...

**Diagram.** (or **Formula.** / **Table.**)
```
<ASCII diagram or formula or table>
```

**Key points.**
- **Point 1:** ...
- **Point 2:** ...
- **Point 3:** ...
- **Point 4:** ...

**Example.** ...

**Conclusion.** ...

### Q1.2. Next 10-mark question?
...
```

## Content rules

- Cover all textbook units. Prepare at least 5 ten-mark questions per unit, prioritizing
  topics that appear in Review Questions, Self-Assessment, and end-matter summaries, plus
  important lecture topics.
- Ground every answer in the textbook and English/translated lecture transcripts. Do not
  fabricate definitions, numbers, formulas, or comparisons.
- Use **Definition**, **Diagram** (or **Formula** / **Table**), **Key points**, **Example**,
  and **Conclusion** as bold labels at the start of lines. For mathematical subjects,
  replace Diagram with Formula/Steps and show every calculation step.
- Keep the language simple and exam-oriented; use headings and bullets, include the exact
  formula with symbol meanings, units, and a worked example where applicable.
- If the textbook fact is outdated, give the textbook answer first and add a short
  "*Note:*" with the current fact.
- Optional: add `## Short-answer questions (2-4 marks)` with 5 short answers per unit for
  extra revision; the verifier does not require short answers.
- Header must include the course code `<CODE>`. No TODO/TBD/FIXME/{{placeholder}} text and
  no `|` inside inline code in table cells.
