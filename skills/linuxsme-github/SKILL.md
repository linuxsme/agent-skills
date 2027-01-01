---
name: linuxsme-github
description: Manage and maintain the LinuxSME GitHub presence (linuxsme/linuxsme profile, linuxsme/linuxsme.com post index, linuxsme/linuxsme-break-reminder) using the GitHub CLI/API, with an optional pinned SSH runner. Use when asked to update a LinuxSME README, publish or edit GitHub repo files, refresh the post index, configure the Sunday GitHub Actions workflow, check repos/workflows, or fix GitHub CLI authentication.
---

# LinuxSME GitHub Management

Maintains the LinuxSME GitHub repositories safely using the GitHub CLI/API and verifiable commits.

## First checks

- Re-check live GitHub state before writing; never assume a cached SHA or token is current.
- Public changes need an exact target and user authorization. Confirm before creating new repositories, adding workflows, or changing visibility.
- Keep secrets out of files, commands printed to chat, and commit messages.

## Repositories

| Repo | Purpose |
|---|---|
| `linuxsme/linuxsme` | Organization profile README |
| `linuxsme/linuxsme.com` | Post index README and Sunday GitHub Actions workflow |
| `linuxsme/linuxsme-break-reminder` | Break Reminder app source and releases |
| `linuxsme/write-docker-actions` | Existing public repo; inspect before editing |

## Tools and optional SSH runner

- Use `gh` (GitHub CLI) for API calls. If a machine has no `git`, use API commits instead of cloning.
- SSH is optional; use it only when a remote runner is explicitly configured. Strict pinned options:

```bash
SSH_KEY="${LINUXSME_SSH_KEY:?Set LINUXSME_SSH_KEY}"
SSH_KNOWN_HOSTS="${LINUXSME_SSH_KNOWN_HOSTS:?Set LINUXSME_SSH_KNOWN_HOSTS}"
SSH_HOST="${LINUXSME_SSH_HOST:?Set LINUXSME_SSH_HOST}"
SSH_USER="${LINUXSME_SSH_USER:?Set LINUXSME_SSH_USER}"
SSH_PORT="${LINUXSME_SSH_PORT:-22}"

SSH_OPTS=(
  -F /dev/null
  -o BatchMode=yes
  -o IdentitiesOnly=yes
  -o IdentityAgent=none
  -o StrictHostKeyChecking=yes
  -o UserKnownHostsFile="$SSH_KNOWN_HOSTS"
  -o ConnectTimeout=15
  -i "$SSH_KEY"
  -p "$SSH_PORT"
)

ssh "${SSH_OPTS[@]}" "$SSH_USER@$SSH_HOST" "..."
```

- Never weaken host checks, enable agent forwarding, use ProxyJump, or print private keys.
- For SCP use `-P "$SSH_PORT"` with the same strict options.
- For non-interactive remote PowerShell, pass a UTF-16LE base64 `-EncodedCommand`; filter warning noise and verify exit status.

## GitHub authentication

Check first:

```bash
gh auth status
```

Typical required scopes: `repo`, `workflow`, and read access for organizations.

- Creating or editing `.github/workflows/*` requires the `workflow` scope.
- If the token is expired or invalid, run:
  ```bash
  gh auth refresh --hostname github.com --scopes workflow
  ```
  If device authorization is required, give the user the one-time code and https://github.com/login/device; never paste tokens or passwords in chat.
- Verify authentication again after refresh.

## Safety and sanitization

- Preserve unrelated files and commits; never force-push or rewrite history.
- End commits with:
  ```text
  Co-Authored-By: Claude Code <noreply@anthropic.com>
  ```
- Before publishing to a public repo, check for secrets and private details: credentials, tokens, private keys, local user paths, internal hostnames, SSH endpoints, chat logs, and private evidence. A public asset domain such as `filestore.hometunnel.org` may be used intentionally.
- Prefer clickable Markdown links over bare URLs in READMEs.
- Do not claim tests, metrics, or verification that were not actually performed.
- GitHub edits do not authorize changes to unrelated systems or credentials.

## Updating one existing file

1. Fetch the current remote file first; external edits may exist, so never overwrite from a stale local copy.
   ```bash
   gh api repos/OWNER/REPO/contents/PATH --jq .content | base64 -d > local-file
   gh api repos/OWNER/REPO/contents/PATH --jq .sha
   ```
2. Edit and validate the local file.
3. Commit with the Contents API:
   - `message`: clear commit message with required attribution
   - `content`: base64 of the edited file
   - `sha`: current remote file SHA
   - `branch`: `main` (or the repo's default branch)
4. Verify via the GitHub API and public raw content.

## Multi-file commit (Git Data API)

1. `GET repos/REPO/git/ref/heads/main` -> parent commit SHA.
2. `GET repos/REPO/git/commits/PARENT` -> base tree SHA.
3. `POST repos/REPO/git/blobs` for each file (`encoding: base64`).
4. `POST repos/REPO/git/trees` with `base_tree` and file entries (`mode: 100644`, `type: blob`, `path`, `sha`).
5. `POST repos/REPO/git/commits` with message, tree, and parents.
6. `PATCH repos/REPO/git/refs/heads/main` with the new commit SHA and `force: false`.

Verify raw file hashes match local sources and inspect the resulting commit.

## linuxsme.com post index

Repo: `https://github.com/linuxsme/linuxsme.com` (public, default branch `main`).

- README lists published posts grouped by five categories:
  - `1366` Linux & System Administration
  - `1367` Cloud & DevOps
  - `1368` Automation & Python
  - `1369` AI Engineering
  - `1370` Projects & Learning Journal
- Data source:
  - `https://linuxsme.com/wp-json/wp/v2/posts?per_page=100&page=N&_fields=id,date,link,title,categories`
  - `https://linuxsme.com/wp-json/wp/v2/categories?per_page=100&_fields=id,name`
  - Use `X-WP-TotalPages` for pagination.
- Primary category: first match in canonical order `1366,1367,1368,1369,1370`.
- Sort entries by date descending within each category; normalize titles; strip HTML/entities.
- Validate every authored post URL: `https://linuxsme.com/...`, no `?` query, no fragment. Do not silently strip parameters.
- Generator lives at `scripts/update_post_index.py`; workflow lives at `.github/workflows/update-post-index.yml`.
- Workflow schedule: `30 4 * * 0` = Sunday 10:00 IST (GitHub Actions cron uses UTC), with `workflow_dispatch`.
- Permissions: `contents: write`; run in GitHub's cloud so no local machine needs to be online.
- The workflow commits README only when posts change.
- Trigger a manual run:
  ```bash
  gh workflow run update-post-index.yml --repo linuxsme/linuxsme.com --ref main
  ```
  Poll status and check step conclusions.
- GitHub disables scheduled workflows after 60 days of repository inactivity; a manual run or repository commit reactivates.
- Verify post count, uniqueness, zero query strings, README raw hash match, and workflow state `active`.

## Profile README (`linuxsme/linuxsme`)

- Sync from remote before editing; external edits may exist.
- Use Markdown links for Website, YouTube, and repositories instead of bare URLs.
- Update with the Contents API using the current remote SHA, then verify API content and commit.

## New repository setup

Only after explicit confirmation of exact owner/repo name and visibility:

1. Check existing repos: `gh repo list linuxsme` or `gh repo view OWNER/REPO`.
2. Create: `gh repo create OWNER/REPO --public --description "..."` (or `--private` when requested).
3. Set description/homepage/topics through the GitHub API.
4. Add a sanitized README with the Contents API.
5. Verify public metadata, default branch, README content, and commit SHA.
