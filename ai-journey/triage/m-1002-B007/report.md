# m-1002-B007: triage report

## Summary

Delivery `d-20261007T234200Z` (merchant m-1002, batch `m-1002-B007`, sequence 7)
was rejected because the sha256 of `orders.csv` differs from its manifest.
The file differs from the content the manifest hashed by exactly two changes:

1. the header line ends in CRLF instead of LF (one extra byte);
2. order `m-1002-O00087` has status `PAID` instead of `paid`.

Undoing both on a scratch copy gives the manifest digest, and admission accepts
that copy. Undoing only one does not.

Effect: the whole delivery stays out (the manifest lists 16 orders, 28 order
lines, 12 articles, 27 stock movements), sequence 7 is reported missing, and the
m-1002 release is blocked. `data/released/` has no m-1002 folder. The B011
rejection in the same folder set blocks the release independently.

## Cause

**Proven:** `orders.csv` as delivered is not the file the manifest describes; the
difference is the two changes above. The rejection is correct behaviour.

**Unknown:** who made the changes, when and with what (sender's export, a hand
edit, transfer, or handling before the first commit). The hash also cannot show
intent. That the changed form came after the hashed one is likely, because the
hashed form follows the line-ending and status convention of the other files.
The take-home text names a digest mismatch as a deliberate defect, which
suggests the delivery was provided this way.

## Hypotheses

The user's opinion was "H1 and H2. Proceed from there". It put H1 and H2 first,
alone and together. The result rests on the digest match, not on the opinion. The
evidence supports the two **together**; neither explains the mismatch alone.

| Hypothesis | Result | Test and outcome |
|---|---|---|
| H1 header CRLF instead of LF | **confirmed** as one of two changes; rejected as sole cause | Undone alone: no match. Undone with H2: exact match (step 4) |
| H2 `PAID` instead of `paid` | **confirmed** as one of two changes; rejected as sole cause | Undone alone: no match. Undone with H1: exact match (step 4) |
| H3 another value or row differs | **rejected** | H1+H2 reproduce the manifest sha256, so no other byte differs. Whole-file CRLF and final-newline variants do not match |
| H4 manifest entry wrong, file as intended | **rejected** | The manifest digest is that of a real, parseable form of this file, two edits away. Which form the sender intended is not provable from a hash |
| H5 altered on our side | **rejected** since commit `7449204`; **open** before it | Committed blob equals the working file and hashes to the rejected digest; one commit touches the delivery; no archive in that commit (step 5) |
| H6 admission code wrong | **rejected** | `shasum` agrees with admission (step 2), the H1+H2 copy is accepted (step 4), 47 tests pass (step 8) |

**Conclusion: the rejection was caused by two changes that make `orders.csv`
differ from the content its manifest hashed: the header line ends in CRLF instead
of LF, and order `m-1002-O00087` has status `PAID` instead of `paid`.** Who made
the changes, and when, is unknown.

## Proposed fix

Nothing in the digest check should change. Do not make admission normalise line
endings or letter case: the check did its job, and the status test accepts lower
case values only.

### 1. Merchant: re-send B007 (needed)

- Who: m-1002 (Nordwind Outdoor), asked by us.
- Change: deliver batch `m-1002-B007`, sequence 7, again as a new delivery folder
  with an `orders.csv` that matches its manifest. Tell them the two differences
  above, and ask which step writes or touches `orders.csv` after hashing.
- The repaired scratch copy is evidence only. It is not sent into the pipeline,
  and `data/deliveries/` is not edited.
- Risk: a fresh export may carry other values than the hashed original. If its
  `orders.csv` digest is not `ae2279fe...0780bb`, review the differences.
- Confirm: admission accepts the new delivery and sequence 7 is no longer
  reported missing.

### 2. Us: a re-delivery alone will not unblock the release (decision needed)

In a **made-up** scenario (the repaired copy added as a new folder
`d-20261011T000000Z`, on scratch only), the new delivery is accepted and no
sequence is missing, but the old `d-20261007T234200Z` is still rejected and still
blocks (step 7). The release step blocks on any rejection that is
not a duplicate. This matches the plan as written, and
`data/deliveries/` is read-only, so there is no intended way found here to clear
it.

- Proposed change, for approval since it changes release behaviour
  (`docs/agent_docs/policies.md`): a rejected delivery stops blocking when a later
  admitted delivery of the same merchant has the same `batch_id` and `sequence`.
  Keep the old rejection in `data/rejected/` and in the release manifest, marked
  as superseded. Raise `PIPELINE_VERSION`. Update `plan.md` and `running.md`.
- Alternative: keep the code, and have an operator acknowledge named rejections
  through a reviewed list. This keeps a human decision but adds configuration.
- Risk: a wrong or partial re-send that passes admission would clear the block.
  A rejection without a usable manifest has no `batch_id` and must keep blocking.
- Regression test (temporary data root, made-up re-delivery): copy the m-1002
  deliveries without `d-20261010T024200Z`, add a copy of B007 with both changes
  undone as a later folder, run the pipeline, and assert that a release is
  published. It fails today at the release step and should pass after the change.
  Add the negative case: without the re-delivery the release stays blocked.
- Confirm: that test, `uv run pytest`, and the idempotency proof.

After both, m-1002 still publishes nothing until the B011 rejection is resolved
too. B011 was not triaged here.

## Evidence

Steps to reproduce. Run them in order from the repository root, in `bash` or
`zsh`, after:

```sh
C=ai-journey/triage/m-1002-B007
W=$C/work
export PYTHONDONTWRITEBYTECODE=1
```

1. **Compare the digests.** The two values for `orders.csv` differ.

   ```sh
   shasum -a 256 $C/data/orders.csv
   grep -n -B3 -A3 'orders.csv' $C/data/manifest.json
   ```

2. **Reproduce the admission decision on a copy.** B007 is rejected, and the last
   line reports a match with the collected `decision.json`.

   ```sh
   mkdir -p $W/deliveries && cp -R data/deliveries/m-1002 $W/deliveries/
   uv run python $W/reproduce.py $W $C/data/decision.json
   ```

3. **Profile the files.** Look for CRLF line endings and unusual status values.

   ```sh
   uv run python $W/look.py
   head -c 130 $C/data/orders.csv | xxd
   ```

4. **Test H1 and H2.** Only the copy with both changes undone matches the
   manifest and passes admission.

   ```sh
   uv run python $W/variants.py
   ```

5. **Check the history of the file (H5).** The working file and the first
   committed version have the same blob ID.

   ```sh
   F=data/deliveries/m-1002/d-20261007T234200Z/orders.csv
   git log --all --format=%h -- $F
   git rev-parse 7449204:$F
   git hash-object $F
   ```

6. **Compare with the other deliveries.** Shows whether later deliveries list the
   B007 orders again.

   ```sh
   uv run python $W/neighbours.py
   ```

7. **Try a re-delivery (made-up scenario, needs step 4).** The new delivery is
   accepted, but the old rejection still blocks the release.

   ```sh
   uv run python $W/redelivery.py
   ```

8. **Run the tests (H6).** All pass.

   ```sh
   env -u DAGSTER_HOME uv run pytest -p no:cacheprovider
   ```

9. **Find the release block.** Shows the rule in the code and the failing run's
   log line.

   ```sh
   grep -n -A2 'if admitted.rejected' src/de_ecommerce_demo/defs/release.py
   grep 'step=release blocked' $C/data/run_51f62cc8.err | grep 'merchant=m-1002'
   ```

10. **Confirm the source data is unchanged.** `diff` prints nothing.

    ```sh
    find data/deliveries -type f ! -name .DS_Store -print0 | sort -z | xargs -0 shasum -a 256 | diff $W/deliveries_before.sha256 -
    ```
