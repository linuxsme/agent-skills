# lpu-viva-builder - Example Generated Pack

This is a real example of what the skill produces for a subject: **ECAP457 - Introduction to Big Data** (LPU Online MCA, Semester 2).

## Example request

```text
/lpu-viva-builder Prepare a viva pack for ECAP457 - Introduction to Big Data.
Textbook PDF: ECAP457_INTRODUCTION_TO_BIG_DATA.pdf
Lecture links: links.txt (49 YouTube lecture links)
```

The pack was generated from the textbook *Introduction to Big Data* (301 pages, 14 units) and 35 + 14 YouTube lecture transcripts, including two Hindi lectures translated to English.

## Generated outputs

| Output | Pages | Contents |
|---|---:|---|
| [ECAP457_Viva_Question_Bank.pdf](https://filestore.hometunnel.org/lpu-viva/ecap457/ECAP457_Viva_Question_Bank.pdf) | 53 | Top 25 sure-shot questions, unit-wise Q&A for all 14 units, Part G for 14 video lectures, diagrams, comparison tables, commands and a mock viva |
| [ECAP457_Viva_CheatSheet.pdf](https://filestore.hometunnel.org/lpu-viva/ecap457/ECAP457_Viva_CheatSheet.pdf) | 7 | Last-minute revision: 5 V's, key numbers, Hadoop stack, HDFS, MapReduce, NoSQL and ecosystem tables |
| [ECAP457_RapidFire_100.pdf](https://filestore.hometunnel.org/lpu-viva/ecap457/ECAP457_RapidFire_100.pdf) | 5 | 100 numbered rapid-fire questions with answers and a self-test scoring guide |

The markdown sources, fetched transcripts, extracted textbook units, and `verification-report.json` are also created in the subject folder. The ECAP457 verification run reported **30 pass, 0 warn, 0 fail**.

## Sample: Question Bank

```markdown
### UNIT 1 - Introduction to Big Data

**Q1. Define Big Data.**
Big Data is a massive collection of data that grows dramatically over time - data sets so
huge and complex that traditional data management technologies cannot store or process
them effectively. It includes structured, semi-structured and unstructured data from many
sources, in sizes from terabytes to zettabytes.

**Q7. Explain MapReduce.**
MapReduce is a programming model for parallel processing on a cluster. Map processes
input (key, value) pairs and emits intermediate key/value pairs; Shuffle and Sort groups
values by key; Reduce aggregates them into final output. Example: WordCount maps every
word to (word, 1) and the reducer sums counts for each word.
```

## Sample: Cheat Sheet

```markdown
## THE 5 V's

| V | Meaning | Example |
|---|---|---|
| **Volume** | Size of data (TB to ZB) | 500+ TB/day on Facebook |
| **Velocity** | Speed of arrival/processing | 3.5 billion Google queries/day |
| **Variety** | Structured + semi-structured + unstructured | tables, JSON/logs, video |
| **Veracity** | Trustworthiness/quality | noisy sensor readings |
| **Value** | Useful insight from analysis | better business decision |
```

## Sample: Rapid-Fire 100

```markdown
| # | Question | Answer |
|---|---|---|
| 1 | Define Big Data. | Data too large, fast and varied for traditional tools to store/process - characterised by the 5 V's. |
| 2 | Name the 5 V's. | Volume, Velocity, Variety, Veracity, Value. |
| 3 | Which V means trustworthiness of data? | Veracity. |
```

## Build your own pack

```bash
npx skills add https://github.com/linuxsme/agent-skills --skill lpu-viva-builder
```

Then provide a textbook PDF and YouTube lecture links. See [SKILL.md](SKILL.md) for the full workflow.
