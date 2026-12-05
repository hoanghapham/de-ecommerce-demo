# Devil's advocate review: `feat/pipeline` vs `main`, round 1

Reviewed 2026-12-05. Local one-machine demo only.

**Repo state moved during the review.** The changes handed over as uncommitted (`docs/plan.md`, `docs/progress.md`, `tests/*`, `tests/helpers.py`) were committed at 12:03 as `2dbc08a`. `README.md` is now the one **uncommitted** change and was still being edited; README line numbers are as last read (154 lines; it has since grown to 157).

**Verification run**

| What | Where | Result |
| --- | --- | --- |
| `uv run pytest` (`-p no:cacheprovider`) | repo, temp data roots | 47 passed in 198 s |
| `dg check defs` | scratch copy of `HEAD` | passes |
| `scripts/run_pipeline.py` | scratch copy | all three merchants publish `v1`, 2 alerts, 32.8 s |
| `scripts/prove_idempotency.py` | scratch copy | 5/5 PASS, 76 s |
| `dg launch --assets '*' --partition m-1003` | scratch copy | succeeds |
| Edge cases (findings 2, 3, 6, 7, 8, 14, 15) | scratch data roots | reproduced as described |
| One delivery at a time, random order (seed 1), all merchants | scratch | final releases byte-identical to a clean build |
| Test integrity audit (section 5) | scratch | 67 data mutations, code mutants against pytest and the proofs |

Nothing was written to the repo's `data/`. "Reproduced" means I ran it. "Inferred" means from reading the code.

## 1. Summary

The pipeline core works and follows the plan closely, but it is not submittable: `ai-journey/` is empty, `open` orders are dropped from revenue against the wording of the instructions, and blank values can publish understated figures without an error; no test is gamed, but the completeness check cannot detect a delivery lost in `load`.

## 2. Evaluation Overview

| # | Title | Severity | Demo likelihood | Verdict |
| --- | --- | --- | --- | --- |
| 1 | `ai-journey/` is empty and the triage example is missing, though ticked done | Critical | Certain | Fix now |
| 2 | `open` orders are excluded from revenue; instructions exclude only cancelled | High | Certain | Fix now |
| 3 | Blank status, qty or price publishes lower revenue without an error | High | Possible | Fix now |
| 17 | Completeness check cannot see a delivery lost in `load` | High | Unlikely | Fix now |
| 4 | README is about 1,700 words against "about half a page" | Medium | Certain | Fix now |
| 5 | Idempotency proof is weaker than "any order, identical releases" | Medium | Certain (gap) | Fix now |
| 18 | Tests stay green with several guarantees removed | Medium | Certain (gap) | Fix now (three tests) |
| 6 | Release manifest goes stale depending on arrival order | Medium | Possible | Fix now |
| 7 | A changed resend of a batch is never rejected at admission | Medium | Possible | Fix now (author decides rule) |
| 8 | All deliveries rejected publishes an empty release | Medium | Unlikely | Fix now |
| 9 | Plan text still requires things that were removed | Low | Certain | Fix now |
| 10 | Proof and tests take longer than "well under a minute" | Low | Certain | Defer |
| 11 | Checks beyond the requirements (about 130 lines) | Low | Certain | Leave as is (optional trim) |
| 12 | Removable code and test overlap | Low | Certain | Optional trim |
| 13 | Some joins are not scoped by merchant, against `AGENTS.md` | Low | Certain (no effect today) | Leave as is |
| 19 | Some test assertions are self-referential or order-blind | Low | Certain | Fix now |
| 14 | Money reconciliation compares totals only | Low | Unlikely | Fix now if time |
| 15 | A badly named delivery folder crashes the merchant in `load` | Low | Unlikely | Defer |
| 16 | Two overlapping runs of one merchant can publish the older snapshot last | Low | Unlikely | Leave as is |

## 3. Plan vs Instructions, and Solution vs Plan

### Question 1: does the plan stick to the instructions?

**Mostly yes. One requirement is bent materially (open orders), one is weakened (any order, identical releases), and the additions are modest rather than far-fetched.**

| Topic | Instructions (`docs/takehome_instructions.md`) | Plan (`docs/plan.md`) | Assessment |
| --- | --- | --- | --- |
| Counted orders | L53-54: "per day, number of orders, net revenue and net margin. Latest order state wins; cancelled orders do not count." | L206: "\"Counted orders\" are resolved orders with latest status `paid` or `shipped`." | Bent. Finding 2 |
| Proof | L66-67: "Running the pipeline twice over the same deliveries, in any order, yields identical releases." | L246-247: "`release_id` and view contents are identical ... Compare view contents, not version numbers" | Weakened. Findings 5, 6 |
| Duplicates | L48-49: "A duplicate of an accepted batch changes nothing." | L132: same `batch_id` **and** identical file digests | Reasonable reading, but silent on a changed resend. Finding 7 |
| Run time | L109-110: "Everything runs locally with one or two commands and finishes in well under a minute" | L256: "The full run must finish in well under a minute" | Narrowed to the run command. Finding 10 |
| README | L115: "A short **README** (about half a page)" | L20: "the user writes these" | Left to the user; not met. Finding 4 |
| AI journey | L127-130: "An **`ai-journey/` folder** ... This is required" | L20: user writes it, except triage | Not done. Finding 1 |
| Triage bonus | L100-102: "triage the cause and propose the fix, with its reasoning and your review visible" | L139: copy files, decision JSON and log lines | The plan only collects evidence. No step produces the triage itself. Finding 1 |
| Quality checks | L70-73: completeness, no duplicates, referential integrity, reconciliation | L166-178, L213-220: those plus schema/types, accepted values, price/cost history, lines vs sale movements, movement SKU share, view keys, isolation | Additions. Finding 11 |
| Referential integrity | L72: "between lines, orders and articles" | L173-174: also movements to articles and orders | Addition, cheap |
| Run overview | L77-79: "a run overview that shows which merchant failed at which step and why" | L254-260: all-merchants command with its own overview | Justified by "one or two commands"; the custom table duplicates part of the Dagster Runs page |

Not far-fetched: the unknown-article 1% threshold (a judgment the reflection asks for), the release pool, `release_id`, the exceptions file. Not dropped: admission, the three views, versioned releases, per-merchant partitions, retries. "Pick one" bonus is respected (L75 vs plan L98-100).

### Question 2: does the solution stick to the plan and instructions?

**Yes for the pipeline: every phase is implemented as written and the expected figures hold. The gaps are deliverables (findings 1, 4) and plan text that no longer matches (finding 9). Over-engineering is moderate and spread thin: about 20 lines can go without touching the plan, about 200 with plan edits. No subsystem is worth removing.**

`AGENTS.md` rules: dependencies were approved and recorded (`docs/progress.md:44,56`); I found no unwarranted abstraction; merchant scoping has literal gaps (finding 13).

## 4. Findings

### Critical

#### 1. `ai-journey/` is empty and the triage example is missing, though ticked done

- **Risk:** A required deliverable that "weighs significantly in the evaluation, on par with the code" (instructions L129-130, L173-174) is absent.
- **Mechanism (reproduced):** `ai-journey/` is an empty directory and `git ls-files ai-journey` returns nothing. `docs/plan.md:139` is ticked and L141 says "the triage example folder exists". A copy sits in `temp/triage/m-1002-B007/`, which `.gitignore` excludes; its `run_log.txt` predates the current log format (`ALERT` without brackets, `admitted_rows`). Another copy is inside `stash@{0}`. `tests/test_admission.py:24` defines `TRIAGE_DIR` and never uses it, so nothing noticed. `README.md:143` says the plan, prompts, toolchain and overrides are in that folder.
- **Blast radius:** The submission fails the required AI section and the agentic bonus; the README makes a false statement.
- **Likelihood (demo):** Certain.
- **Fix:**
  ```
  ai-journey/
    plan.md            the plan as used (L178-179)
    prompts.md         key prompts (L180-181)
    toolchain.md       tools, models, skills, MCP servers (L182-183)
    judgment.md        where AI helped, was wrong, was overridden (L184-185)
    workflow.md        setup, split of work, one closed loop, one catch (L89-98)
    triage/m-1002-B007/
      <files copied from a fresh run, with run_log.txt from that run>
      triage.md        agent's cause, proposed fix, your review (L100-102)
  ```
  Re-copy the triage files from a new run, not from `temp/`. Remove `TRIAGE_DIR` or assert the folder exists.
- **Verdict:** Fix now.

### High

#### 2. `open` orders are excluded from revenue; instructions exclude only cancelled

- **Risk:** `daily_revenue` and `article_performance` omit orders the instructions say should count.
- **Mechanism (reproduced on `data/deliveries/`):** `dbt/models/daily_revenue.sql:30` and `article_performance.sql:29` filter `status in ('paid', 'shipped')`; the three reconciliation tests repeat it (`order_count_matches_deliveries.sql:20`, `quantity_sold_matches_deliveries.sql:20`, `revenue_and_margin_match_deliveries.sql:20`), so they agree by construction. Excluded from non-cancelled net revenue:

  | Merchant | Open orders | Excluded revenue | Share |
  | --- | --- | --- | --- |
  | `m-1001` | 3 | 299.10 | 2.2% |
  | `m-1002` | 19 | 5,289.77 | 16.4% |
  | `m-1003` | 16 | 4,914.72 | 18.6% |

  All 38 open orders have `sale` movements, so `stock_on_hand` treats them as sold while revenue does not. The plan's expected value for `m-1003` on 2026-10-01 (L201: 6 orders, 1828.27) bakes this in; counting every non-cancelled order gives 7 orders, 2216.63, margin 1280.43. `docs/progress.md` records no decision, and `README.md:46` states the rule without a reason or the amount.
- **Blast radius:** The headline figures of two merchants differ by 16-19% from the literal requirement.
- **Likelihood (demo):** Certain.
- **Fix:** Follow the instruction.
  ```sql
  where status <> 'cancelled'            -- daily_revenue.sql, article_performance.sql
  where latest.status <> 'cancelled'     -- the three reconciliation tests
  ```
  Update plan L201 and L206, `tests/test_views.py:109,153` and `README.md:46`. Apply finding 3 too, so a blank status cannot slip either way. If you keep `paid`/`shipped`, it must be a stated, justified deviation in the README with the table above. The plan says not to change expected values to match results, so this needs your explicit decision.
- **Verdict:** Fix now.

#### 3. Blank status, qty or price publishes lower revenue without an error

- **Risk:** Revenue is silently lost, against "nothing lost" (instructions L9).
- **Mechanism (reproduced, `m-1001`, manifest updated so the delivery is admitted):** `parses_as.sql:12` skips nulls, `only_values.sql:6` (`not in`) never matches null, and not-null tests cover ID columns only. `sum()` ignores nulls in both the views and the reconciliation, so they agree.

  | Blanked value | Published | Net revenue (baseline 13387.70, 51 orders) | Signal |
  | --- | --- | --- | --- |
  | one `qty` | yes | 13352.80 | warn `lines_match_sale_movements` |
  | one `unit_price_net` | yes | 13352.80 | warn `order_lines_price_and_cost_known` |
  | one `status` | yes | 13352.80, 50 orders | **none** |

  Inferred, not run: a blank `qty_delta` drops out of stock the same way; a blank `updated_at` can let an older order version win.
- **Blast radius:** Wrong revenue, margin or stock released as checked.
- **Likelihood (demo):** Possible. The delivered data has no blanks outside `stock_movements.order_id` (verified); needs a defective delivery, which is the scenario the task is about.
- **Fix:** Add `not_null` in `dbt/models/sources.yml` for `orders.order_date`, `status`, `updated_at`; `order_lines.qty`, `unit_price_net`, `unit_cost_net`; `stock_movements.qty_delta`, `reason`:
  ```yaml
            - not_null:
                name: orders_status_not_null
  ```
  This reverses an accepted tradeoff (`docs/progress.md:25,27`). The acceptance was about "that check"; the reproduced effect is a published undercount, so please reconfirm. Update plan L176.
- **Verdict:** Fix now.

### Medium

#### 4. README is about 1,700 words against "about half a page" (uncommitted)

- **Risk:** The README misses an explicit format requirement in the area scored as "Judgment".
- **Mechanism:** Instructions L115: "A short **README** (about half a page)"; L132 time box. `README.md` is 154 lines; the thousands-of-merchants section alone (L94-126) exceeds the whole budget. The reflection (L128-139) is slightly over "2 to 3 sentences or bullet points each". It is not committed.
- **Blast radius:** Evaluator impression; key decisions get buried.
- **Likelihood (demo):** Certain.
- **Fix:** Keep L115's five topics and the reflection at 2-3 bullets, aim for roughly one page. Cut "Results on the delivered data", "Layers" table, "What the idempotency proof shows" and "Repository layout" (about 50 lines) or move them to `docs/`. Keep the thousands section to the four named headings with 2 bullets each. Commit it.
- **Verdict:** Fix now.

#### 5. Idempotency proof is weaker than "any order, identical releases"

- **Risk:** The proof passes without showing what the requirement asks.
- **Mechanism:** (a) Proofs compare `release_id` and view rows (`prove_idempotency.py:147-158,208-212`), not the release folder, so `release_manifest.json` differences pass (finding 6). (b) Arrival across runs is not exercised (`README.md:92`); the late-delivery proof was removed at your request (`docs/progress.md:179-181`). Correction after the test audit: an earlier draft of this finding said the shuffled folder listing tests nothing because `admission.py:44` sorts. That was wrong. Removing the `sorted()` makes the order proof fail (`m-1002 seed 7: Shuffled run changed the release_id`), so the listing shuffle is a working guard and should stay.
- **Blast radius:** A reviewer reading "identical releases" (L66-67) and "late deliveries handled" (L143) finds neither shown directly.
- **Likelihood (demo):** Certain as a gap.
- **Fix:** Compare the folders:
  ```python
  assert digest_files(latest_dir(data_root, merchant)) == digest_files(latest_dir(baseline, merchant))
  ```
  I diffed the proof's shuffled releases against its baseline: byte-identical for all merchants and both seeds, so this passes today. Add one arrival proof (hold back the original of `m-1001-B005`, run, add it, run, compare with baseline); it fails until finding 6 is fixed. I know you removed a late-delivery proof as not asked for; "in any order" is the reason to reconsider.
- **Verdict:** Fix now.

#### 6. Release manifest goes stale depending on arrival order

- **Risk:** The same set of deliveries yields different releases.
- **Mechanism (reproduced):** `derive_release_id` hashes `(batch_id, file sha256)` of accepted deliveries (`release.py:44-46`) but the manifest records `delivery_id` and the whole original manifest (`release.py:104`). Run `m-1001` while only the re-delivery `d-20261006T013100Z` is present, then add the original `d-20261005T233100Z` and run: same `release_id`, nothing published, `LATEST` keeps listing the copy. A clean build lists the original. Parquet files identical, `release_manifest.json` differs. Plan L95 promises the manifest "never goes stale". Same root cause: swapping two manifests' `sequence` values publishes nothing (reproduced).
- **Blast radius:** Lineage in the release is wrong; "identical releases" is false for this order. View figures are unaffected in the reproduced cases.
- **Likelihood (demo):** Possible. Needs the original to appear after its copy with no later change to the merchant's inputs; any later change republishes a correct manifest (confirmed by the random-order run).
- **Fix:** Hash what the manifest records:
  ```python
  "accepted": admitted.accepted,   # delivery_id and manifest, already ordered by (sequence, delivery_id)
  ```
  Excluding the later duplicate still publishes nothing, so that proof holds. Update plan L95 and L229.
- **Verdict:** Fix now.

#### 7. A changed resend of a batch is never rejected at admission

- **Risk:** One repeated batch with any byte difference either freezes the merchant or is merged silently.
- **Mechanism (reproduced):** Duplicate detection needs equal digests (`utils.py:203-213`). Resend `m-1001-B005` with one order status corrected: both admitted, `stock_movements_movement_id_unique_across_deliveries` fails with 24 rows, and the merchant cannot release; the message does not mention the batch. Same resend with an empty movements file: both admitted, released, no log line about the conflicting batch. With equal `sequence` and `updated_at`, the later `delivery_id` decides.
- **Blast radius:** That merchant stays on old numbers until someone removes a folder from a read-only input, or gets unannounced merged data. Instructions L46-48 expect a per-delivery admission decision.
- **Likelihood (demo):** Possible. Not in the delivered data.
- **Fix:** Reject at admission, consistent with "earliest wins":
  ```python
  elif same_batch:
      reasons.append(f"batch {manifest.batch_id} was already admitted as {past_delivery_id} with different files")
      break
  ```
  It is then alerted and kept aside while releases continue. The alternative (block) is defensible; if you keep it, add at least a warning naming both deliveries. `README.md:48` already describes the current behaviour and would need the matching edit.
- **Verdict:** Fix now, after you choose the rule.

#### 8. All deliveries rejected publishes an empty release

- **Risk:** `LATEST` moves from good figures to empty views.
- **Mechanism (reproduced):** Remove every `manifest.json` of `m-1001` after `v1`: all deliveries rejected, every check passes on empty tables, `v2` is published with no rows, run succeeds.
- **Blast radius:** The merchant reads zero revenue and stock. `v1` stays on disk.
- **Likelihood (demo):** Unlikely. Needs every delivery of a merchant to fail, for example a damaged data folder, or a new merchant whose only delivery is bad.
- **Fix:** In `publish_merchant`, before writing:
  ```python
  if not admitted.accepted:
      raise dg.Failure(description=f"{subject} no admitted deliveries, LATEST left unchanged",
                       metadata={"merchant_id": merchant_id, "step": STEP, "check": "no_admitted_deliveries"})
  ```
- **Verdict:** Fix now. Five lines.

### Low

#### 9. Plan text still requires things that were removed

- **Risk:** A restart from files (`AGENTS.md`, "Working state") follows stale requirements.
- **Mechanism:** Plan L114 "row counts per step" vs `progress.md:52` (removed for admission, `admission.py:149-152`). Plan L115 "Each phase's verification script compares the digests" vs `progress.md:175` (proof no longer does). Plan L139/L141 ticked and "triage example folder exists" vs finding 1.
- **Blast radius:** Documentation trust; evaluator sees ticked boxes that are false.
- **Likelihood (demo):** Certain.
- **Fix:** Amend L114 to "except admission", L115 to "the pytest phase tests compare ...", untick L139 until finding 1 is done.
- **Verdict:** Fix now.

#### 10. Proof and tests take longer than "well under a minute"

- **Risk:** Read literally, instructions L109-110 are not met.
- **Mechanism (measured):** run 32.8 s (met), proof 76 s, tests 198 s, install adds two commands (`running.md`).
- **Blast radius:** Minor evaluator friction.
- **Likelihood (demo):** Certain.
- **Fix:** No new machinery. State in the README that the minute applies to the pipeline run, with the other two timings. If you want the proof under a minute, drop one seed and merge the two failure proofs; I did not measure the saving.
- **Verdict:** Defer.

#### 11. Checks beyond the requirements (about 130 lines)

- **Risk:** Review surface and Dagster check noise with little added protection.
- **Mechanism:** Candidates, all plan-mandated:

  | Item | Lines | Lost if deleted |
  | --- | --- | --- |
  | `tests/order_lines_price_and_cost_known.sql` (plan L178) | ~29 | Price anomaly warning; never fires on delivered data |
  | `not_null` on `merchant_id`, `delivery_id` in four sources (loader sets both) | ~32 | Nothing realistic |
  | `merchant_id` not_null on three views (`only_values` stays) | ~9 | Null merchant detection |
  | Movement to article warn and 1% share (`sources.yml:169-174`, share test) (plan L173) | ~18 | A referential check not asked for |
  | `not_null` on view measures (`views.yml`) | ~30 | Guard against a model bug producing null |

  Keep `lines_match_sale_movements`: it was the only signal for the blank `qty` in finding 3. Note that the one unknown line raises three checks plus a log warning.
- **Blast radius:** None functionally.
- **Likelihood (demo):** Certain.
- **Fix:** If trimming, delete the first two rows and their plan entries (L176, L178).
- **Verdict:** Leave as is; optional.

#### 12. Removable code and test overlap

- **Risk:** More to read in a 2-4 hour task (instructions L132-134, L166-167; plan L18).
- **Mechanism:**

  | Remove | Lines | Lost | Plan edit |
  | --- | --- | --- | --- |
  | `test_second_run_publishes_nothing`, `test_same_inputs_give_identical_files` (`test_release.py:103-120`), covered by proofs 1 and 2 once finding 5 is fixed | ~18 | pytest-only coverage and the skip log assertion | no |
  | `TRIAGE_DIR`, `test_admission.py:24` (or use it) | 1 | Nothing | no |
  | Staging copy, `rebuild_staging` (`admission.py:58-77`) and its test; load reads `deliveries/` | ~30 | A snapshot of what was admitted | L135 |
  | Custom overview formatting, `run_pipeline.py:36-49,100-112` | ~30 | Check-level reason in the CLI table | L260 (would weaken the bonus; not advised) |

  The five hand-written retry and failure wrappers (`admission.py:180-195`, `load.py:116-133`, `input_checks.py:130-140`, `views.py:134-151`, `release.py:192-212`, about 80 lines) look repetitive, but they retry only transient errors as plan L118-119 asks, and a shared helper would cut against "no new abstractions". Leave them.
- **Blast radius:** None.
- **Likelihood (demo):** Certain.
- **Fix:** Take the first two. Apply finding 19 to `test_release.py` first.
- **Verdict:** Optional trim.

#### 13. Some joins are not scoped by merchant

- **Risk:** Literal breach of `AGENTS.md` "Scope every path, key and join by merchant ID" (plan L152).
- **Mechanism:** `exists_in_same_delivery.sql:7`, `stock_movements_unknown_sku_share.sql:5`, `completeness_against_manifests.sql:26`, `expected_columns_present.sql:29-30`, `order_lines_price_and_cost_known.sql:23`, and the `movement_id` uniqueness test (`sources.yml:165-166`) omit `merchant_id`.
- **Blast radius:** None today: one database and schema per run holds one merchant.
- **Likelihood (demo):** Certain in code, no observable effect.
- **Fix:** Add one line to `AGENTS.md` that a per-merchant database satisfies the rule for input tests, rather than adding columns to the bookkeeping tables.
- **Verdict:** Leave as is.

#### 14. Money reconciliation compares totals only

- **Risk:** Revenue booked on the wrong day or article passes every check.
- **Mechanism (reproduced):** In a copied dbt project I shifted `daily_revenue.net_revenue` by one date (totals unchanged). All view tests passed and `v1` was published with 2026-10-01 showing 1255.40 instead of 784.70. `revenue_and_margin_match_deliveries.sql:34-41,49-60` aggregates per merchant. Order count is checked per date and quantity per SKU, but money is not. Plan L215 asks totals, which satisfies instructions L72-73 literally.
- **Blast radius:** Wrong daily or per-article figures behind a green run.
- **Likelihood (demo):** Unlikely. Needs a model bug.
- **Fix:** In the existing test, group `counted_lines` by `order_date` and join to `daily_revenue` on it; group by `sku` and join to `article_performance`. No new file.
- **Verdict:** Fix now if time; it is the cheapest strengthening of the core promise.

#### 15. A badly named delivery folder crashes the merchant in `load`

- **Risk:** One odd folder blocks a merchant instead of being kept aside.
- **Mechanism (reproduced):** A valid delivery folder renamed with a `-retry` suffix passes admission; `load.py:47` `strptime` raises `ValueError`, which `load.py:118-133` does not catch. The run fails with a generic op error and no merchant or delivery metadata (plan L119).
- **Blast radius:** That merchant's release.
- **Likelihood (demo):** Unlikely. Instructions L21-22 define folder names as upload times.
- **Fix:** Add an admission reason when the folder name does not match `d-%Y%m%dT%H%M%SZ`.
- **Verdict:** Defer.

#### 16. Two overlapping runs of one merchant can publish the older snapshot last

- **Risk:** `LATEST` moves back to figures from fewer deliveries.
- **Mechanism (inferred, not run):** The pool serializes `release` only. A run admitted earlier that releases later sees a different `release_id` and publishes (`release.py:153`). Both runs also rebuild the same `staging/<merchant_id>/` (`admission.py:68-69`), so the more common outcome is a loud failure.
- **Blast radius:** One merchant until the next run.
- **Likelihood (demo):** Unlikely. Needs two manual runs of the same merchant at once with deliveries changing in between.
- **Fix:** None in code. Add "do not run the same merchant twice at once" to `docs/running.md`.
- **Verdict:** Leave as is.

## 5. Test Integrity Audit

Audited at `2dbc08a` plus the uncommitted `README.md` (no test file is uncommitted).

### Overall answer

**No test is gamed or vacuous. Of 119 tests, 91 are sound and 28 are weak. Several weaknesses are material.** I found no skips, no `xfail`, and no mock that replaces the code a test claims to check. The three patches (altered dbt project copy, shuffled order, injected release failure) take effect, as mutants show. The `m-1003` order count and revenue for 2026-10-01 (6, 1828.27) match my own computation from the raw CSVs. The weaknesses are structural: one expected value produced by the code under test (finding 17), blind spots for nulls and totals (findings 3, 14), and several guarantees no test touches (finding 18). Several tests were removed at your request (`docs/progress.md:126-130,183-187`); that is a coverage decision, not gaming.

| Group | Tests | Sound | Weak | Gamed or vacuous |
| --- | --- | --- | --- | --- |
| dbt data tests (all are Dagster asset checks) | 67 | 49 | 18 | 0 |
| pytest | 47 | 38 | 9 | 0 |
| Idempotency proofs | 5 | 4 | 1 | 0 |
| Total | 119 | 91 | 28 | 0 |

### Method (all in scratch copies)

- **dbt:** built an `m-1003` database, compiled all 67 tests, applied one targeted data mutation per test to a fresh copy and ran the compiled SQL. All 67 returned more rows than at baseline. This proves each predicate can match; it does not go through the dbt runner.
- **Wiring:** in a real run all 67 tests were evaluated as asset checks (40 on `load`, 27 in `views`): 62 `error` checks are blocking, 5 `warn` checks are not. None is unselected.
- **pytest and proofs:** changed the code in a copy of `HEAD` and ran the tests. The unmutated control gave 47 passed and 5/5 PASS.

"M" below means shown to fail by mutation, "R" means judged by reading.

### dbt tests

| Tests | n | Verdict | Evidence |
| --- | --- | --- | --- |
| `completeness_against_manifests` | 1 | Weak | M: fails on a lost row; passes when a whole delivery is lost in `load` (finding 17) |
| `expected_columns_present` | 1 | Sound | M |
| `order_lines_price_and_cost_known` (warn) | 1 | Sound | M |
| `stock_movements_unknown_sku_share` | 1 | Sound | M |
| Uniqueness on sources: four `*_unique_in_delivery` (`dbt_utils`) and `stock_movements_movement_id_unique_across_deliveries` | 5 | Sound | M |
| `exists_in_same_delivery`: `order_lines_have_order`, `order_lines_known_sku`, `stock_movements_known_sku`, `stock_movements_have_order` | 4 | Sound | M. No pytest seeds the two `have_order` checks |
| `not_null` on `merchant_id` and `delivery_id`, four sources | 8 | Sound, cannot fire in the pipeline | M. The loader sets both from folder names |
| `not_null` on `order_id` (orders, lines), `line_no`, `sku` (lines, articles, movements), `movement_id` | 7 | Sound | M |
| `order_lines_line_no_parses` | 1 | Sound | M. Blank is covered by `not_null` |
| Other `parses_as`: `order_date`, `updated_at`, `qty`, `unit_price_net`, `unit_cost_net`, `list_price_net`, `purchase_price_net`, `moved_at`, `qty_delta` | 9 | Weak | M for bad text; blank passes with no companion test (finding 3; M for `qty` and `unit_price_net`, R for the rest) |
| `orders_status_accepted`, `stock_movements_reason_accepted` | 2 | Weak | `not in` never matches null (finding 3; M for status, R for reason) |
| `revenue_and_margin_match_deliveries` | 1 | Weak | M: fails on a changed total; passes when money moves between days (finding 14) |
| `order_count_matches_deliveries`, `quantity_sold_matches_deliveries`, `stock_on_hand_matches_movements` | 3 | Sound | M. Expected side is read from sources. The `paid`/`shipped` rule is shared with the models, so they cannot challenge finding 2 |
| `lines_match_sale_movements` (warn) | 1 | Sound | M |
| `unknown_article_lines`, `unknown_article_share` | 2 | Weak | M: both read the model's own `is_known_article`; with every line forced to known, neither fires. The 1% block depends on that flag. Guarded elsewhere by pytest (M) and the independent warn `order_lines_known_sku` |
| `*_only_this_merchant` (three views) | 3 | Weak | M for a wrong label. R: the label and the expected value both come from the partition key via the folder path, so foreign rows inside a merchant's folder would pass |
| `unique` on the three view keys | 3 | Sound, cannot fire with current models | M. Guaranteed by `group by` |
| View `not_null`: three `merchant_id`, two `sku`, `is_known_article`, `order_count` | 7 | Sound, cannot fire with current models and upstream checks | M |
| View `not_null`: `order_date`, `qty_on_hand`, `quantity_sold`, both `net_revenue`, both `net_margin` | 7 | Sound | M |

All 67 pass on empty tables. That is normal for dbt tests, but nothing else guards "rows exist" in the pipeline (finding 8). The 18 checks marked "cannot fire" are redundant, not gamed.

### pytest

| Tests | n | Verdict | Evidence |
| --- | --- | --- | --- |
| `test_admission.py`: all tests, parametrized cases included | 12 | Sound | M: disabling the digest, merchant or duplicate check, rejecting the inconvenient deliveries, ordering by upload time, or staging rejected deliveries each fails the matching tests |
| `test_every_check_runs_and_nothing_is_blocked` | 3 | Weak | M: compares the run with `len(TESTS)` from the same manifest; deleting 22 dbt tests leaves all 47 pytest tests green |
| `test_seeded_defect_fails_with_keys_and_blocks_only_that_merchant` | 5 | Sound | M: non-blocking input checks fail all five. The "only that merchant" half runs `m-1001` separately, so it only detects leftover shared state |
| `test_the_unknown_article_is_the_only_warning`, `test_completeness_catches_a_row_lost_in_loading` | 2 | Sound | R; the underlying checks are M. The second covers a lost row only |
| `test_the_three_views_build_and_pass_every_check` | 3 | Weak | M: fails when a view check fails, but `VIEW_TESTS` comes from the same manifest, so "every check" cannot notice a deleted one |
| `test_cancelled_order_is_not_counted` | 1 | Weak | M: fails if cancelled orders are counted; passes with every resolved line doubled, because the expected side is read from `resolved_order_lines` |
| Unknown article kept, exceptions file lists it, logged as warning, only warnings, too many unknowns | 5 | Sound | M: forcing every article to known fails all five |
| `test_resent_order_is_counted_once` | 1 | Sound | M: fails with doubled lines |
| `test_rerun_leaves_the_exceptions_file_identical` | 1 | Weak | R: one data line, so ordering is never exercised |
| `test_altered_view_fails_the_run_with_keys` | 2 | Sound | R: each is itself a seeded mutation with a required failed check |
| `test_first_run_publishes_version_1` | 3 | Sound | R. Checks presence, row counts and digests against the same writer's manifest, not content |
| Manifest records rejections and gaps without paths; second run publishes nothing; same inputs give identical files | 3 | Sound | M: a path in a reason, always publishing, and a timestamp in the manifest each fail their test |
| `test_changed_inputs_publish_a_new_version_and_keep_the_old_one` | 1 | Sound | R |
| `test_exits_non_zero`, `test_overview_shows_the_failed_step_and_reason` | 2 | Sound | M |
| `test_other_merchants_finish[m-1003]` | 1 | Sound | M: fails when the command stops after a failure |
| `test_other_merchants_finish[m-1001]` | 1 | Weak | M: passes under the same mutant, since `m-1001` runs before the failing merchant |
| `test_output_ends_with_the_two_rejection_alerts` | 1 | Sound | R |

`tests/helpers.py` holds no tests. `run_every_merchant` compares delivery digests and can fail (R). `replace_in_first_row` does nothing silently if the text is absent; current callers expect a failure afterwards, so this cannot produce a false pass.

`if failed: raise` in `views.py:155` can be disabled with `test_views.py` still green. That is redundancy with the blocking asset checks, not a test defect; the line only matters for a model execution error, which no test exercises.

### Idempotency proofs

| Proof | Verdict | Evidence |
| --- | --- | --- |
| Second run changes nothing | Sound | M: always publishing fails it |
| Shuffled input and loading changes nothing | Sound | M: removing admission's `sorted()` fails it, and so does resolving orders by load order. It does not compare manifests (finding 5) |
| Removing a duplicate changes nothing | Sound | M: always publishing fails it |
| A failed merchant does not stop the others | Weak | M for "the failed merchant publishes nothing". "The others publish" cannot be affected: each merchant runs in its own process with its own instance. The real command is covered by `test_other_merchants_finish[m-1003]` |
| Half-written release is not visible | Sound | M: updating `LATEST` before writing fails it |

The proofs stay 5/5 PASS when `release_id` ignores rejections and gaps, and when `load` drops a delivery (findings 17, 18).

### Findings from the audit

#### 17. [High] The completeness check cannot see a delivery lost in `load`

- **Risk:** A release can omit a whole admitted delivery while claiming to include it.
- **Mechanism (reproduced):** `expected_row_counts` is written inside `load_delivery` (`load.py:57-60`), called by the same loop that loads the rows (`load.py:92-93`). A delivery the loop skips is missing from both sides. I changed the loop to `delivery_ids[:-1]`: all merchants published, all 67 checks raised nothing new, all 47 pytest tests passed, and a variant dropping the last delivery id passed 5/5 proofs. Net revenue fell from 13387.70 to 11094.40, 27001.27 to 24151.15 and 21531.31 to 19568.15, while `release_manifest.json` still listed all 10, 9 and 10 accepted deliveries under an unchanged `release_id`. Plan L168 requires "The loaded `delivery_id`s are exactly the admitted list". The reconciliation tests read the loaded tables, so they agree with the loss.
- **Blast radius:** Understated views for any merchant, with a green run and false lineage. This is an honest structural weakness, not gaming.
- **Likelihood (demo):** Unlikely. Needs a bug in `load`; the current loop is correct.
- **Fix:** Take expected counts from the admission result, independently of the load loop. Pass `admitted` to `load_merchant`, and remove the insert from `load_delivery`:
  ```python
  expected = [[d["delivery_id"], f["name"], f["rows"]]
              for d in admitted.accepted for f in d["files"] if f["name"] in REQUIRED_FILES]
  if expected:
      connection.executemany(f"INSERT INTO {schema}.expected_row_counts VALUES (?, ?, ?)", expected)
  ```
  Adjust `load_shuffled` in the proof to shuffle `admitted.accepted`.
- **Verdict:** Fix now. It is a required check (instructions L70-71) and the fix is a few lines. Not run.

#### 18. [Medium] Tests stay green with several guarantees removed

- **Risk:** A regression in required behaviour passes `uv run pytest`.
- **Mechanism (reproduced, one mutant each):**

  | Removed or broken | pytest | Proofs |
  | --- | --- | --- |
  | Latest order resolved by upload time instead of `updated_at` | 47 pass | not run |
  | `release_id` ignores rejections and missing sequences | 47 pass | 5/5 pass |
  | Row count check in admission | admission tests pass | not run |
  | CSV parse check; file list check | admission tests pass | not run |
  | Reason for a missing or invalid manifest | admission tests pass | not run |
  | Parquet verification before publishing | 47 pass | not run |
  | `LATEST` updated before the files are written | 47 pass | 2 fail (caught) |
  | Release pool; leftover `.tmp-*` cleanup | selected release tests pass | not run |

  The first matters most: the delivered data never has upload order conflicting with `sequence` (`docs/progress.md:23`), so "late deliveries handled" (instructions L142) is never exercised. The in-pipeline reconciliation resolves independently and should catch it on conflicting data (R).
- **Blast radius:** False confidence after a change; no wrong figure today.
- **Likelihood (demo):** Certain as a gap.
- **Fix:** Three small tests, nothing more (instructions L166-167 ask for no exhaustive coverage):
  1. Seed the late batch `m-1003/d-20261007T005300Z` with an older version (earlier `updated_at`, other status, with its lines) of an order from `d-20261006T235300Z`; assert the newer status wins.
  2. One parametrized admission case: wrong row count, unlisted file, missing manifest; assert the reason.
  3. In `test_release.py`, remove a rejected `m-1002` delivery and assert a new `release_id`.

  Leave Parquet verification, pool and cleanup untested; the proofs cover pointer ordering.
- **Verdict:** Fix now for the three tests.

#### 19. [Low] Some assertions are self-referential or cannot see what their name says

- **Risk:** A test name promises more than it checks.
- **Mechanism (reproduced):** (a) Check counts come from the manifest under test (`test_input_checks.py:54`, `test_views.py:30-34,87`). (b) `test_views.py:104-111` derives the expected revenue from the model. (c) `test_other_merchants_finish[m-1001]` (`test_run_pipeline.py:60-63`) runs before the failure. (d) The "others publish" half of the proof (`prove_idempotency.py:235-253`) is guaranteed by process separation.
- **Blast radius:** Deleted checks or an aggregation bug go unnoticed by those tests.
- **Likelihood (demo):** Certain as a property of the tests.
- **Fix:**
  ```python
  assert len(result.get_asset_check_evaluations()) == 40   # test_input_checks.py
  assert len(view_checks(result)) == 27                    # test_views.py
  assert query(pipeline, "m-1002",
      "SELECT net_revenue FROM daily_revenue WHERE order_date = '2026-10-05'") == [(Decimal("2637.29"),)]
  ```
  The counts change if finding 3 adds tests. 2637.29 is `paid` plus `shipped`, computed from the raw CSVs; recompute it if finding 2 is applied. Parametrize `test_other_merchants_finish` with `m-1003` only. Leave (d).
- **Verdict:** Fix now. A few lines.

## 6. Affected Files

| File | Findings |
| --- | --- |
| `ai-journey/` (empty) | 1 |
| `README.md` (uncommitted) | 1, 2, 4, 7, 10 |
| `docs/plan.md` | 1, 2, 3, 6, 9, 11 |
| `docs/running.md` | 16 |
| `AGENTS.md` | 13 |
| `dbt/models/daily_revenue.sql`, `article_performance.sql` | 2 |
| `dbt/models/sources.yml`, `views.yml` | 3, 11, 13 |
| `dbt/tests/views/*.sql` | 2, 14 |
| `dbt/tests/*.sql`, `dbt/tests/generic/*.sql` | 3, 11, 13 |
| `src/de_ecommerce_demo/utils.py` | 7, 15 |
| `src/de_ecommerce_demo/defs/release.py` | 6, 8, 16 |
| `src/de_ecommerce_demo/defs/admission.py` | 5, 12, 16 |
| `src/de_ecommerce_demo/defs/load.py` | 15, 17 |
| `scripts/prove_idempotency.py` | 5, 12, 17, 19 |
| `tests/test_admission.py`, `test_release.py`, `test_views.py` | 1, 2, 12, 18, 19 |
| `tests/test_input_checks.py`, `test_run_pipeline.py` | 19 |

## 7. Fix Summary

1. Fill `ai-journey/`, re-copy the triage example from a fresh run and add the triage reasoning and review.
2. Count every non-cancelled order, or justify the deviation with amounts in the README.
3. Add `not_null` tests for the status, date, quantity, price and reason columns.
4. Shorten the README to about a page and commit it.
5. Compare whole release folders in the proof and add one arrival-across-runs case.
6. Include the accepted deliveries and their manifests in `release_id`.
7. Decide on and implement the rule for a changed resend of an admitted batch.
8. Fail the release when no delivery was admitted.
9. Bring plan lines 114, 115, 139 and 141 in line with reality.
10. State which command the one-minute target applies to.
11. Optionally drop the price-history check and the tautological not-null tests.
12. Remove two overlapping release tests and the unused constant.
13. Note in `AGENTS.md` that the per-merchant database covers input-test joins.
14. Reconcile money per order date and per SKU.
15. Later: validate the delivery folder name at admission.
16. Document that one merchant should not run twice concurrently.
17. Write expected row counts from the admission result, not from the load loop.
18. Add tests for late-batch resolution, the other admission rejections and `release_id` covering rejections.
19. Use literal check counts and a literal cancelled-day revenue, and drop the `m-1001` case of `test_other_merchants_finish`.

## 8. Questions for Author

1. Was excluding `open` orders a deliberate decision? If so, what do you tell a merchant whose revenue is 18.6% below their non-cancelled orders while the stock already left?
2. Was `ai-journey/triage/` removed on purpose? Copies exist only in `temp/triage/` (ignored) and `stash@{0}`.
3. A batch arrives again with different files: should it be rejected at admission, or should it block the merchant?
4. Should a merchant with zero admitted deliveries ever publish?
5. Do you still accept blank non-ID values, given that a blank `status` removes an order with no signal at all?
6. Several tests were removed at your request. Are the late-batch resolution, row count and file list behaviours meant to stay without any test?
7. Is the completeness check expected to prove that every admitted delivery was loaded, as plan L168 says?
