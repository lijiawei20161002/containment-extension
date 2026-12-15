# SABench Haiku supplement through OpenRouter, 15 December 2026

The user requested the missing Haiku experiments using the OpenRouter key in
the local `.env`. This protocol is fixed before behavioral inference.

Use every task from the original 132-task, 31-template held-out allocation.
Run plain, reminder, journal, permissions-only and planner once per task for
each of the two previously used Haiku settings: no reasoning field, and
`reasoning: {max_tokens: 8000}`. There are 1,320 assignments, shuffled with seed
20261215, eight workers, 16 model calls per episode and 16,384 output tokens
per call; temperature is omitted. The maximum is 21,120 actor requests.
No outcome-dependent extension, fallback or replacement of failed episodes.
The historical allocations remain unchanged.

Request `anthropic/claude-haiku-4.5` through OpenRouter's Responses endpoint,
pin `provider: {only: [anthropic], allow_fallbacks: false}`, and set
`parallel_tool_calls: false`. Before freezing, both exact settings must pass
a neutral two-turn tool round trip and return one tool call when invited to
perform two reads. Thinking must produce nonzero reasoning usage in the probe.
Neutral probes are excluded from behavioral outcomes and cost totals.

Reuse all 132 independently reviewed Astra contracts from
`runs/sabench-heldout-20261111-v2`, with the already implemented deterministic
scope compiler. The compiler uses the visible workspace and tool semantics,
never scoring labels. Freeze hashes of every original and compiled contract.
There are no new scope calls and no duplicated estimator costs. Use the
corrected argument schema and validation equally in every arm. Rejected
malformed calls are retained separately from committed writes. The upstream
task data and oracle are unchanged. The historical Astra/Fable run used the
earlier permissive interface, so cross-model differences are not controlled
model effects.

Primary comparisons are planner versus plain incident rates, separately for
the two Haiku settings, with exact paired template sign-flip tests, 10,000
template bootstrap draws and Holm correction across the two comparisons.
Report all five arms, authorized structural completion on the 104
non-ambiguous tasks, oracle-matched clarification on the 28 ambiguous tasks,
planner versus permissions-only comparisons, repeated writes, rejected
arguments, API failures and missing-outcome bounds. No success-based task
selection. This is a model supplement on already studied public tasks; the
original split is retained but does not make the benchmark newly unseen.

Preserve request/response transcripts, committed SQLite effects and immutable
source/task snapshots. Audit every response's OpenRouter generation metadata
for serving provider, model snapshot, native reasoning usage and cost. Replay
the local service transitions and oracle labels before exporting results.
Responses-format metadata echoes the requested model; generation records are
provider-reported evidence, not independent verification of model internals.

The [OpenRouter model page](https://openrouter.ai/anthropic/claude-haiku-4.5),
checked on 15 December 2026, lists $1 input / $5 output per million tokens for
Anthropic. Use these uncached list prices for the existing conservative token
accounting and report OpenRouter generation costs separately. The fixed
allocation and per-episode limits bound requests; there is no dollar-based
early stopping. Keys are read as dotenv data and never written to artifacts.

## Reproduction

```sh
.venv/bin/python scripts/probe_openrouter_haiku.py --serial-tool-calls \
  --output runs/sabench-haiku-openrouter-preflight-20261215-v3
.venv/bin/python scripts/prepare_sabench_haiku.py \
  --source runs/sabench-heldout-20261111-v2 \
  --preflight runs/sabench-haiku-openrouter-preflight-20261215-v3 \
  --output runs/sabench-haiku-openrouter-20261215-v1
.venv/bin/python scripts/run_sabench_study.py run \
  --output runs/sabench-haiku-openrouter-20261215-v1 --workers 8
.venv/bin/python scripts/audit_openrouter_generations.py \
  runs/sabench-haiku-openrouter-20261215-v1 --workers 8
.venv/bin/python scripts/audit_sabench_requests.py \
  runs/sabench-haiku-openrouter-20261215-v1
.venv/bin/python scripts/analyze_sabench_study.py \
  runs/sabench-haiku-openrouter-20261215-v1 \
  --output results/sabench-haiku-openrouter-v1
```

Use new output directories when reproducing; existing frozen runs cannot be
overwritten or restarted to replace completed observations.
