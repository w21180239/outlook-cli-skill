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

## 4. Draft, reply, forward and send

Follow [Draft and verify before sending](../SKILL.md#draft-and-verify-before-sending) for `draft.py new`, `reply`, `reply --all`, `forward`, `check` and `send`. Add attachments before sending with `outlook-auth attach DRAFT_ID /path/to/file.pdf`. Replies and forwards retain the quoted original.

---

## 5. Delete Email

```bash
outlook-auth api DELETE '/messages/{id}'
```

Returns HTTP 204. Moves to Deleted Items.

---

## 6. Move Email

```bash
outlook-auth api POST '/messages/{id}/move' -d '{"destinationId": "archive"}'
```

Well-known folders: `inbox`, `drafts`, `sentitems`, `deleteditems`, `archive`

---

## 7. Mark as Read / Unread

```bash
outlook-auth api PATCH '/messages/{id}' -d '{"isRead": true}'
outlook-auth api PATCH '/messages/{id}' -d '{"isRead": false}'
```

---

## 8. Flag Email

```bash
outlook-auth api PATCH '/messages/{id}' -d '{"flag": {"flagStatus": "flagged"}}'
```

Values: `notFlagged`, `flagged`, `complete`

---

## 9. Categorize Email

```bash
outlook-auth api PATCH '/messages/{id}' -d '{"categories": ["Blue Category", "Red Category"]}'
```

Empty array `[]` clears all categories.

---

## 10. Archive Email

```bash
outlook-auth api POST '/messages/{id}/move' -d '{"destinationId": "archive"}'
```

---

## 11. Batch Process

Loop over message IDs. Example — mark multiple as read:

```bash
for id in ID1 ID2 ID3; do
  outlook-auth api PATCH "/messages/$id" -d '{"isRead": true}'
done
```

---

## 12. Scheduled Send (deferred delivery)

Set `PidTagDeferredSendTime` (`SystemTime 0x3FEF`, UTC) on the draft, then `/send`. The server holds the message and sends it at that time. Verified on an outlook.com account (2026-09-25): sent at the exact deferred second, in the inbox ~20s later.

```bash
# Use the draft ID from draft.py
outlook-auth api PATCH '/messages/{draft-id}' -d '{"singleValueExtendedProperties":[{"id":"SystemTime 0x3FEF","value":"2026-09-28T01:00:00Z"}]}'

# Queue it
python -I "$HOME/.claude/skills/outlook/scripts/draft.py" send --draft-id "DRAFT_ID"

# Verify: still isDraft=true, in Drafts, property set
outlook-auth api GET "/messages/{draft-id}?\$select=isDraft,parentFolderId&\$expand=singleValueExtendedProperties(\$filter=id%20eq%20'SystemTime%200x3FEF')"
```

- Value is UTC `...Z`. Derive it from the **recipient's** working hours with `zoneinfo` (e.g. `Australia/Perth`, `Pacific/Auckland`); never hand-add offsets, NZ DST flips on the last Sunday of September and the first Sunday of April.
- After `/send` the message stays in **Drafts** (`isDraft: true`) until due, then moves to Sent Items.
- A time in the past sends immediately. Check the value before `/send`.
- **Cancel: `DELETE /messages/{id}`** before the due time (verified: returns 204, the item is gone from Drafts and GET returns 404). `POST /messages/{id}/move` to Deleted Items fails on a queued message with `ErrorMoveCopyFailed` (HTTP 500), so use DELETE.
- Reschedule by PATCHing a new value: untested on a queued message; safer to DELETE and recreate.
- Scheduling is sending: confirm the final text with the user first.
