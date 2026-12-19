# Routing and brief template

## Which model for which job

| Job | Model |
|---|---|
| grep / find files / list usages | haiku |
| read files and summarize | haiku |
| rename, mechanical edit with an exact spec | haiku |
| run tests / build, return only failures | haiku |
| write code to a clear spec, one file | sonnet |
| debug, design, security, anything ambiguous | main model |

## Batch brief (many small jobs, one Haiku agent)

```
Goal: apply the same change to each item below.
Items (one per line):
  <path> - <what to change>
  <path> - <what to change>
You may change: only the files listed.
Done when: <command> passes / each file contains <x>.
Stop after ~25 tool calls; same error 3x -> STATUS: BLOCKED.
Report (max 150 words, no code):
  STATUS: DONE | FAILED | BLOCKED
  PER ITEM: <path>: ok | failed (<error first line>)
```

## Parallel wave

One message, several Agent calls. Rules:
- Jobs touch different files. Two agents never write the same file.
- Max 3 agents at once on Pro.
- Each brief self-contained. No agent sees the conversation.

## Why the numbers matter

- Start cost is measured per user (`usage.py` -> `subagent start cost`). It depends on how many
  MCP servers, skills and CLAUDE.md files load into every agent. A heavy setup makes batching
  worth more.
- Open question: GitHub issue anthropics/claude-code#52502 reports Haiku subagent work being
  attributed to the Opus quota. If true, model routing saves less than the token numbers suggest.
  Check `/usage` in Claude Code to confirm on your account.
