# LPU LMS YouTube Links Skill

Fetch unit-wise YouTube lecture links for any requested LPU Online subject from the LMS Online Videos page.

## Example

For `ECAP453 - Data Communication and Networking`, the collector produced:

- 14 units
- 50 unique YouTube lecture links
- 14 self-assessment rows skipped (not videos)

Output files:

```text
ECAP453_youtube_lessons.json   # structured units + lecture metadata
ECAP453_youtube_lessons.md     # summary table + one table per unit
```

Preview of the Markdown layout:

```markdown
# ECAP453 - Data Communication and Networking

## Summary

| Unit | Lectures |
|---|---:|
| Unit 1 | 4 |
| Unit 2 | 3 |
...

**Total lectures:** 50

## Unit 1 (4 lectures)

| # | Lecture | Duration | Topic | YouTube link |
|---|---|---|---|---|
| 1 | 1. Lecture-01 | 18.58 min | Topic description | [https://www.youtube.com/watch?v=VIDEOID](https://www.youtube.com/watch?v=VIDEOID) |
```

## Usage

1. Start an authenticated `agent-browser` session and navigate to the requested subject's **Online Videos** page in LPU LMS (manual login only).
2. Run:

```bash
python scripts/collect_lpu_youtube_links.py \
  --session lpu-online \
  --subject ECAP453 \
  --course-name "Data Communication and Networking" \
  --out-dir "<output-dir>"
```

See [SKILL.md](SKILL.md) for the complete workflow, navigation steps, validation checks, and troubleshooting.

## Privacy and safety

- The skill never handles passwords or OTPs; the user logs in manually in a visible browser.
- It only extracts lecture metadata and public YouTube links, and skips self-assessment rows.
- Shared outputs should not include browser profile data, cookies, LMS session IDs, or local paths.
