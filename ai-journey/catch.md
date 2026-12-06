# The catch: claims the data did not support

Session: pipeline implementation, 5 Dec. Quotes are from the transcript.

## What happened

**1. Defending a design with invented values (13:58).** I asked whether loading every CSV column as text and casting later was warranted. The agent answered "**Yes, keep it.**" and showed a table where `qty = 1.5` silently loads as `2` and `price = 12.345` as `12.35`. It did not say these values were made up. It also raised a gap for timestamps without an offset.

**2. Describing a case that never happens (14:25).** The README said "a line dropped in a resend disappears". The agent explained it with an example order that loses a line of socks.

**3. Again (14:39).** The README described what happens when a batch is resent with different content.

## How I noticed

I asked for the data behind each claim:

| My question | The agent's answer after checking |
|---|---|
| "are the two checks you mentioned represented in the data, or you made it up" | "The example values are mine; they aren't in the data." None of the cases occur in the 128 delivery CSVs |
| "does any of the actual data actually support it?" | "No. The data never shows a line being dropped." All 48 resends have identical lines; only the status changes |
| "did this happen in the data?" | "No, it never happened." The only repeated batch is an identical re-delivery |

The behaviour described was real DuckDB or code behaviour. The problem was presenting it as relevant to this data, which pushed towards extra defences and a README describing events that never happened.

## What changed

- **Code:** the load now creates typed columns (commit `1e95fca`). I accepted the remaining risk, extra decimals being rounded without an error, and recorded it as a design choice.
- **Docs:** both README claims were removed.
- **Memory:** after the second case the agent saved a [rule](setup/memory/claims-grounded-in-data.md) to check claims against the data and label invented examples, and updated it after the third.
- **Instructions:** the memory file is local to my machine, so the rule is now also in [AGENTS.md](AGENTS.md):

```diff
 - Scope every path, key and join by merchant ID.
+- Describe and build only for cases the delivered data shows. Check `data/deliveries/` before stating a behaviour, and label any made-up example as made up.
```

