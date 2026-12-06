# Workflow

## Who did what

| Work | Me | Agent |
|---|---|---|
| Plan | First draft, every decision | Critique, plan edits |
| Implementation | Review after each phase, code-level questions, some edits of my own | Code, tests, checks, progress log |
| Review | Chose the focus, decided what to act on | Adversarial and code quality reviews |
| Research | Chose the questions | Web search, dated notes with sources |
| Git | Reviewed; committed myself or asked for specific commits | Proposed commit plans; committed only when asked |

## Sessions

| When | Session | Output |
|---|---|---|
| 3 Dec | Agent instructions | `AGENTS.md`, review agent, plan refinements |
| 3-4 Dec | Plan coverage review | Gap list, instruction discrepancies |
| 4-5 Dec | Pipeline implementation (one long session) | Admission, load, checks, views, release, proofs |
| 5 Dec 11:56-13:56 | README draft | `README.md` |
| 5 Dec 12:01-12:17 | Code quality review | [Review report](reviews/20261205_1230-clean-code-whole-project.md) |
| 5 Dec 14:08-15:33 | Release notes and triage design | `/triage-issue` |
| 5 Dec 17:45-18:42 | Scaling to thousands of merchants | Research notes, README section |
| 5 Dec 19:20-20:33 | Further adversarial and code quality reviews | |
| 5 Dec evening | README check and this folder | |
| 5 Dec 21:33-22:48 | Adversarial review, my verdicts, fixes and commits ([the loop](closed-loop.md#a-second-loop-review-verdicts-fixes-5-dec)) | [Review report](reviews/20261205_2133-feat-pipeline-devil-review-2.md) |
| 5 Dec 23:45 to 6 Dec 00:01 | Triage of a rejected delivery | [Triage report](triage/reports/main.md) |

Session times are first to last message, so they include idle time.

## What ran in parallel

On 5 Dec the implementation session stayed open while the README, review, triage and scaling sessions ran beside it. Reviews ran in their own sessions, and the adversarial reviewer in a subagent, so they judged the repository and not the implementer's explanations. Within sessions, web reading went to subagents.

## What I kept for myself, and why

- **Scope and interpretation of the instructions.** The agent tended to add more than was asked.
- **Accepting each phase.** Passing tests show the code does what the plan says, not that the plan is right.
- **Trade-offs a merchant would feel**, such as blocking a release or keeping an unexplained order line.
- **Removing things.** Tests, proofs and logic were cut on my call.
