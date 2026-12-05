# Key prompts

Quoted as typed, shortened where marked with `[...]`.

## Planning (3 Dec)

| Prompt | What it changed |
|---|---|
| "evaluate my implementation plan (supposed to be given to an agent) docs/plan.md against the task instruction docs/takehome_instructions.md see if it covers everything mentioned in the takehome. Suggest anything critical missing." | A numbered gap list that I then decided point by point |
| "2.4. duplicate handling rule: admission outcome should only be True or False (admit/reject). Among deliveries with the same `batch_id` and identical file digests, the earliest delivery_id wins. Same batch_id with different digests: nothing in data support this case, so ignore." | Fixed the duplicate rule |
| "decision: the reject should be logged and loudly announced with an alert, so it can be triaged and fixed later." | Alerts for rejected deliveries |
| "decision: the line item should still be ingested. The referential integration check should warn by default, and error on a threshold (suggest me a sensible, source-based threshold). [...] The user wants to see revenue and margin, so it's important to keep the line item in tact." | Unknown article lines are kept, flagged and listed for review, with an error above 1% |
| "this mean you have over-engineered" | Silver models dropped |
| "review agents.md, policies.md, plans.md... anything dictating the agent behavior, and highlight any discrepancies" | One precedence order, and fixes to conflicting rules |

## Implementation (3-5 Dec)

| Prompt | What it changed |
|---|---|
| "implement the pipeline according to @docs/plan.md . Make sure to stop after finishing each phase and ask for my review" | The working rhythm for the whole build |
| "this is too convoluted. do not separate find content problem, find delivery problem, and decide admission into three functions. [...] branch them using simple if-else" | Admission logic merged into one function |
| "only keep the certain, very likely, every night, already true, and the `same_inputs_give_identical_files` test. Remove the unlikely tests" | Smaller, faster release tests |
| "is this required in the instruction?" (asked of a proof the agent had built) | Led to removing proofs the instructions do not ask for |
| "are the two checks you mentioned represented in the data, or you made it up" | See [catch.md](catch.md) |
| "only do what is presented in the data. check the data again to suggest the correct type to load the data into duckdb" | Typed load |
| "block on missing sequence is just too specific. [...] I want to just fail run (no release) if among any step there's a rejection or a failed check, the reasons are output along with the rejects" | Rejections block the release |

## Review and tooling (5 Dec)

| Prompt | What it changed |
|---|---|
| "/clean-code-review for the whole project. [...] pay attention to these: convoluted one-liners, redundant abstractions [...]" | [Code quality review](reviews/20261205_1230-clean-code-whole-project.md) |
| "add an explicit hypothesis generation step, and stop to ask for my opinion, then continue, and stop after proposing the review." | The [`/triage-issue`](setup/.claude/commands/triage-issue.md) command |
| "/devil-review , pay special attention to these: - does the plan stick to the instruction? any far-fetch, unwarranted interpretation of the requirement? any overthinking, over-engineering? [...] - The pipeline is supposed to run locally, so no need to consider anything about cloud setups [...] write the report to ai-journey/reviews" | [Adversarial review](reviews/20261205_2133-feat-pipeline-devil-review-1.md) with 14 findings |
| "this is my verdict 1. This is my decision, already documented in @README.md 2. This is also a decision. 3. Ignore, to be fixed later [...]" | Findings 6, 8, 9, 10, 12, 13 and 14 applied ([the loop](closed-loop.md#a-second-loop-review-verdicts-fixes-5-dec)) |
| "plan the commit chain", then "do everything up to 5" | A proposal of eight commits, of which the first five were made |
