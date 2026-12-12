---
name: outlook
description: Use when the user wants to read, send, search, or manage Outlook emails, folders, attachments, or inbox rules via Microsoft Graph API.
---

# Outlook

> **Personal mailbox only.** This skill and `outlook-auth login` reach the user's **personal** mailbox. Never use them for work email; use the work tenant's own connector instead. `outlook-auth login` needs a browser and hangs inside a subagent, so in subagent prompts about work email name the work connector explicitly and forbid this skill. If `references/environment.local.md` exists, read it for this machine's routing.

## Draft and verify before sending

Always use `draft.py` for multi-paragraph drafts, replies, forwards and sends. Graph can strip line breaks from multiline `comment`. Never use it for multiline text or verify with `bodyPreview`, which flattens whitespace.

Write UTF-8 `body.txt` with blank lines between paragraphs, single breaks for `<br>` and `**bold**`. In Bash or PowerShell (use `python3` on macOS) choose one draft command.

```sh
python -I "$HOME/.claude/skills/outlook/scripts/draft.py" new --to to@example.com --cc cc@example.com --subject "Subject" --body-file body.txt
python -I "$HOME/.claude/skills/outlook/scripts/draft.py" reply --message-id "MESSAGE_ID" --body-file body.txt
python -I "$HOME/.claude/skills/outlook/scripts/draft.py" forward --message-id "MESSAGE_ID" --to to@example.com --body-file body.txt
python -I "$HOME/.claude/skills/outlook/scripts/draft.py" check --draft-id "DRAFT_ID" --body-file body.txt
```

Repeat `--to` or `--cc` for more recipients. Add `--all` to reply to all. Expect `DRAFT_OK <id> <paragraphs>` after HTML readback. On `DRAFT_BAD`, stop and inspect the draft.

Only after explicit approval, send with a fresh readback against the last verified HTML digest on this machine. Run `check` first if the digest is missing or the draft changed.

```sh
python -I "$HOME/.claude/skills/outlook/scripts/draft.py" send --draft-id "DRAFT_ID"
```

## Quick Start

Use `outlook-auth api` to call Microsoft Graph API — handles token, base URL, and headers automatically:

```bash
outlook-auth api <METHOD> <path> [-d <json-body>]
outlook-auth attach <message-id> <file-path> [--name <name>]
```

All paths are relative to `https://graph.microsoft.com/v1.0/me`.

## When to Use

- Reading, sending, searching, replying to, or forwarding emails in Outlook
- Managing folders, inbox rules, or email attachments via Microsoft Graph API
- Downloading attachments or flagging/moving messages programmatically

## When NOT to Use

- Calendar, contacts, or OneDrive operations (not supported)
- If user hasn't run `outlook-auth login` yet — guide them through setup first

## Reference Files

Load the appropriate reference file (via Read tool) based on user intent:

| Intent | Reference File |
|--------|---------------|
| Email (read, send, scheduled send, search, reply, forward, draft, delete, move, flag) | `references/outlook-email.md` |
| Folders (list, create, rename, stats) | `references/outlook-folders.md` |
| Attachments (list, download, add, scan) | `references/outlook-attachments.md` |
| Inbox rules (list, create, delete) | `references/outlook-rules.md` |

## Error Handling

`outlook-auth api` exits code 1 on errors, printing the error body.

| Status | Action |
|--------|--------|
| 401 | Run `outlook-auth login` to re-authenticate |
| 403 | User needs to check Azure App API permissions |
| 404 | Bad message/folder ID — inform user. On Git Bash, a 404 on every write while GETs work means path rewriting; the CLI now undoes it, and `MSYS_NO_PATHCONV=1` is the manual fallback |
| 429 | Rate limited — wait a few seconds, retry |
| 5xx | Transient error — retry once after 2s |

## Pagination

If response contains `@odata.nextLink`, follow it for more results:

```bash
outlook-auth api GET '<nextLink-path-after-/me>'
```

## High-Stakes Actions (confirm with user first)

- Sending emails (send, reply, reply all, forward)
- Scheduling a send (goes out unattended; see `references/outlook-email.md` §17)
- Deleting emails or rules
- Creating inbox rules

## Common Query Patterns

| Pattern | Example |
|---------|---------|
| Limit | `$top=10` |
| Select fields | `$select=id,subject,from,receivedDateTime` |
| Sort | `$orderby=receivedDateTime desc` |
| Filter | `$filter=isRead eq false` |
| Date filter | `$filter=receivedDateTime ge 2024-01-01T00:00:00Z` |
| Search (no sort) | `$search="keyword"` (cannot combine with `$orderby`) |

URL-encode spaces as `%20` in query parameters.

## Timezone

Graph API returns all timestamps in UTC. **Convert to NZ local time for display** with `zoneinfo` (`Pacific/Auckland`): NZDT UTC+13 from the last Sunday of September, NZST UTC+12 from the first Sunday of April. Never hard-code the offset.

## Reading Emails — Behavioral Rules

- **Always check attachments:** After reading an email, check `hasAttachments` field. If `true`, list attachments and read relevant ones (PDFs, docs). Key information (addresses, instructions, deadlines) is often in attachments, not the body.
- **Download attachments via `contentBytes` only:** `outlook-auth api GET /messages/{id}/attachments/{attId}`, then base64-decode `contentBytes`. `outlook-auth attach` uploads to drafts, and `.../$value` binary is printed as text and corrupted (49996 bytes became 83687).
- For action-oriented emails (government letters, contracts, booking confirmations, delivery notices): always read attachments before reporting conclusions.

## Cross-machine config

Your client ID and tenant ID live in the private repo \personal-credentials\.
On a new machine:

\\\ash
gh repo clone w21180239/personal-credentials ~/tools/personal-credentials
outlook-auth setup symlink ~/tools/personal-credentials/outlook/config.json
outlook-auth login
\\\

Or skip the symlink and use environment variables instead:

\\\ash
export AZURE_CLIENT_ID=967ca7bb-f8f0-40fb-a405-4e1c2666d00d
export AZURE_TENANT_ID=consumers
\\\
Environment variables override any file config.
