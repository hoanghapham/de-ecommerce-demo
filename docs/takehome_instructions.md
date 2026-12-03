# Take-Home Task: Senior / Staff Data Engineer

## Background

We are building a data platform that turns nightly deliveries from many merchants'
systems into business views those merchants can trust: revenue, margin, stock. The
deliveries are imperfect, as real deliveries are. Some arrive twice, some arrive late,
one arrives damaged, and one claims to belong to somebody else. The platform's promise
is simple to state and hard to keep: nothing lost, nothing counted twice, no
half-finished state ever visible, and no merchant ever sees another merchant's data.

This task is a scaled-down version of that nightly path. Everything runs
**locally**. You do **not** need a cloud account or any cloud credentials.

## What we provide

The [`data/`](./data) folder holds three merchants and ten nights of deliveries each,
about 30 deliveries in total:

- `merchants.json`: the three merchants.
- `deliveries/<merchant_id>/<delivery_id>/`: one folder per delivery, named by its
  upload time. Each holds a `manifest.json` (merchant, batch id, sequence, and the
  `sha256` and row count of every file) and four CSV files:

  | File | Content | Shape |
  | --- | --- | --- |
  | `orders.csv` | New orders of the day, plus earlier orders whose status changed | Same `order_id` can appear in several deliveries; the newest `updated_at` is the current state |
  | `order_lines.csv` | The lines of every order in `orders.csv` | Resent in full whenever the order is resent |
  | `articles.csv` | Full snapshot of the merchant's articles | Prices can change between deliveries |
  | `stock_movements.csv` | Append-only stock movements of the day | Sales, cancellations, goods receipts |

Some deliveries are deliberately defective, and a few are merely inconvenient: a
byte-identical re-delivery, a batch uploaded after a later one, a file whose digest
does not match its manifest, a manifest that claims a different merchant than its
folder, an order line that references an article nobody knows. The manifest and the
data tell you everything you need to detect them. Finding and handling them is part
of the task.

## What to build

An **idempotent, multi-tenant pipeline** from the raw deliveries to per-merchant
business views.

**Required**

1. **Admission.** Decide per delivery whether it enters the platform. Check every file
   against its manifest and the manifest against its folder. A delivery that fails is
   kept aside with a reason and contributes nothing downstream. A duplicate of an
   accepted batch changes nothing.

2. **Transformation.** For each merchant, build three views from the accepted
   deliveries:
   - `daily_revenue`: per day, number of orders, net revenue and net margin. Latest
     order state wins; cancelled orders do not count.
   - `article_performance`: per article, quantity sold, net revenue and net margin.
   - `stock_on_hand`: per article, the stock position resulting from all accepted
     movements.

   The views of one merchant must never contain rows of another, and the result must
   not depend on the order in which deliveries arrived.

3. **Versioned releases.** A pipeline run produces a complete, versioned release per
   merchant (a folder, a schema, a set of Parquet files, your call). A consumer
   always reads one complete version and never a half-written one.

4. **Proof of idempotency.** Running the pipeline twice over the same deliveries, in
   any order, yields identical releases. Show this with a test or a script, and show
   that a failure in one merchant's run does not touch another merchant's release.

5. **Quality checks** that run as part of the pipeline: at least completeness against
   the manifests, no duplicate orders or lines, referential integrity between lines,
   orders and articles, and a reconciliation that the sum of the views matches the
   accepted inputs. Checks fail loudly, with the merchant and the reason.

**Bonus (pick one, not both)**

- **Orchestrate it.** Run the pipeline under Dagster (or a comparable orchestrator)
  with one partition per merchant, retries, and a run overview that shows which
  merchant failed at which step and why.
- **Make it incremental.** Process only deliveries not seen before, and prove that the
  incremental result equals a full rebuild.

**Bonus: show us how you work with agents**

This one is independent of the choice above and can be done on its own. We want to
see how you work agentically, not only that you used an assistant. Add to your
`ai-journey/` folder:

- **Your setup.** The instruction files you gave your agents (`CLAUDE.md`, `AGENTS.md`
  or equivalent), custom commands, skills, hooks and MCP servers, as they were used.
- **The workflow.** How you split the work between yourself and one or more agents:
  which agent did what, what ran in parallel, what you kept for yourself and why.
- **The closed loop.** How an agent verified its own work before you looked at it:
  which quality checks, reconciliations or test runs it executed, what gate it had to
  pass, and what it was not allowed to do on its own. A short log or transcript of one
  such loop is ideal.
- **One catch.** A concrete case where an agent was wrong or overconfident, how you
  noticed, and what you changed in your setup so it would not happen again. 

If you want to go further: give an agent one rejected delivery or one failing quality
check and let it triage the cause and propose the fix, with its reasoning and your
review visible.

## Technical requirements

- **Python 3.12+** and **SQL**. **DuckDB** as the engine. **dbt** (with `dbt-duckdb`)
  is welcome but not required; plain SQL files run from Python are fine. Say why you
  chose what you chose.
- Everything runs locally with one or two commands and finishes in well under a
  minute on a laptop.

## Deliverables

- The source code in your repository.
- A short **README** (about half a page) with your key decisions and trade-offs: how you
  model the layers from raw delivery to view, how you resolve resent orders and
  late deliveries, how a release becomes visible atomically, how tenant isolation is
  enforced in your layout, and **what would change for thousands of merchants** (cost,
  scheduling, blast radius, storage layout).
- Instructions to run the pipeline, the idempotency proof and the quality checks
  locally.
- A short **reflection** (2 to 3 sentences or bullet points each):
  - **The unknown article**: what you did with the order line nobody can explain, and
    why that was the right call for a merchant looking at their margin.
  - **Operations**: what a morning check of this pipeline would look like, and which
    three alerts you would set up first.
- An **`ai-journey/` folder** documenting how you used AI: the plan you worked from,
  your key prompts, the tools/models/skills/MCP servers you used, and where you
  overrode the output. See **AI journey** at the end of this document.
  This is required and weighs significantly in the evaluation.

## Time box

Scope this to roughly **2 to 4 hours**. Going over is optional and not expected. If
you run short, deliver admission, the three views and the idempotency proof well, and
note what you would do next rather than rushing the bonus.

## What we evaluate

The focus is data correctness and pipeline judgment, not feature scope. We look at:

- **Correctness under imperfect input.** Are rejected deliveries kept out, duplicates
  harmless, late deliveries handled, and resent orders resolved to their latest state?
- **Idempotency and atomic releases.** Same input, same output, in any order; no
  reader ever sees a half-finished release.
- **Isolation.** Is per-merchant separation built into the layout and the run, not
  filtered in at the end?
- **Modelling.** Are the layers from raw to view deliberate, small and testable? Is
  the SQL readable?
- **Quality checks.** Do they catch the defects in the data, and do they fail with a
  message an operator can act on?
- **Judgment.** Your README and reflection: the trade-offs you name and how you
  justify them. For a Staff candidate we pay particular attention to the "thousands
  of merchants" section.
- **AI journey.** How deliberately you directed AI tools and checked their output,
  as shown in your `ai-journey/` folder.
- **Agentic work, if you did that bonus.** Whether the loop was actually closed: an
  agent that ran the checks and had to pass a gate, a human who reviewed with judgment,
  and a setup that learned from the catch.

## What you do NOT need to do

- No real cloud, no object storage. The local filesystem is the storage.
- No serving API or dashboard. The release files are the product.
- No ingestion from a real source system. The deliveries are already there.
- No exhaustive test coverage. The idempotency proof and the quality checks are the
  tests that matter.
- No performance work beyond "finishes quickly on a laptop".

## AI journey (required)

We work with AI tools every day and we want to see how you do too. Alongside your
solution, add an `ai-journey/` folder. It weighs significantly in the evaluation, on
par with the code itself.

Include:

- **The plan.** Any plan file, task breakdown, or agent plan you worked from. If your
  tool produced one, share it as-is.
- **The prompts.** The key prompts or instructions you gave, enough for us to follow
  your thinking. A raw transcript is fine; a curated `prompts.md` is better.
- **The toolchain.** A list of the AI tools, models, skills, and MCP servers you
  used, and what each was for.
- **Your judgment.** A few sentences on where AI helped, where it was wrong or
  unhelpful, and where you overrode it.

There is no "right" amount of AI. A candidate who leaned on it heavily and one who
barely touched it can both score well. What we evaluate is the judgment visible in
how you directed it and checked its output.

## Submitting

1. Create your own Git repository (GitHub, GitLab or similar) and copy this task
   folder, including `data/`, into it.
2. Solve the task in that repository. Commit as you go; your commit history is useful
   signal for us.
3. Share the repository link with your contact. A public repository is fine. If you
   prefer a private one, ask your contact which reviewer accounts to invite.

No Git hosting account? Send a zip of your solution to your contact instead. A zip
loses your commit history, so prefer a repository if you can.

Please do not publish your solution anywhere other candidates could find it under the
task's name, and do not open a pull request against any JTL repository.

If anything is unclear, ask your contact early. A good clarifying question is a
positive signal, not a negative one.
