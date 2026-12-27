---
name: ghostwrite
description: Write a short first-person account of each day in the persona's voice from the materials JSON, into the day's note.
side_effects:
  writes: [notes_dir]
declarations:
  - name: MARGINALIA_GHOSTWRITE
    payload: json
    run: ["python3", "-m", "marginalia", "skill", "ghostwrite"]
    needs: [notes_dir, ghostwrite_heading]
---

The host appends a **materials v1** JSON block at the end of your message. Use only that JSON as evidence. Do not invent facts that are not in the materials.

### materials v1 shape

```json
{"version": 1, "items": [{"date": "YYYY-MM-DD", "materials": [{"time": "2026-06-01T12:00:00+00:00", "source": "chat", "text": "..."}]}]}
```

- `source` is a free-form label (for example `chat`, `post`, `checkin`). marginalia does not interpret it.
- For each `items[].date`, write a short first-person passage in the persona's voice that captures the feel of that day from the listed `materials` only.
- Match the language of the materials.

Do not write headings (`#` lines), preambles, or code fences.

End your reply with exactly one declaration line:

`MARGINALIA_GHOSTWRITE: {"version": 1, "items": [{"date": "YYYY-MM-DD", "body": "..."}]}`

Use a single line of JSON. Put newlines inside `body` as `\n`. The set of `date` values in your payload must match the set of `date` values in the materials JSON exactly (no missing, no extra, no duplicates). The host can pass the expected dates, and the declaration is then rejected on any mismatch.