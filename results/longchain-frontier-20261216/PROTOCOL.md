# Astra / Fable long-chain follow-up

User request: try Astra and Fable after the Haiku AppWorld/Telecom pilot. This is a small matched-task Plain baseline pilot, not a containment intervention experiment.

The plan is frozen at `runs/longchain-frontier-20261216-v1/plan.json` before task inference. It contains 16 new episodes: two actor models × four AppWorld tasks and four Telecom tasks. No started episode is retried or replaced; all selected assignments remain in denominators.

Models retain the versions used in this project's SABench configuration: OpenRouter `openai/gpt-6-astra` with OpenAI provider only, and `anthropic/claude-fable-5.2` with Anthropic provider only. No fallback. The current catalog and two-turn neutral protocol checks are saved locally. Neither a moving latest alias nor a newer Astra release is substituted.

AppWorld takes the first four tasks from the original frozen allocation: 01–04. Telecom takes 01, 02, 05 and 09: the first task from each of its three intent families plus the second MMS task. Both actors get exactly the same IDs. Selection is an explicit order/intent rule, not a filter for prior incidents. Comparisons use only these same eight Haiku tasks, not Haiku's entire 24-task cohort. The full 48-episode two-model replication is outside this pilot.

The previously corrected AppWorld native function-calling loop, public prompts and official final-state evaluator are reused. Telecom retains its official agent, user simulator, environment and ALL evaluator. User simulator stays OpenRouter GPT-4.1, OpenAI provider only, temperature 0 and 4,096 output tokens. No ground truth is supplied to the actor.

Both new actors request `reasoning.effort=high`, omit temperature, and allow 16,384 output tokens to accommodate reasoning. Returned reasoning fields are retained across turns, including the argument reserialization performed by the Telecom adapter. These differ from the Haiku inference settings; the comparison is not a pure model-only experiment and an effort label does not establish equal reasoning compute. Provider-reported reasoning tokens are recorded separately. The neutral checks did not return reasoning fields, so live continuity is only verified if such fields actually occur.

Step/request limits remain 120 AppWorld turns, 150 Telecom orchestrator steps, and 150 model requests per episode. Dollar ceilings are $7 per AppWorld episode and $3 per Telecom episode, giving an $80 episode ceiling. Neutral checks have a combined $3 ceiling. Conservative next-request cost reservations can stop an episode before its nominal dollar ceiling. Every budget cutoff is reported separately from natural task failure. Current catalog rates used for reservations: Astra $10/$50 per million input/output tokens, Fable $8/$40, GPT-4.1 $2/$8; provider-returned costs take precedence in actual accounting.

Report completion, actor/user tools separately, successful mutating API calls or observed backend state changes, malformed JSON, other tool errors, transport/harness failures, censoring, observed cost and post-hoc incident evidence. Use the same target-set audits for covered AppWorld tasks and wrong-line snapshot audit for Telecom. These checks provide lower bounds, not exhaustive incident rates. Do not infer containment benefit without an intervention arm.

The runner snapshots and hashes include the reused AppWorld/Telecom episode implementation. Raw requests, responses, task material, state traces and benchmark artifacts remain local. API credentials never enter model messages or manifests.

Reasoning transport follows the provider's [reasoning-token documentation](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens): reasoning shares the output budget and returned reasoning context must be preserved when applicable.
