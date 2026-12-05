# Triage report: m-1002-B007 (delivery d-20261007T234200Z)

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

## Evidence

All commands were run from the repo root. Scripts and outputs are in `ai-journey/triage/work/`. "Source" is
`data/deliveries/m-1002/d-20261007T234200Z`; "matching copy" is
`ai-journey/triage/work/repaired/m-1002/d-20261007T234200Z`.

Source data unchanged: `diff reports/deliveries_before.sha256 reports/deliveries_after.sha256` printed nothing.

### Reproduction

`PYTHONDONTWRITEBYTECODE=1 .venv/bin/python ai-journey/triage/work/reproduce.py ai-journey/triage/work/delivery_copy/m-1002 ai-journey/triage/work/case_copy/decision.json`

{{reproduce_output.txt}}

### Candidate edits against the manifest digest

`python3 -I ai-journey/triage/work/variants.py ai-journey/triage/work/delivery_copy/m-1002/d-20261007T234200Z <matching copy>/orders.csv`

{{variants_output.txt}}

{{byte_diff.txt}}

### Independent digest, git history and git settings

{{tests_h4_h5.txt}}

### Line endings and status spelling in all deliveries

`python3 -I ai-journey/triage/work/all_merchants_look.py data/deliveries`

{{all_merchants_output.txt}}

### Consistency with the other files and neighbouring deliveries

`python3 -I ai-journey/triage/work/consistency.py ai-journey/triage/work/delivery_copy/m-1002`

{{consistency_output.txt}}

### Admission and load on scratch copies

`simulate.py` and `load_check.py` in the work folder, each run with `.venv/bin/python` and the work folder as
argument. The folder `d-20261011T120000Z` is a made-up redelivery used only for this simulation. `load_check.py`
calls the pipeline's `load_delivery` on an in-memory DuckDB and applies the accepted status list as a query; it
does not run dbt.

{{simulate_output.txt}}

### Latest recorded m-1002 run

`python3 -I ai-journey/triage/work/run_steps.py ai-journey/triage/work/logs/27a170cf-b4ff-4ab0-abc9-e0c596be73ad.db`
(a copy of the run database)

{{latest_run_output.txt}}

## Hypotheses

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

## Cause

**Proven (the byte difference):** `orders.csv` was altered relative to the content its manifest was computed from,
by a CR added to the header line and `paid` uppercased on `m-1002-O00087`. Admission rejected it correctly.

**Unknown:** who or what made the two edits, and when, other than not after commit `7449204`. Two unrelated edits
in one file, found nowhere else in the 128 delivery CSV files, do not look like a blanket line-ending conversion.
`AGENTS.md` states that the defects in the deliveries are intentional, which fits a deliberately seeded defect.
That is context, not something these tests prove.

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

## Not checked

- Who altered the file, the sender's original, and sender or transfer logs. None are available here.
- Anything before commit `7449204`.
- A full pipeline run with the matching copy: dbt checks, views and release were not run on it.
- `uv run pytest` was not run; no code was changed. The regression test is described, not written.
- The cause of the B011 rejection, and of the other failed m-1002 runs in the run history.
- Whether earlier successful m-1002 runs published a release, and why no `m-1002` release folder exists now beyond
  the current rejections.
- Run `9f9ef10f` (`run_log.txt`): no Dagster storage for it was found.
