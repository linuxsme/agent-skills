<div align="center">

# LinuxSME Agent Skills

Reusable Agent Skills for GitHub maintenance, Cloudflare R2 publishing, and LinuxSME workflows.

[Website](https://linuxsme.com/) · [YouTube](https://www.youtube.com/@linuxsme) · [GitHub](https://github.com/linuxsme)

</div>

## Skills

| Skill | Purpose |
|---|---|
| `linuxsme-github` | Manage LinuxSME GitHub repositories through the GitHub CLI/API: update READMEs, publish files, maintain the `linuxsme.com` post index, and manage the weekly GitHub Actions workflow |
| `linuxsme-r2-upload` | Upload a file to Cloudflare R2 with overwrite protection, verify the public URL and SHA-256, and return a download link |
| `lpu-viva-builder` | Build an LPU Online MCA viva preparation pack from a textbook PDF and YouTube lecture links: question bank, cheat sheet, rapid-fire test, and print-ready PDFs. [Example output](skills/lpu-viva-builder/README.md) |
| `lpu-lms-youtube-links` | Collect unit-wise YouTube lecture links for a requested LPU Online subject from the LMS Online Videos page using an authenticated `agent-browser` session. [Example](skills/lpu-lms-youtube-links/README.md) |
| `lpu-master-prep` | Master LPU subject pipeline: select a subject code, locate the textbook, collect LMS YouTube links, translate Hindi lectures, and generate a complete viva + exam pack (MCQ bank, 10-mark theory bank, PDFs, verification). [Usage and requirements](skills/lpu-master-prep/README.md) |

## Install

Install all skills from this repository:

```bash
npx skills add linuxsme/agent-skills
```

Install one skill:

```bash
npx skills add https://github.com/linuxsme/agent-skills --skill linuxsme-r2-upload
```

```bash
npx skills add https://github.com/linuxsme/agent-skills --skill linuxsme-github
```

```bash
npx skills add https://github.com/linuxsme/agent-skills --skill lpu-viva-builder
```

```bash
npx skills add https://github.com/linuxsme/agent-skills --skill lpu-lms-youtube-links
```

```bash
npx skills add https://github.com/linuxsme/agent-skills --skill lpu-master-prep
```

## Configuration

### `linuxsme-github`

- Install and authenticate the GitHub CLI: `gh auth login`
- For workflow-file changes, grant the `workflow` scope:
  ```bash
  gh auth refresh --hostname github.com --scopes workflow
  ```
- An SSH runner is optional. If used, configure:
  ```bash
  export LINUXSME_SSH_HOST="your-host"
  export LINUXSME_SSH_USER="your-user"
  export LINUXSME_SSH_PORT="22"
  export LINUXSME_SSH_KEY="/path/to/private_key"
  export LINUXSME_SSH_KNOWN_HOSTS="/path/to/known_hosts"
  ```

### `linuxsme-r2-upload`

- Install the AWS CLI and configure an R2 S3 profile:
  ```bash
  aws configure --profile linuxsme-r2
  ```
- Configure the endpoint and optional custom CA bundle:
  ```bash
  export R2_ENDPOINT="https://<account-id>.r2.cloudflarestorage.com"
  export R2_PROFILE="linuxsme-r2"
  export R2_CA_BUNDLE=""  # optional, path to a trusted CA bundle
  ```

### `lpu-lms-youtube-links`

- **Required:** install the `agent-browser` CLI and make sure a browser is available (system Chrome/Chromium or `agent-browser install`). The helper script calls this CLI directly:
  ```bash
  npm install -g agent-browser
  ```
- **Recommended, not required by the helper:** install the companion `agent-browser` Claude skill for agent-driven LMS navigation and tab switching:
  ```bash
  npx skills add vercel-labs/agent-browser --skill agent-browser
  ```
  Without the companion skill, you can navigate to the requested Online Videos page manually and still run the helper; it only needs the CLI and an active, authenticated Online Videos tab.
- Start a persistent `agent-browser` session and log in to the LPU Online LMS manually in the visible browser. Never put passwords or OTPs in a skill file or chat.

### `lpu-master-prep`

- **Required Python packages and PDF tools:**
  ```bash
  pip install pymupdf markdown youtube-transcript-api
  ```
  Chrome/Edge/Chromium is required for PDF conversion (or set `CHROME_PATH`). `pdftotext` is optional; PyMuPDF is the fallback.
- **Required only for fresh LMS link collection** (when no existing `<CODE>_youtube_lessons.json` is available): the `agent-browser` CLI and a browser. Log in manually. The companion `agent-browser` skill is recommended for navigation but not required by the helper scripts:
  ```bash
  npm install -g agent-browser
  npx skills add vercel-labs/agent-browser --skill agent-browser
  ```
- The course folder should contain the textbook PDF next to the subject code (`<root>/<CODE>/<textbook>.pdf`) or any textbook PDF whose filename contains the code. See the [master skill README](skills/lpu-master-prep/README.md) for the complete stage commands, content gates, troubleshooting, and self-test.
- If YouTube blocks transcript fetching (rate limit / IP block), the skill suggests exporting the missing lectures with an external browser tool such as NoteGPT. Import the downloaded folder or ZIP with `scripts/s04b_import_transcripts.py --config "<master-config.json>" --source "<folder-or-zip>" --source-name NoteGPT`; cached API transcripts are preserved.

Never commit credentials, private keys, tokens, or `.aws` configuration files. Review a skill's `SKILL.md` before installing or running it.
