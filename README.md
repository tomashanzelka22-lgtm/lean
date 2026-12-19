# lean

A Claude Code skill that makes your usage limit last longer and big tasks finish faster, by
delegating to Haiku subagents **only when it pays off** and **measuring** the result.

## The problem

- Subagents save *context*, not tokens. Each agent re-pays a start cost, and every request counts
  against the same plan limit ([source](https://youcanbuildthings.com/articles/claude-code-subagents-token-usage/)).
- Fan-out burns Pro limits fast: [anthropics/claude-code#55051](https://github.com/anthropics/claude-code/issues/55051)
  reports ~50% of a limit in ~30 s with a multi-subagent prompt.
- `CLAUDE_CODE_SUBAGENT_MODEL` can silently override per-agent `model:` routing
  ([source](https://openclawdc.com/blog/do-claude-code-subagents-burn-your-limit/)).
- [#52502](https://github.com/anthropics/claude-code/issues/52502) reports Haiku subagent work being
  counted as Opus. Not verified here.

Other delegation skills ([haiku-delegate](https://github.com/acus9345/haiku-delegate),
[parallel-work](https://github.com/DannyKuk/parallel-work)) route work to cheaper models. `lean` adds
the missing part: a script that measures your real start cost and spend, and a rule that uses it.

## What it does

1. `scripts/usage.py` reads your own `~/.claude/projects` transcripts: tokens per model,
   main vs subagent, **start cost per subagent**, what-if "all subagents on Haiku", env/agent audit.
2. The skill decides per job: do it yourself (smaller than the start cost), batch many small jobs into
   **one** Haiku agent, or a parallel wave (max 3) for big independent jobs.
3. Minimal briefs, then re-measure and report before/after.

## Demo (illustrative fixtures in `examples/transcripts/`)

The fixtures are **invented numbers** shaped like real transcripts, so the script's math is checkable.
They are not a measurement of real savings. Same 5 small jobs: `naive` = 5 Sonnet subagents,
`lean` = 1 Haiku agent that gets all 5 jobs. Output pasted verbatim:

```
$ python3 skills/lean/scripts/usage.py --root examples/transcripts/naive --since 0
units = price-ratio proxy (Haiku=1), NOT your plan limit

kind      model    calls   in+cache_w   cache_read     output      units
main      opus         3        33506        62000       2100     292905
subagent  sonnet      10        79020        75000       2750     360060

total units          : 652965
subagent share       : 55% (5 agents)
subagent start cost  : median 15002 tokens, max 15002 (first call, before any work)
if subagents = Haiku : 120020 units -> save 240040

top sessions:
  s1  652965 units (subagents 360060, 5 agents)

$ python3 skills/lean/scripts/usage.py --root examples/transcripts/lean --since 0
units = price-ratio proxy (Haiku=1), NOT your plan limit

kind      model    calls   in+cache_w   cache_read     output      units
main      opus         3        33506        62000       2100     292905
subagent  haiku        5        18510        66000       2150      40485

total units          : 333390
subagent share       : 12% (1 agents)
subagent start cost  : median 15002 tokens, max 15002 (first call, before any work)
if subagents = Haiku : 40485 units -> save 0

top sessions:
  s1  333390 units (subagents 40485, 1 agents)
```

Only the subagent part changes: 360,060 -> 40,485 proxy units. The main Opus session (292,905) is
the same in both runs. On real data the main session is usually most of the spend, so check the
`subagent share` line first: if it is small, delegation is not your biggest lever.

## Honest limits

- **Units are a price-ratio proxy** (Haiku=1, Sonnet=3, Opus=5; change with `--weights`). Anthropic does
  not publish how plan limits convert from tokens, so this never reports a % of your limit.
- Reads the current transcript format (`message.usage`, `subagents/*.jsonl`). A format change makes
  the script report unreadable lines, not wrong numbers.
- Not tested: install from GitHub inside Claude Code; effect on a real Pro 5-hour window.

## Install

```bash
/plugin marketplace add tomashanzelka22-lgtm/lean
/plugin install lean@lean
```

Then `/lean:lean`, or just ask "should I delegate this?". Pure Python 3.9+ stdlib, no dependencies.

## License

MIT
