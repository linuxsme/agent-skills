---
name: linuxsme-r2-upload
description: Upload a file to the LinuxSME Cloudflare R2 bucket and return its verified public download link on filestore.hometunnel.org. Use when asked to push, upload, or share a file on R2, publish an asset/PDF/ZIP/image to filestore.hometunnel.org, or obtain a public download link for a local file.
---

# LinuxSME R2 Upload

Uploads one or more files to a public R2 bucket and returns verified download links.

## Configuration

The bucket is `linuxsme` and public URLs use `https://filestore.hometunnel.org/<key>`.

Set:

```bash
export R2_ENDPOINT="https://<account-id>.r2.cloudflarestorage.com"
export R2_PROFILE="${R2_PROFILE:-linuxsme-r2}"
export R2_CA_BUNDLE="${R2_CA_BUNDLE:-}"   # optional path to a custom trusted CA bundle
```

Prerequisites:
- AWS CLI installed and available as `aws` (or set `AWS_BIN`).
- S3-compatible R2 API token configured in the selected AWS CLI profile:
  ```bash
  aws configure --profile linuxsme-r2
  ```
- Never read, print, or commit credentials. Keep TLS verification enabled; never use `--no-verify-ssl`.
- Never activate paid services; use the existing bucket as configured.

## Before uploading

1. Confirm the local file exists and the user asked to share/upload it publicly.
2. Check the file is safe for public distribution: no credentials, tokens, private keys, internal host details, local paths, chat logs, private evidence, or personal data. If unsure, stop and ask.
3. Choose an object key:
   - Use the user-provided key if given.
   - Common conventions:
     - Post assets: `posts/YYYY/MM/DD/<slug>/<filename>`
     - LPU viva packs: `lpu-viva/<subject-code>/<filename>`
     - One-off uploads: `uploads/YYYY-MM-DD/<filename>`
   - Use URL-safe names: lowercase letters, digits, `-`, `_`, `.`, `/`; avoid spaces and URL-encoding issues.
   - Keep the extension accurate. Do not add query strings to the public link.
4. Never overwrite existing objects. Always pass `--if-none-match '*'`. If R2 returns `PreconditionFailed`, report the collision and ask whether to use a new key.

## Upload command

```bash
AWS_BIN="${AWS_BIN:-aws}"
R2_ENDPOINT="${R2_ENDPOINT:?Set R2_ENDPOINT}"
R2_PROFILE="${R2_PROFILE:-linuxsme-r2}"
R2_CA_BUNDLE="${R2_CA_BUNDLE:-}"

FILE="path/to/file.pdf"
KEY="uploads/YYYY-MM-DD/file.pdf"
MIME="application/pdf"

sha=$(sha256sum "$FILE" | cut -d' ' -f1 | tr 'A-F' 'a-f')
EXTRA=()
if [ -n "$R2_CA_BUNDLE" ]; then EXTRA+=(--ca-bundle "$R2_CA_BUNDLE"); fi

"$AWS_BIN" s3api put-object --bucket linuxsme --key "$KEY" --body "$FILE" \
  --content-type "$MIME" --if-none-match '*' --metadata "sha256=$sha" \
  --endpoint-url "$R2_ENDPOINT" --profile "$R2_PROFILE" --no-cli-pager "${EXTRA[@]}"
```

Common MIME types: `.pdf` `application/pdf`, `.zip` `application/zip`, `.png` `image/png`, `.jpg/.jpeg` `image/jpeg`, `.svg` `image/svg+xml`, `.txt/.md` `text/plain`, `.json` `application/json`, `.csv` `text/csv`, `.mp4` `video/mp4`. Use a correct MIME type for other extensions.

## Verify and return the link

Do not give the link until the public URL is verified.

```bash
URL="https://filestore.hometunnel.org/$KEY"
powershell -NoProfile -Command "\$u='$URL'; \$tmp=Join-Path \$env:TEMP ('r2-verify-'+[guid]::NewGuid().ToString('N')+'.bin'); \$status=(Invoke-WebRequest -Uri \$u -Method Head -UseBasicParsing -TimeoutSec 30).StatusCode; Invoke-WebRequest -Uri \$u -OutFile \$tmp -UseBasicParsing -TimeoutSec 120; \$hash=(Get-FileHash -Algorithm SHA256 -LiteralPath \$tmp).Hash.ToLower(); \$size=(Get-Item -LiteralPath \$tmp).Length; Remove-Item -LiteralPath \$tmp -Force; Write-Output \"STATUS=\$status BYTES=\$size SHA256=\$hash\""
```

Use PowerShell `Invoke-WebRequest` for Windows verification; local `curl` may fail with `CRYPT_E_NO_REVOCATION_CHECK`. Do not disable TLS checks. On Linux/macOS, `curl -fsS "$URL" -o "$tmp"` plus SHA-256 verification works.

Accept the upload only when:
- Public status is HTTP 200
- Remote byte size equals local file size
- Remote SHA-256 equals local SHA-256

Then report:
- Public download link: `https://filestore.hometunnel.org/<key>`
- R2 key, byte size, SHA-256
- Verified HTTP 200 and SHA-256 match

If verification fails, report the failure and do not claim success. Never delete or overwrite existing R2 objects without explicit user approval.
