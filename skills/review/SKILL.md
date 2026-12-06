---
name: review
description: Read a note and write a short review in the persona's voice into the note's review section.
side_effects:
  writes: [note_path]
declarations:
  - name: MARGINALIA_REVIEW
    payload: json
    run: ["python3", "-m", "marginalia", "skill", "review"]
    needs: [note_path, review_heading, persona_name]
---

Read the note (the host puts `note_path` content in your prompt). Write a short review in the persona's voice: what stood out, what worked, what you want to know more about.

Do not write headings (`#` lines), preambles, or code fences. Match the language of the note.

End your reply with exactly one declaration line:

`MARGINALIA_REVIEW: {"version": 1, "body": "..."}`

Use a single line of JSON. Put newlines inside `body` as `\n`.