---
name: claims-grounded-in-data
description: Docs and suggestions must describe only cases the delivered data actually shows
metadata:
  node_type: memory
  type: feedback
  originSessionId: d3754b9c-64be-4d71-aac6-a5c02ae4cdc2
  modified: 2026-12-05T07:44:14.730Z
---

In this project, do not write about or build for cases that the delivered data does not contain. Check the data before stating a behaviour, and label any made-up example as made up.

**Why:** the user objected three times (2026-12-05): to illustrative bad values presented without saying they were invented, and to two README claims about data scenarios that never occur (a resend dropping a line, a batch resent with different content), which they called "making things up" and want mentioned nowhere.

**How to apply:** when documenting rules or proposing changes in README, docs or replies, verify the scenario against `data/deliveries/` first; leave it out if absent.
