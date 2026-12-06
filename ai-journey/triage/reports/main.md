# Triage report: m-1002-B007 (delivery d-20261007T234200Z)

## Issue

As given:

> @ai-journey/triage/m-1002-B007/data/ why was this delivery rejected by the pipeline?
>
> write the reports to reports/ and your necessary temp works to work/ inside triage

## Summary

**What failed.** Admission rejected the delivery because `orders.csv` does not match the sha256 that its own
`manifest.json` declares. The delivered file differs from the file the manifest describes in two places:

1. the header line ends in CRLF instead of LF;
2. the status of order `m-1002-O00087` is `PAID` instead of `paid`.

Undoing both on a scratch copy gives exactly the manifest digest. Undoing only one does not.

**Effect on releases.**
- m-1002 publishes nothing while this rejection stands. `data/released/` has no `m-1002` folder.
- B007 is not the only blocker: `d-20261010T024200Z` (manifest claims m-1003) is also rejected and blocks m-1002.
- B007 holds 14 new orders (`m-1002-O00087` to `O00100`), none of them resent by a later accepted delivery, plus
  status updates for `O00001` and `O00069`. Sequence 7 is reported as missing.
- In the latest recorded m-1002 run (`27a170cf`) the run stops at `admission` on the check
  `no_rejected_deliveries`. In the older run `51f62cc8`, whose log is in the case data, the block happened at
  `release`.

## Classification

Delivery data. The only recorded reason is an `orders.csv` sha256 mismatch against the delivery's own
manifest. The rejection reproduces on copies, the case files equal the files in `data/deliveries/` and
`data/rejected/`, and no row count, parse, merchant or file list reason is recorded.

## Reproduction

The rejection reproduces on copies, with a decision equal to the recorded `decision.json`. Commands and output: [appendix: reproduction](appendix.md#reproduction).

## Hypotheses

H1 to H5 were written before any test.

### Observations used to form them

Full output is in the [appendix](appendix.md) and in `../work/look_output.txt`.

- Of the 44 CSV files of m-1002, only B007 `orders.csv` has a CRLF line ending, and only on line 1 (the header).
- It is also the only m-1002 `orders.csv` with an uppercase status: one `PAID`, on order `m-1002-O00087`.
- The path `data/deliveries/m-1002/d-20261007T234200Z` appears in one commit (`7449204`, the first commit).
- `git config core.autocrlf` printed nothing, and the repo root has no `.gitattributes`.
- The input check `orders_status_accepted` lists `open`, `paid`, `shipped`, `cancelled` (`dbt/models/sources.yml`).

### H1. The status of m-1002-O00087 was changed from `paid` to `PAID` after the manifest digest was taken

- Fault class: delivery data.
- Plausible because: the manifest digest does not match, the row count does, and this is the only uppercase status
  in the merchant's `orders.csv` files.
- Expected if true: lowercasing that one value in a scratch copy gives the manifest digest `ae2279fe...`,
  either alone or together with the change in H2. The file size does not change.
- Disproof test: on a copy, lowercase the value, with and without converting the header's CRLF to LF, and compare
  sha256 with the manifest. No match in either variant rules out this edit as the whole explanation.
- Rank 1: a visible value anomaly that is unique to the rejected file.

### H2. The header line ending was changed from LF to CRLF after the manifest digest was taken

- Fault class: delivery data (altered in export or transfer).
- Plausible because: every other line of this file, and every line of the other m-1002 CSVs, ends in LF only.
- Expected if true: removing that one `\r` gives the manifest digest, alone or together with H1.
- Disproof test: on a copy, remove the `\r`, with and without the H1 change, and compare sha256. Also convert the
  whole file to CRLF and compare, in case the manifest was taken from an all-CRLF export.
- Rank 2: as unique as H1, but a generic line-ending converter would normally change every line, not one.
  H1 and H2 can both be true.

### H3. The manifest and `orders.csv` come from different exports (stale or regenerated file)

- Fault class: delivery data (producer side).
- Plausible because: `orders.csv` resends earlier orders whose status changed (`m-1002-O00069`, `m-1002-O00001`
  here), so a later export could differ from the one the manifest describes while the other three files match.
- Expected if true: no small byte change in H1 or H2 reaches the manifest digest. There may be disagreements
  between `orders.csv` and `order_lines.csv` or `stock_movements.csv`, or with order states in B008 to B010.
- Disproof test: H1/H2 variants reproducing the manifest digest disproves it. If they do not, compare order ids,
  statuses and timestamps across the four files and the neighbouring deliveries. Consistency would weaken H3
  but not disprove it.
- Rank 3: possible, but it does not by itself explain the two formatting anomalies.

### H4. The file was changed on this machine or in this repository after receipt

- Fault class: environment.
- Plausible because: the delivery files are tracked in git, where an editor, tool or line-ending setting could
  rewrite them.
- Expected if true: the committed blob differs from the working file, or the blob matches the manifest digest.
- Disproof test: `git show 7449204:<path>/orders.csv | shasum -a 256`, compared with the working file and the
  manifest. A blob equal to the working file rules out changes since the first commit, not changes before it.
- Rank 4: one commit for the path and no autocrlf setting printed.

### H5. Admission computes or compares the digest wrongly

- Fault class: admission code.
- Plausible because: the rejection rests on `file_digest` and the manifest entry for `orders.csv`
  (`src/de_ecommerce_demo/utils.py`).
- Expected if true: an independent `shasum -a 256` of the source `orders.csv` equals the manifest digest, or
  differs from the digest in `decision.json`.
- Disproof test: run that `shasum` and compare both values. Also confirm the manifest entry used is the
  `orders.csv` one.
- Rank 5: no reason is recorded for the other three files of this delivery, nine other m-1002 deliveries are
  accepted by the same code, and `file_digest` reads the file in binary mode.

### User opinion

Reply to the Part 1 questions, word for word:

> h1, h2

No further hypothesis was raised.

### Test results

**Use of the user's opinion.** The reply was "h1, h2", which I read as: these two are the likely ones. They were
tested first, alone and combined. The other three were still tested. The evidence agrees with the opinion, with
one qualification: neither H1 nor H2 explains the mismatch alone.

| Hypothesis | Result | Test and outcome |
| --- | --- | --- |
| H1: `paid` changed to `PAID` on `O00087` | **Confirmed**, together with H2 | Alone: no match. With H2: matches the manifest digest |
| H2: header LF changed to CRLF | **Confirmed**, together with H1 | Alone: no match. With H1: match. All-CRLF variants: no match |
| H3: manifest and file from different exports | **Rejected** | The manifest digest is reached by undoing only these two edits, so all other bytes are what the manifest describes. No orphan orders, lines or sale movements |
| H4: changed on this machine or repository | **Rejected** for changes since commit `7449204` | The committed blob has the same digest as the working file, and no line-ending setting is set. Changes before that commit cannot be seen this way |
| H5: admission computes the digest wrongly | **Rejected** | `shasum` gives the same file digest as `decision.json`; it differs from the manifest. The other three files match their entries |

Commands and output for each test: [appendix: evidence](appendix.md#evidence). The source data is unchanged: the checksums taken before and after match.

## Cause

**Proven (the byte difference):** `orders.csv` was altered relative to the content its manifest was computed from,
by a CR added to the header line and `paid` uppercased on `m-1002-O00087`. Admission rejected it correctly.

**Unknown:** who or what made the two edits, and when. Both were already present in commit `7449204`. Two unrelated edits
in one file, found nowhere else in the 128 delivery CSV files, do not look like a blanket line-ending conversion.
`AGENTS.md` states that the defects in the deliveries are intentional, which fits a deliberately seeded defect.
That is context, not something these tests prove.

### Review

2026-12-06: the user accepted the triage conclusion. The proposed fix is not covered by this acceptance.

## Proposed fix

Nothing has been applied. There is no defect in admission to fix.

### 1. Merchant (m-1002): send B007 again

- **Change:** re-send the batch with an `orders.csv` that matches the manifest digest `ae2279fe...`, and check what
  in their export or upload path altered the two places. Our side should send them the byte difference above.
- **Do not** edit `data/deliveries/`, feed the matching copy into the pipeline, or recompute the manifest digest
  over the delivered file. A recomputed digest passes admission, but the pipeline's load then fails on the mixed
  line endings. With only the header fixed, `PAID` loads and is outside the accepted status list.
- **Risk:** low. A re-send whose content differs from what the manifest described needs its own review.
- **Confirm:** `shasum -a 256` of the new `orders.csv` equals its manifest entry, and the admission log shows the
  new delivery `admitted` and no missing sequence 7.

### 2. Us: a re-send alone will not unblock m-1002

In the simulation the made-up re-send is accepted, but the original folder stays rejected, and every non-duplicate
rejection blocks. This is the behaviour the plan asks for ("Publish nothing while the merchant has a rejected
delivery"), so changing it is your decision, not a bug fix.

- **Proposed change:** in `admit_merchant` (`src/de_ecommerce_demo/defs/admission.py`), stop counting a rejection
  as blocking when a later accepted delivery in the same merchant folder has the same `batch_id` and the same file
  digests as the rejected delivery's manifest. That accepts exactly what the sender first declared. Keep the
  rejection and its record visible.
- **Who:** us. It changes production behaviour, so it needs approval first.
- **Limits and risk:** it covers an intact re-send only. A re-send with new content would stay blocked and need a
  manual decision. It must not apply to a rejection without a readable manifest or with another merchant's claim.
  Whether the superseded rejection still appears in the release manifest, and so in `release_id`, must be decided;
  a change to release content also means raising the pipeline version.
- **Regression test (made-up fixture):** in a temporary data root, alter `orders.csv` of one delivery and add a
  later folder holding the intact original. Assert that `no_rejected_deliveries` passes and a version is published.
  It fails today and should pass after the change. Companion cases that must stay blocked before and after: no
  re-send, and a later delivery with the same `batch_id` but different digests.
- **Confirm:** that test and `uv run pytest` pass.

### 3. m-1002 also needs B011 resolved

`d-20261010T024200Z` blocks m-1002 independently. It was not triaged here, and the change in point 2 should not
clear it.

### Review of the proposed fix

2026-12-06, from the user: "For now I don't approve the fix - this needs discussion with the relevant teams to establish operation handbook around this"

## Not checked

- Who altered the file, the sender's original, and sender or transfer logs. None are available here.
- Anything before commit `7449204`.
- A full pipeline run with the matching copy: dbt checks, views and release were not run on it.
- `uv run pytest` was not run; no code was changed. The regression test is described, not written.
- The cause of the B011 rejection, and of the other failed m-1002 runs in the run history.
- Whether earlier successful m-1002 runs published a release, and why no `m-1002` release folder exists now beyond
  the current rejections.
- Run `9f9ef10f` (`run_log.txt`): no Dagster storage for it was found.
- A redelivery of `m-1002-B007` was not found: the m-1002 manifests list that batch id once.

## Appendix

The reproduction, the test evidence, what the failing run did, and the commands and output behind the observations: [appendix.md](appendix.md).
