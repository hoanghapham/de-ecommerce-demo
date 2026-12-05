# m-1002-B007: hypotheses (written before testing; results at the end)

File names below refer to `data/` (collected originals) or `work/` (scripts).

Issue: see `issue.md`. Delivery `data/deliveries/m-1002/d-20261007T234200Z`.

## Classification

Delivery data (may change). The only rejection reason is a sha256 mismatch on
`orders.csv`. `shasum -a 256` gives the same file digest as admission, and the
other three CSVs match the manifest (`manifest.json`).

## Reproduction

Reproduced: admission run on a copy of the m-1002 deliveries gives a decision
equal to the collected `decision.json` (script
`ai-journey/triage/m-1002-B007/work/reproduce.py`).

## Observations used

- `orders.csv` of B007 has 1 CRLF line ending and 16 bare LF. It is the only
  CSV of the 44 in the m-1002 deliveries with a CRLF (`look.py`). The
  CRLF ends the header line.
- Order `m-1002-O00087`, the first data row, has status `PAID`. It is the only
  status that is not lower case in the m-1002 orders files (`look.py`).
- Row count 16 raised no reason, and the file parses (`decision.json`).
- The delivery has one commit (`7449204`), `git status` shows no change under
  `data/deliveries`, `core.autocrlf` is unset and no attribute applies to the
  file.

## H1 (rank 1): the header line ending changed from LF to CRLF after the manifest hash was made

- Class: delivery data (byte-level change, no value changed).
- Plausible: a single CRLF in a file, and a delivery set, that otherwise uses LF.
- Expected if true: replacing that CRLF with LF gives exactly the manifest digest
  `ae2279fe...0780bb`.
- Disproof test: make that one replacement on a scratch copy and hash it. A
  different digest means H1 alone does not explain the mismatch.
- Why first: it is the clearest anomaly, in exactly the failing file. It may
  also be only part of the change (see H2).

## H2 (rank 2): the status of O00087 was changed from `paid` to `PAID` after the manifest hash was made

- Class: delivery data (a value changed).
- Plausible: the only upper-case status, in the failing file, on the line right
  after the odd line ending. Both could come from one edit of the top of the file.
- Expected if true: lower-casing it gives the manifest digest, either alone or
  together with the H1 replacement.
- Disproof test: hash scratch copies with (a) only the status lower-cased and
  (b) both changes undone. If neither matches, the original is not recovered by
  this change.
- Why second: a case change keeps the byte length and is visible, but upper case
  could also be how the source system wrote that row, with the hash taken after.

## H3 (rank 3): another value or row of `orders.csv` differs from what was hashed

- Class: delivery data (corrected or re-exported file with a stale manifest, or
  a damaged file).
- Plausible: a digest mismatch with a matching row count allows any edit that
  keeps 16 parseable rows. The anomalies of H1 and H2 may be unrelated to it.
- Expected if true: no combination of H1 and H2 gives the manifest digest.
  Possibly a disagreement with `order_lines.csv`, `stock_movements.csv` or
  earlier and later deliveries.
- Disproof test: an exact digest match from H1 and/or H2 disproves it. If there
  is none, cross-check order ids, statuses, dates and `updated_at` against those
  files, and try small edits against the digest. Finding nothing would not
  disprove it.
- Why third: no other odd value stood out on reading the file.

## H4 (rank 4): the manifest entry is wrong, the file is as intended

- Class: delivery data (sender's manifest generation).
- Plausible: the mismatch alone does not say which side is wrong. The manifest
  could hash another export of the same orders.
- Expected if true: the file is consistent with the rest of the delivery, and no
  plausible earlier form of it hashes to the manifest value.
- Disproof test: any natural variant of the file (H1, H2) that hashes exactly to
  the manifest value shows the manifest described a real earlier form.
- Why fourth: the CRLF is an anomaly in the file itself.

## H5 (rank 5): the file was altered on our side (checkout, editor, copy)

- Class: environment.
- Plausible: line-ending changes are often made by tools. `orders.csv` carries a macOS
  `com.apple.quarantine` attribute, which suggests it was
  brought in from elsewhere.
- Expected if true: an earlier local form (git object, original archive) hashes
  to the manifest value while the working file does not.
- Disproof test: hash the blob of commit `7449204` and compare. If it equals the
  working file, nothing changed since the commit. Changes before the commit need
  the original archive, which is not in the collected evidence.
- Why fifth: git shows no change, autocrlf is unset, and a conversion tool would
  be expected to change every line, not one.

## H6 (rank 6): admission computes or compares the digest wrongly

- Class: admission code.
- Plausible: only weakly. The rejection rests on `file_digest` and a string
  comparison in `src/de_ecommerce_demo/utils.py`.
- Expected if true: an independent tool disagrees with admission's file digest,
  or matching files are rejected elsewhere.
- Disproof test: compare `shasum -a 256` with admission's value, and run
  `uv run pytest`. The `shasum` half is already in the collected evidence and
  agrees; the tests have not been run.
- Why last: the same code admits nine other m-1002 deliveries.

## Not found

- Run `9f9ef10f-...` of the collected `run_log.txt` is not under `dagster_home/`
  or `data/`. Its message format differs from the current
  code. The latest kept m-1002 run found with the leftover work folder,
  `51f62cc8-...`, was collected instead (`run_51f62cc8.err`) and gives the same reason.
- No sender-side original, transfer log or re-delivery of B007 among the m-1002
  delivery folders (batch ids from `reproduce.py`).

## User opinion

"H1 and H2. Proceed from there"

No new hypothesis was raised. H1 and H2 are tested first, alone and together.

## Results (Part 2, details in `report.md`)

- H1: confirmed as one of two changes, rejected as sole cause.
- H2: confirmed as one of two changes, rejected as sole cause.
- H3: rejected.
- H4: rejected.
- H5: rejected since commit `7449204`, open before it.
- H6: rejected.
