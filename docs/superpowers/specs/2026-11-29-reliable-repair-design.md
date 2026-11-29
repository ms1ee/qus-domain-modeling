# Reliable repair and accounting

The user selected patch rejection, failure categorization, request/change/evaluation
accounting, partial token accounting, rollback to the best scored revision, and
excluding empty/format responses from the repair budget. Run the existing batch
in tmux with `./run_lmstudio.sh --feedback-level 1` after verification.

Keep models, sampling, seeds 42/43/44, context, per-trial reload, benchmark inputs,
feedback-level definitions and frozen domain models unchanged. No syntax rejection
or test-detail hints at feedback level 1. Do not change historical experiment data.

Implementation choices: keep chronological `rounds/NNN` as request attempts and
add `budget_round` for initial generation (0) / charged repairs (1..10).
Empty and format-error responses retry the same budget step, with three additional
requests per step by default (`--max-response-retries 3`, range 0..10).
Exhaustion ends that trial as `response_retry_limit` and continues the batch.
Incomplete/protocol responses continue to consume the existing repair budget.
All model calls, including rejected replies and domain modeling, remain accounted.

Keep every candidate source and its real evaluation. If its score is strictly
lower than the best measured score, restore the verified best source snapshot and
reuse its matching validation for the next prompt. Ties retain the new candidate.
Expose candidate vs active state and rollback events in history at every level;
never expose additional test details in level 1/2. Final source, result, source
hash and validation reference must agree. Best snapshot corruption is fatal.

Failure counts use scored-item granularity with a single primary category per
failed item, while original per-case logs remain available. No grading changes.
Keep exact token totals null if any request is unknown; additionally report known
subtotal, missing-request count and completeness. Never convert unknown to zero.

Alternatives: silent patch application is rejected because it changes model code;
unlimited format retries are rejected because they make the experiment unbounded;
always restoring on ties is rejected because it prevents exploring equal-score
implementations. These bounded choices are implementer defaults stated to the user.
