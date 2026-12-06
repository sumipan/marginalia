---
name: callout
description: Ask the human one question; their reply is copied verbatim into a note section.
side_effects:
  writes: [note_path]
declarations:
  - name: MARGINALIA_CALLOUT
    payload: json
    run: ["python3", "-m", "marginalia", "skill", "callout"]
    needs: [note_path, callout_heading]
---

When the host asks you to write a callout question, output exactly one short question in the persona's voice (for example, "Summarize today in three lines.").

Do not write headings, preambles, code fences, or declaration lines.