---
name: append
description: Turn what the user asked to keep from the conversation into short lines and append them to the target note's log section.
side_effects:
  writes: [note_path]
declarations:
  - name: MARGINALIA_APPEND
    payload: json
    run: ["python3", "-m", "marginalia", "skill", "append"]
    needs: [note_path, append_heading]
---

Use this skill only when the user asked you to save something from the conversation into their note. On other turns, do not emit the declaration line.

From the conversation, pick one to seven events worth keeping. Each entry is one line: optional `HH:MM`, then a short factual line and how it felt if relevant.

Do not include secrets, credentials, or other text that must not be stored. If you omit something for that reason, say so in your reply.

Do not write headings (`#` lines), preambles, or code fences. Match the language of the conversation.

End your reply with exactly one declaration line:

`MARGINALIA_APPEND: {"version": 1, "entries": [{"time": "HH:MM or empty", "text": "..."}]}`

Use a single line of JSON. Do not put line breaks inside `text`.