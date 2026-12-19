---
name: lean
description: Use when the user wants Claude Code to burn fewer usage-limit tokens (Pro plan), finish big tasks faster with parallel Haiku subagents, or asks "should I delegate this", "use haiku for this", "run agents in parallel", "why did I hit my limit", "my subagents cost too much", "/lean". Decides whether delegating pays off, batches small jobs into ONE Haiku agent, runs independent big jobs in a parallel wave, and measures real token spend from the user's own transcripts.
---

# lean - delegate only when it pays, and measure it

Subagents save **context**, not tokens. Every agent re-pays a start cost and every request counts
against the same plan limit. Delegation only saves usage when the work moves to a **cheaper model**
and the job is **bigger than the start cost**. This skill makes that decision with numbers.

## Step 1 - Measure (once per session, 1 command)

```bash
python3 <skill-dir>/scripts/usage.py --since 7 --audit
```

Read three numbers from the output:
- `subagent start cost` (median tokens) = **S**. This is what one agent costs before it does any work.
- `subagent share` = how much of the spend already goes to subagents.
- `audit:` lines. `CLAUDE_CODE_SUBAGENT_MODEL` set = it overrides per-agent `model:`. An agent file
  without `model:` inherits the main (expensive) model. Fix these first, they are free savings.

Also read the main-vs-subagent split. If subagents are a small share of the spend, delegation is
not your biggest lever: the main-model choice and session length are. Say so, do not oversell.

No transcripts yet -> skip, use S = 50000 as a guess (real setups with MCP servers and skills
measure tens of thousands of tokens per agent) and say it is a guess.

## Step 2 - Decide per job (use S)

Estimate the job size J in tokens (files to read + output to write).

| Job | Do |
|---|---|
| J < S, or 1-2 tool calls | Do it yourself. An agent costs more than the job. |
| Many small jobs of the same kind (rename in 8 files, summarize 6 files) | ONE Haiku agent, one list of jobs. Pays S once, not N times. |
| Independent jobs, user wants speed, no shared files | Parallel wave of k agents, `model: "haiku"`, **max 3 at once**. Price: about (k-1) x S extra tokens vs one batched agent, in return for about k times less waiting. State this trade to the user, do not do it silently. |
| Needs judgment, design, debugging, security | Stay on the main model. Never hand to Haiku. |
| Jobs depend on each other's output | Sequential, one agent after another, or do yourself. |

Default is cheapest: one batched agent. Go parallel only when speed matters more than (k-1) x S tokens.
Never one agent per tiny job.

## Step 3 - Brief (minimal context)

Per agent, only: goal (1 sentence), files it may read/change (paths), the exact lines it needs
(paste, do not say "read the repo"), done-when check, report <= 150 words. Template:
`<skill-dir>/references/routing.md`. Delete every line the agent could do the job without.

Always set the model explicitly on the Agent call (`model: "haiku"`). If the audit showed
`CLAUDE_CODE_SUBAGENT_MODEL`, tell the user: it wins over per-agent frontmatter.

## Step 4 - Verify, then re-measure

- Check each report against its done-when. A failed Haiku job: retry once with the error in the brief,
  then do it yourself. Do not loop.
- After a big delegated task, run Step 1 again and give the user the before/after numbers.

## Hard rules

- No agent per tiny job. Batch.
- No more than 3 parallel agents on Pro. Fan-out of 5+ burns the 5-hour limit fast.
- No subagent on the main/expensive model for mechanical work.
- No "Haiku will figure out the project": paste the slice, not the repo.
- Never claim a % of the plan limit. The script gives tokens and a price-ratio proxy
  (Haiku=1, Sonnet=3, Opus=5, adjustable with `--weights`). Say "proxy" every time.
- Don't call it saved until Step 4 shows lower numbers.

## Report format

```
Delegated: <n jobs> in <k agents> (<model>), parallel: <yes/no>
Skipped delegation: <jobs done directly, because J < S>
Measured: start cost <S> tokens; subagent share <before> -> <after>
Not verified: <what, e.g. real plan-limit effect, #52502 attribution bug>
```
