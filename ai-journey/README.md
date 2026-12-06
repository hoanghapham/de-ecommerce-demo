# AI journey

How AI tools were used to build this pipeline, and how their output was checked. Times are local (UTC+7), December 2026.

## Contents

| File | What it holds |
|---|---|
| [AGENTS.md](AGENTS.md) | The instruction file given to the agents |
| [plan/](plan/) | The first draft and the final plan |
| [agent_docs/](agent_docs/) | Autonomy policy and decision log |
| [setup/](setup/) | The Claude Code folder and saved memory rules |
| [triage/](triage/reports/main.md) | An agent's triage of a rejected delivery: my prompt, its hypotheses, my opinion, its report and my review of its conclusion |
| [prompts.md](prompts.md) | Key prompts and what each one changed |
| [workflow.md](workflow.md) | How the work was split between me and the agents |
| [closed-loop.md](closed-loop.md) | What agents had to pass before my review, with logged loops |
| [catch.md](catch.md) | A case where the agent was overconfident, and the setup change |
| [reviews/](reviews/) | Code reviews written by agents |

## Toolchain

| Tool | Used for |
|---|---|
| Claude Code (VS Code extension) | Planning, implementation, review, research, documentation |
| Claude Sonnet 5.5 | All main sessions, and the `devils-architect` review agent |
| Claude Haiku 5.5 | Web page reading subagents |
| `dagster-expert`, `using-dbt-for-analytics-engineering`, `python-clean-code` skills | Dagster, dbt and Python work |
| `/devil-review` command and `devils-architect` agent | Adversarial review of plan, code and tests |
| `/clean-code-review` skill | Maintainability review |
| `write-research-output` skill | Saving research as dated notes |
| Web search and web fetch | Checking library behaviour and practices against sources |

## Setup

The Claude Code folder is in [setup/.claude/](setup/.claude/). During the work it was `.claude/` at the repository root. The two user-level skills are copies placed beside the project skills.

### Instruction files

| File | Role |
|---|---|
| [AGENTS.md](AGENTS.md) | Entry point: layout, commands, rules, definition of done, precedence |
| [ai-journey/plan/working_plan.md](plan/working_plan.md) | Scope, phases, "Done when" criteria |
| [ai-journey/agent_docs/policies.md](agent_docs/policies.md) | When to proceed, when to ask, when to stop |
| [ai-journey/agent_docs/progress.md](agent_docs/progress.md) | Decision log, so work restarts from files and not from chat history |

They changed during the work; the commit history shows how.

### Skills, agents and commands

| Item | Location |
|---|---|
| `devils-architect` review agent | [setup/.claude/agents/](setup/.claude/agents/devils-architect.md) |
| `/devil-review` | [setup/.claude/skills/devil-review/](setup/.claude/skills/devil-review/SKILL.md) |
| `/triage-issue` | [setup/.claude/commands/](setup/.claude/commands/triage-issue.md) |
| `dagster-expert`, `using-dbt-for-analytics-engineering`, `running-dbt-commands` | [setup/.claude/skills/](setup/.claude/skills/) |
| `python-clean-code` and the `clean-*` and `boy-scout` skills | [setup/.claude/skills/](setup/.claude/skills/) |
| `/clean-code-review` (user level) | [setup/.claude/skills/clean-code-review/](setup/.claude/skills/clean-code-review/SKILL.md) |
| `write-research-output` (user level) | [setup/.claude/skills/write-research-output/](setup/.claude/skills/write-research-output/SKILL.md) |

Invoked in the session transcripts: `dagster-expert`, `using-dbt-for-analytics-engineering`, `python-clean-code`, `boy-scout`, `write-research-output`, `/devil-review`, `/clean-code-review` and `/triage-issue`. The transcripts show no invocation of the other skills.

Examples naming unrelated projects were replaced with neutral ones in the two user-level copies.

### Memory

Rules Claude Code saved during the work:

- [claims-grounded-in-data](setup/memory/claims-grounded-in-data.md), saved after the [catch](catch.md)
- [no-safeguards-for-unlikely-cases](setup/memory/no-safeguards-for-unlikely-cases.md)

### Permissions and hooks

- [setup/.claude/settings.json](setup/.claude/settings.json) denies edits under `data/deliveries/`, and reads of `.env`, `.venv` and caches. The edit rule does not cover writes made through shell commands.
- No Claude Code hooks.
- [.pre-commit-config.yaml](../.pre-commit-config.yaml) holds git hooks (file checks, ruff). It excludes `data/` so no hook can rewrite a delivery.

### MCP servers

None configured for the project. The only MCP call in the session transcripts is one `getDiagnostics` call to the server built into the VS Code extension.

### Loading the setup in Claude Code

Claude Code loads neither [AGENTS.md](AGENTS.md) nor `ai-journey/setup/.claude/` from these places at startup by itself. During the work they were at the repository root.

1. **Instructions.** Add a `CLAUDE.md` at the repository root with this line:

   ```markdown
   @ai-journey/AGENTS.md
   ```

2. **Skills, agents, commands and settings.** Start Claude Code from the repository root with:

   ```sh
   claude --add-dir ai-journey/setup --settings ai-journey/setup/.claude/settings.json
   ```

   In a running session, `/add-dir ai-journey/setup` loads the skills, agents and commands. Neither form of `--add-dir` loads the permission rules, hence `--settings`. Without it, nothing denies edits under `data/deliveries/`. Use `/memory`, `/skills`, `/agents` and `/permissions` to confirm what loaded.

This is based on the Claude Code documentation on [memory](https://code.claude.com/docs/en/memory) and [permissions](https://code.claude.com/docs/en/permissions) and has not been tried here.

## The plan

| Stage | Where |
|---|---|
| First draft, written by me (3 Dec) | [plan/first_draft.md](plan/first_draft.md), copied from commit `7449204` (only trailing whitespace removed and the data link repointed) |
| Final plan the agent implemented | [plan/working_plan.md](plan/working_plan.md) |
| Decisions and deviations per phase | [agent_docs/progress.md](agent_docs/progress.md) |

## How it was made

1. I wrote the first draft.
2. Agents reviewed it against the take-home instructions and against the other agent instruction files.
3. I accepted, rejected or changed the points one by one, and the agent edited the plan.
4. One session implemented it phase by phase, stopping for my review after each phase.


## Judgment

### Where AI helped

- Critiquing the plan against the instructions before any code existed. It found missing deliverables, a missing completeness check and an unstated duplicate rule.
- Implementing phase by phase against written "Done when" criteria.
- Adversarial review in a separate context. It reported that `open` orders were left out of revenue while all tests were green.
- The [second adversarial review](reviews/20261205_2133-feat-pipeline-devil-review-2.md) showed, by altering the load step in a scratch copy, that a skipped delivery passes the completeness check. I set that finding aside ([verdicts](closed-loop.md#a-second-loop-review-verdicts-fixes-5-dec)).
- Answering "where is this in the code?" and "is this in the data?" with evidence I could check.

### Where it was wrong or unhelpful

- It supported a design with example values that were not in the data, and wrote README claims about cases that never occur ([catch.md](catch.md)).
- It followed a wrong rule from the plan (only `paid` and `shipped` orders count) into the code and the expected test values.
- It built more than the instructions ask for, for example extra idempotency proofs and tests of unlikely failures.
- It called publishing a merchant with rejected deliveries acceptable. I did not accept that.

### Where I overrode it

- A rejected delivery now blocks the merchant's release.
- Typed columns at load instead of loading everything as text. I accepted that extra decimals would be rounded without an error.
- Removed silver models, extra proofs, unlikely-case tests and version-reuse logic.
- Flattened the admission logic into one function.
