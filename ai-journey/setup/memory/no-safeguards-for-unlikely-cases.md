---
name: no-safeguards-for-unlikely-cases
description: "Do not keep code, tests or safeguards for situations that are unlikely to happen"
metadata:
  node_type: memory
  type: feedback
  originSessionId: d3754b9c-64be-4d71-aac6-a5c02ae4cdc2
  modified: 2026-12-05T13:50:27.888Z
---

In this project, do not keep or add code, tests or safeguards for unlikely situations, such as a manual partial run that no normal workflow triggers.

**Why:** the user said "do not keep things that are unlikely to happen" (2026-12-05) after being offered a second blocking condition kept only for such a run; they value simple code.

**How to apply:** propose the simpler design and mention the unlikely case in a sentence, or in the docs, rather than guarding it. Related: [[claims-grounded-in-data]].
