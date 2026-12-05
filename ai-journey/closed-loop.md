# The closed loop

## The gate before my review

From [AGENTS.md](AGENTS.md), the [plan](plan/working_plan.md) and the [policies](agent_docs/policies.md):

1. Dagster definitions load (`uv run dg check defs`).
2. The phase's "Done when" criteria are run, mostly as `uv run pytest`, and their output reported. They include expected values on the delivered data, with the rule: "If a result differs, report it; do not change the expected value to match".
3. The plan checkbox and the progress log are updated.
4. Stop, report what was done and checked, and wait.

Checks inside the pipeline add to this: input checks and view reconciliations run as blocking dbt tests, and `scripts/prove_idempotency.py` covers order independence and failure isolation.

## What the agent was not allowed to do on its own

| Not allowed | Enforced by |
|---|---|
| Start the next phase | Instruction |
| Add a dependency (`pytest` and `pydantic` were asked for) | Instruction |
| Change schemas, alerts, retries or public commands | Instruction |
| Commit or push | Tool default and my practice |
| Edit `data/deliveries/` | Permission rule for edit tools; shell writes are not blocked |

## One loop: the transformation phase, 4 Dec

Condensed from the session transcript. I gave no input between the first prompt and the final report.

| Time | Step |
|---|---|
| 12:52 | Me: "I have committed, proceed with phase 3" |
| 12:56 | Agent writes the view models, the Dagster step and `tests/test_views.py`, then runs the tests and `dg check defs` |
| 12:57 | `6 failed, 4 passed`; definitions load |
| 12:57 | Agent reruns one failing test and filters the log: `merchant=m-1003 step=views failed: Resource In Use Error: connection has an unfinished result from execute()` |
| 12:57 | Fix in `views.py`: `fetchone()` replaced by `fetchall()`. It also tightens two assertions in its new tests, one of which compared a value with itself |
| 12:57-12:59 | Full test run, a real `dg launch` for `m-1003`, a query of the built views against the expected values, pre-commit hooks |
| 12:59 | `34 passed` |
| 13:00 | Agent updates checkboxes and the progress log, then reports what was built and checked and that nothing is committed |
| 13:02 | Me: "accept all" |

## Where the loop was not enough

The same green gate passed revenue figures that left out `open` orders. The rule came from my first draft ("latest status is either paid or shipped"), went into the plan's expected values, and the tests confirmed it. The instructions exclude only cancelled orders. A gate built from the plan cannot find an error in the plan. That needs a reviewer who reads the original requirement.

The [first adversarial review](reviews/20261205_1218-feat-pipeline-devil-review-1.md) did that, in a separate session with a `devils-architect` subagent, while the implementation session stayed open.

| Time, 5 Dec | Step |
|---|---|
| 12:01 | Me: `/devil-review`, asking whether the plan and the solution stick to the instructions, what is over-engineered, and to ignore cloud setups |
| 12:19 | Report with 16 findings. Finding 2: `open` orders are missing from revenue, 38 orders and 10,503.59 net revenue over the three merchants |
| 12:53 | Me: "is any tests (both dbt tests and python tests) gamed (as in, always pass because of the way it's constructed)?" |
| 13:46 | The audit, added to the report: of 119 tests and proofs, none gamed, 91 sound, 28 weak. Finding 17: with the load step altered to skip a delivery, the completeness check still passes |
| 14:31-14:33 | In the implementation session, me: "is this correct according to the instruction?", then "count the orders that are not cancelled, but explicitly include the status" |
| 14:38 | The tests pass with the new expected values: `47 passed` |
| 17:06 | Committed as `0e05e79` |

## A second loop: review, verdicts, fixes, 5 Dec

A [new adversarial review](reviews/20261205_2133-feat-pipeline-devil-review-1.md) in the evening asked the same questions of the changed branch, again with a `devils-architect` subagent. Its finding 4 is the completeness gap that the first review reported as finding 17.

| Time | Step |
|---|---|
| 21:33 | Me: `/devil-review`, asking whether the plan and the solution stick to the instructions, what is over-engineered, and to ignore cloud setups |
| 21:34-21:53 | The reviewer runs the pipeline, the proof and the tests on a scratch copy, and alters the load step there to test the completeness check. 14 findings; no code changed |
| 22:05 | Me: a verdict on each finding |
| 22:06-22:10 | Agent fixes findings 9, 10, 12 and 13, then runs `dg check defs` and the tests: `51 passed`. It records the changes in the progress log |
| 22:16-22:20 | Agent applies findings 6 and 14 and writes the triage review for finding 8. Definitions load, `51 passed`, all 5 proofs pass. Nothing committed |
| 22:43-22:45 | Me: "plan the commit chain", then "do everything up to 5". The agent commits those five |

| # | Finding, shortened | My verdict, as typed | Outcome |
|---|---|---|---|
| 1 | A rejected delivery blocks the merchant's release for good | "This is my decision, already documented in @README.md" | Kept |
| 2 | Deliverables are not committed | "This is also a decision." | Kept |
| 3 | AI journey links lead to placeholders | "Ignore, to be fixed later" | Deferred |
| 4 | Completeness check passes when load skips a delivery | "ignore" | Not changed |
| 5 | Proof and test suite take over a minute | "ignore" | Not changed |
| 6 | Checks beyond the instruction and the data | "ok" | Checks removed |
| 7 | README is far over half a page | "ignore" | Not changed |
| 8 | Triage example has no recorded review of the fix | "Fix" | Review written from my answers. A later triage run replaced that case; [its review](triage/reports/main.md#review) is in the new report |
| 9 | Dead or ineffective code | "fix" | Fixed |
| 10 | Some dbt joins are not scoped by merchant ID | "fix" | Fixed |
| 11 | A second unknown line would block `m-1003` | "ignore" | Not changed |
| 12 | No uniqueness test on the resolved lines | "fix" | Test added |
| 13 | The proof never compares release files | "fix" | Fixed |
| 14 | `release_id` does not cover everything in the release manifest | "ok" | Claim in the plan corrected |
