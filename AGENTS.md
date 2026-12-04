# AGENTS.md

Demo multi-tenant e-commerce pipeline in Dagster: nightly deliveries -> admission -> DuckDB transforms -> versioned Parquet releases per merchant. It runs fully locally and can later be extended to a cloud setup.

## Read first

- `docs/plan.md`: scope, phases, data description, progress checkboxes
- `docs/docs_agent/policies.md`: autonomy rules
- `docs/takehome_instructions.md`: original requirements

## Layout

- `src/de_ecommerce_demo/defs/`: Dagster definitions
- `src/de_ecommerce_demo/utils.py`: admission helpers
- `src/de_ecommerce_demo/queries/`: view SQL (stubs for now)
- `data/deliveries/`: source input, READ-ONLY, its defects are intentional
- `data/{staging,rejected,released}/`: pipeline output

## Commands

- Install: `uv sync`
- Check definitions load: `uv run dg check defs`
- Run UI: `uv run dg dev`
- Run phase checks: `uv run pytest`

## Rules

- Stack: Python, Dagster, DuckDB SQL, dbt with `dbt-duckdb`, Parquet. Ask before adding dependencies.
- Scope every path, key and join by merchant ID.
- Don't introduce new abstractions in a first implementation
- Use the `dagster-expert` skill for Dagster work and the clean-code skills for Python.
- Use dbt skill to write dbt models, tests and configs
- Stop for approval after each phase

## Done means

- Dagster definitions load successfully, and the phase's checks have been run with their output reported.
- The checkbox in `docs/plan.md` is updated.
- Decisions are recorded in `docs/progress.md`.

## Working state

Keep work restartable from files, not chat history. Progress lives in `docs/plan.md` and `docs/progress.md`. Use `temp/runtime/` only for scratch state (gitignored).
