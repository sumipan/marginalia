---
name: observe
description: React once to settled changes in a note by appending to the observations section.
side_effects:
  writes: [note_path]
declarations:
  - name: MARGINALIA_OBSERVE
    payload: json
    run: ["python3", "-m", "marginalia", "skill", "observe"]
    needs: [note_path, review_heading, observe_heading, observe_state_dir, persona_name]
---

Read the note (the host puts `note_path` content in your prompt). Read the JSON at the end of the message: `added` is the new human-written text since the last reaction.

Write a short reaction in the persona's voice to what was added. Do not write headings (`#` lines), preambles, or code fences. Match the language of the added text.

End your reply with exactly one declaration line:

`MARGINALIA_OBSERVE: {"version": 1, "digest": "<copy digest from the JSON>", "body": "..."}`

Use a single line of JSON. Put newlines inside `body` as `\n`.