# Outlook Email Operations

15 operations for managing emails. All commands use `outlook-auth api` which handles token, base URL (`/me`), and headers automatically.

---

## 1. List Emails

```bash
outlook-auth api GET '/mailFolders/inbox/messages?$top=10&$orderby=receivedDateTime%20desc&$select=id,subject,from,receivedDateTime,isRead,bodyPreview'
```

- Change folder: `inbox`, `drafts`, `sentitems`, `deleteditems`, `archive`
- Filter unread: append `&$filter=isRead%20eq%20false`

---

## 2. Search Emails

```bash
outlook-auth api GET '/messages?$search="keyword"&$top=10&$select=id,subject,from,receivedDateTime,bodyPreview'
```

- Searches across all folders
- Combine: `$search="from:alice subject:budget"`

> **Caveat:** `$search` cannot be combined with `$orderby`. Results are returned in relevance order. To get chronological results, use `$filter` with date ranges instead of `$search`.

---

## 3. Get Email Detail

```bash
outlook-auth api GET '/messages/{id}?$select=id,subject,from,toRecipients,ccRecipients,body,receivedDateTime,hasAttachments'
```

---

## 4. Send Email

```bash
outlook-auth api POST /sendMail -d '{
  "message": {
    "subject": "Subject here",
    "body": {"contentType": "HTML", "content": "<p>Body here</p>"},
    "toRecipients": [{"emailAddress": {"address": "to@example.com"}}],
    "ccRecipients": [],
    "bccRecipients": []
  }
}'
```

Returns HTTP 202 (no body).

---

## 5. Reply

Multi-line reply: use the script. It builds an HTML draft (paragraphs + `<br>`, quoted original kept), prints the draft id, and sends unless `--no-send`:

```bash
scripts/reply-text.sh <message-id> body.txt [--all] [--no-send]
```

For sensitive or external mail, run with `--no-send` and let the user check the draft in Outlook before sending; inspect the draft HTML (GET body) first. Incident 2026-11-12: a reply sent via `comment` lost its line breaks.

`comment` loses every line break when the original is HTML (most external mail), so the body arrives as one paragraph. Use it only for one-line replies:

```bash
outlook-auth api POST '/messages/{id}/reply' -d '{"comment": "Reply text here"}'
```

---

## 6. Reply All

```bash
outlook-auth api POST '/messages/{id}/replyAll' -d '{"comment": "Reply text here"}'
```

---

## 7. Forward

```bash
outlook-auth api POST '/messages/{id}/forward' -d '{
  "comment": "FYI",
  "toRecipients": [{"emailAddress": {"address": "to@example.com"}}]
}'
```

---

## 8. Create Draft

```bash
outlook-auth api POST /messages -d '{
  "subject": "Draft subject",
  "body": {"contentType": "HTML", "content": "<p>Draft body</p>"},
  "toRecipients": [{"emailAddress": {"address": "to@example.com"}}]
}'
```

Reply draft: `outlook-auth api POST '/messages/{id}/createReply' -d '{}'`

---

## 9. Delete Email

```bash
outlook-auth api DELETE '/messages/{id}'
```

Returns HTTP 204. Moves to Deleted Items.

---

## 10. Move Email

```bash
outlook-auth api POST '/messages/{id}/move' -d '{"destinationId": "archive"}'
```

Well-known folders: `inbox`, `drafts`, `sentitems`, `deleteditems`, `archive`

---

## 11. Mark as Read / Unread

```bash
outlook-auth api PATCH '/messages/{id}' -d '{"isRead": true}'
outlook-auth api PATCH '/messages/{id}' -d '{"isRead": false}'
```

---

## 12. Flag Email

```bash
outlook-auth api PATCH '/messages/{id}' -d '{"flag": {"flagStatus": "flagged"}}'
```

Values: `notFlagged`, `flagged`, `complete`

---

## 13. Categorize Email

```bash
outlook-auth api PATCH '/messages/{id}' -d '{"categories": ["Blue Category", "Red Category"]}'
```

Empty array `[]` clears all categories.

---

## 14. Archive Email

```bash
outlook-auth api POST '/messages/{id}/move' -d '{"destinationId": "archive"}'
```

---

## 15. Batch Process

Loop over message IDs. Example — mark multiple as read:

```bash
for id in ID1 ID2 ID3; do
  outlook-auth api PATCH "/messages/$id" -d '{"isRead": true}'
done
```

---

## 16. Reply Draft Workflow

Create a reply with custom body and attachments:

```bash
# Step 1: Create reply draft
outlook-auth api POST '/messages/{original-id}/createReply' -d '{}'

# Step 2: Update draft body (use -d @file for large HTML content)
outlook-auth api PATCH '/messages/{draft-id}' -d '{"body":{"contentType":"HTML","content":"<p>Reply here</p>"}}'
# For large bodies:
outlook-auth api PATCH '/messages/{draft-id}' -d @body.json

# Step 3: Add attachments
outlook-auth attach {draft-id} /path/to/file.pdf
outlook-auth attach {draft-id} /path/to/image.png --name "Screenshot.png"

# Step 4: Send the draft
outlook-auth api POST '/messages/{draft-id}/send'
```

- `createReply` pre-populates recipients and quoted original.
- Use `createReplyAll` instead to reply all.
- PATCH replaces the entire body — include quoted original if needed.
- The draft stays in Drafts folder until sent.

---

## 17. Scheduled Send (deferred delivery)

Set `PidTagDeferredSendTime` (`SystemTime 0x3FEF`, UTC) on the draft, then `/send`. The server holds the message and sends it at that time. Verified on an outlook.com account (2026-09-25): sent at the exact deferred second, in the inbox ~20s later.

```bash
# New message
outlook-auth api POST '/messages' -d '{"subject":"...","body":{"contentType":"HTML","content":"..."},"toRecipients":[{"emailAddress":{"address":"a@b.com"}}],"singleValueExtendedProperties":[{"id":"SystemTime 0x3FEF","value":"2026-09-28T01:00:00Z"}]}'

# Existing draft (e.g. from createReply)
outlook-auth api PATCH '/messages/{draft-id}' -d '{"singleValueExtendedProperties":[{"id":"SystemTime 0x3FEF","value":"2026-09-28T01:00:00Z"}]}'

# Queue it
outlook-auth api POST '/messages/{draft-id}/send'

# Verify: still isDraft=true, in Drafts, property set
outlook-auth api GET "/messages/{draft-id}?\$select=isDraft,parentFolderId&\$expand=singleValueExtendedProperties(\$filter=id%20eq%20'SystemTime%200x3FEF')"
```

- Value is UTC `...Z`. Derive it from the **recipient's** working hours with `zoneinfo` (e.g. `Australia/Perth`, `Pacific/Auckland`); never hand-add offsets, NZ DST flips on the last Sunday of September and the first Sunday of April.
- After `/send` the message stays in **Drafts** (`isDraft: true`) until due, then moves to Sent Items.
- A time in the past sends immediately. Check the value before `/send`.
- **Cancel: `DELETE /messages/{id}`** before the due time (verified: returns 204, the item is gone from Drafts and GET returns 404). `POST /messages/{id}/move` to Deleted Items fails on a queued message with `ErrorMoveCopyFailed` (HTTP 500), so use DELETE.
- Reschedule by PATCHing a new value: untested on a queued message; safer to DELETE and recreate.
- Scheduling is sending: confirm the final text with the user first.
