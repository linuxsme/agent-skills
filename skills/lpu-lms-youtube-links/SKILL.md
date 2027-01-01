---
name: lpu-lms-youtube-links
description: Collect unit-wise YouTube lecture links for a requested subject from LPU Online LMS (lms.lpuonline.com) using an authenticated agent-browser session. Use when the user asks to fetch, extract, export, or list YouTube video links/lectures for an LPU Online course or subject code (for example ECAP453), or wants a unit-wise Markdown/JSON study link list.
---

# LPU LMS YouTube Links

Collect all YouTube lecture links, titles, and durations for a requested LPU Online subject from the LMS Online Videos page, unit by unit. The bundled helper drives an already logged-in `agent-browser` session; it never asks for or stores passwords, OTPs, or tokens.

## When to use

- "Get the YouTube links for ECAP453 from LPU Online."
- "Export all unit-wise lecture videos for this subject."
- "Make a Markdown/JSON list of LPU LMS video lectures for <course code>."

Do not use it to download videos, bypass LMS access controls, or collect links from an account you are not authorized to use.

## Prerequisites

- **Required:** the `agent-browser` CLI installed and working (for example `npm install -g agent-browser`), plus a browser (system Chrome/Chromium or one installed with `agent-browser install`). The helper script calls the CLI directly.
- **Recommended, not required by the helper:** the companion `agent-browser` Claude skill, so the agent can reliably navigate the LMS, switch tabs, and inspect pages before running the extractor:
  ```bash
  npx skills add vercel-labs/agent-browser --skill agent-browser
  ```
  Without the companion skill, you can still navigate to the requested Online Videos page yourself and run the helper; it only needs the CLI and an already-open, manually authenticated Online Videos tab.
- A browser/profile where the user can sign in to `https://lms.lpuonline.com/` manually.
- Python 3.10+ for the bundled helper.

## Step 1 - Confirm the subject and output folder

Identify the requested course code/title (for example `ECAP453 - Data Communication and Networking`) and an output folder chosen by the user. If the course code is unclear, ask for it before navigating.

## Step 2 - Open the LMS in a persistent session

Use a dedicated session name and persistent profile so the user does not need to log in for every subject:

```bash
agent-browser --session lpu-online --profile "<browser-profile-dir>" --headed \
  open "https://lms.lpuonline.com/eContent/Index"
```

If the login page appears, stop and ask the user to sign in and complete any OTP in the visible browser window. Wait for the user to confirm they are logged in. Never ask the user to paste a password or OTP into chat, and never write credentials to files. Do not weaken TLS or host verification.

## Step 3 - Open the requested subject's Online Videos page

Starting from `https://lms.lpuonline.com/eContent/Index`:

1. Find the course row for the requested subject code or title. Use the **Current Courses / Upcoming Courses / Previous Courses** tabs as appropriate; in Previous Courses, open the relevant semester first.
2. Click the course's **E-Tutorial** play icon/link. It opens the Online Videos page (usually in a new tab) with a URL containing `/OnlineCourseVideo?cid=...`.
3. Switch to that new tab in the `agent-browser` session and verify the active page title/URL before continuing. Use `agent-browser snapshot -i` and `agent-browser eval` if you need to inspect or click by selector.
4. Confirm the page shows unit accordions such as `unit-01`, `unit-02`, etc. Do not manually expand every unit; the helper does that.

If the user asks for another subject later, return to E-Content (or open `/eContent/Index`) and repeat this step for the new course code.

## Step 4 - Extract all units

Run the helper from this skill folder, passing the active session and output directory:

```bash
python scripts/collect_lpu_youtube_links.py \
  --session lpu-online \
  --subject ECAP453 \
  --course-name "Data Communication and Networking" \
  --out-dir "<output-dir>"
```

What the helper does:

- Verifies the active tab URL contains `/OnlineCourseVideo`.
- Finds unit accordions (`.lecture-title[href="#collapseN"]`), excluding unrelated links such as Feedback.
- Expands each unit that has no loaded rows, waits for its `a.cc-a` rows, and retries once if needed.
- Reads each row's `onclick="showvideo1('https://www.youtube.com/watch?v=...',this)"` plus the unit name, topic description, and duration attributes.
- Skips self-assessment rows whose `onclick` uses `showquiz(...)`.
- Normalizes links to `https://www.youtube.com/watch?v=<11-char-id>`, keeps every unit in order, and writes both JSON and Markdown.

Useful flags: `--expand-timeout 30` for slower LMS loading, `--quiet` to reduce console output, and `--agent-browser <path>` if the CLI is not on `PATH` (the helper also respects `AGENT_BROWSER_EXE`).

## Step 5 - Verify and report

The helper prints per-unit lecture counts, total lectures, unique valid YouTube URL count, skipped self-assessments, and any warnings. Before reporting success:

1. Confirm every expected unit appears and each unit has at least one lecture (an empty unit should be reported as a warning, not hidden).
2. Confirm the unique valid YouTube URL count equals the lecture count; investigate duplicates or rows without a YouTube link instead of assuming they are fine.
3. Confirm the Markdown matches the JSON unit counts.
4. Report the output paths, total units, total lectures, and any warnings to the user. Never claim a successful collection if the active tab was wrong, login failed, or the script returned a warning you did not resolve.

## Output files

For subject `ECAP453` in `<output-dir>`:

```text
<output-dir>/
  ECAP453_youtube_lessons.json
  ECAP453_youtube_lessons.md
```

JSON is a list of units:

```json
[
  {
    "unit": 1,
    "header": "unit-01 ...",
    "rows_total": 5,
    "lectures": [
      {
        "lecture": "1. Lecture-01",
        "title": "Topic description from the LMS",
        "duration": "18.58",
        "url": "https://www.youtube.com/watch?v=VIDEOID12345"
      }
    ]
  }
]
```

`rows_total` includes the self-assessment row where present. `lectures` contains only rows with a valid YouTube link. The Markdown file has a summary table and one table per unit with lecture number, duration, topic, and a clickable YouTube link.

## Troubleshooting

- **"active browser tab is not an LPU Online Videos page"**: the session is on login, E-Content, or another tab. Finish manual login, open the subject's E-Tutorial page, select that tab, then rerun.
- **"No unit accordions were found"**: wait for the Online Videos page to load and confirm with `agent-browser eval "location.href"`; reload the page if the LMS showed an error or expired session.
- **A unit produces no rows after expansion**: wait longer with `--expand-timeout`, reload the page, and retry. If the LMS markup changed, inspect the unit title and row attributes with `agent-browser eval` before changing the helper.
- **Self-assessment rows**: rows with `showquiz(...)` are intentionally skipped; they are not YouTube videos.
- **Session expired between subjects**: re-open the E-Content URL and ask the user to sign in manually again.

## Public-safety notes

- Output contains course lecture metadata and public YouTube URLs only; review it before sharing if the user considers course titles/topics private.
- Do not include browser profile data, cookies, LMS session IDs, credentials, or local machine paths in shared outputs or commits.
- This skill ships no credentials, private keys, or remote-host configuration.
