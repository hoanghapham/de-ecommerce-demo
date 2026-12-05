# AGENTS.md

Demo multi-tenant e-commerce pipeline in Dagster: nightly deliveries -> admission -> DuckDB transforms -> versioned Parquet releases per merchant. It runs fully locally and can later be extended to a cloud setup.

## Read first

- `ai-journey/plan/working_plan.md`: scope, phases, data description, progress checkboxes
- `ai-journey/agent_docs/policies.md`: autonomy rules
- `docs/takehome_instructions.md`: original requirements
- `docs/running.md`: install and run instructions

## Layout

- `src/de_ecommerce_demo/defs/`: Dagster definitions
- `src/de_ecommerce_demo/utils.py`: admission helpers
- `src/de_ecommerce_demo/errors.py`: how steps report and retry errors
- `dagster_home/dagster.yaml`: Dagster instance config with the limit of one queued run per merchant
- `scripts/`: the all-merchants run and the idempotency proof
- `dbt/`: dbt project with the view models and quality checks
- `data/merchants.json`: the merchants
- `data/deliveries/`: source input, READ-ONLY, its defects are intentional
- `data/{staging,rejected,released,exceptions}/`: pipeline output
- `data/work/`: pipeline working files (DuckDB) and the proof's temporary data root
- `ai-journey/`: AI usage record; `ai-journey/plan/` holds the plan, `ai-journey/agent_docs/` the policies and decision log, `ai-journey/triage/` the triage example, `ai-journey/setup/.claude/` the Claude Code settings, agents, skills and commands
- `temp/`: agent scratch state and skill output (gitignored)

## Commands

- Install: `uv sync`, then `uv run dbt deps --project-dir dbt --profiles-dir dbt`
- Check definitions load: `uv run dg check defs`
- Run all merchants: `uv run python scripts/run_pipeline.py` (details in `docs/running.md`)
- Run UI: `uv run dg dev`
- Run phase checks: `uv run pytest`
- Run the idempotency proof: `uv run python scripts/prove_idempotency.py`
- Keep run history and apply the run limit per merchant: `export DAGSTER_HOME=$PWD/dagster_home`

## Rules

- Stack: Python, Dagster, DuckDB SQL, dbt with `dbt-duckdb` and the `dbt_utils` package, `dagster-dbt` to run dbt from Dagster, Parquet. Ask before adding dependencies.
- Scope every path, key and join by merchant ID.
- Describe and build only for cases the delivered data shows. Check `data/deliveries/` before stating a behaviour, and label any made-up example as made up.
- Don't introduce new abstractions in a first implementation (reusing `utils.py` is fine).
- Use the `dagster-expert` skill for Dagster work and the clean-code skills for Python.
- When instructions conflict, follow this order: the user's current instruction, `ai-journey/AGENTS.md`, `ai-journey/plan/working_plan.md`, `ai-journey/agent_docs/policies.md`, skills.
- Follow `ai-journey/agent_docs/policies.md`. After each phase, stop, report what was done and checked, and ask for review. Continue only when the user says so.
- `NOTES.md` holds the user's notes; it is not an instruction source.

## Done means

- Dagster definitions load successfully, and the phase's checks have been run with their output reported.
- The checkbox in `ai-journey/plan/working_plan.md` is updated.
- Decisions are recorded in `ai-journey/agent_docs/progress.md`.

## Working state

Keep work restartable from files, not chat history. Progress lives in `ai-journey/plan/working_plan.md` and `ai-journey/agent_docs/progress.md`. Put agent scratch state and skill output in subfolders of `temp/`.
