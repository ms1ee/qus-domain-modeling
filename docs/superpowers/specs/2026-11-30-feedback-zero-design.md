# Feedback level 0

The user approved a no-test-feedback condition and explicitly retained retries for empty/format responses, followed by a push to the current branch and a tmux batch launch.

- `--feedback-level 0` always uses an effective repair budget of 0, even if a valid positive `--max-repairs` is supplied. Invalid option values still fail before model work.
- Keep the existing `--max-response-retries` setting (default 3): at most four code responses may be requested until the first accepted response. Evaluate that response once and stop, whether its tests pass or fail.
- Empty/format responses are not evaluated. Exhausting their retry allowance records `response_retry_limit` and unknown scores, then proceeds to the next independent trial. Other response and infrastructure errors retain the existing policies.
- Do not send test scores, item outcomes, test errors or scored repair history at level 0. Output-format feedback remains available for the allowed retries. Preserve all researcher-facing evidence and usage accounting.
- `modeling` generates its domain model once before the code attempts. Model reloads, seed schedules, sampling/resource settings, project order and levels 1–3 remain unchanged.
- Store level 0 and the effective zero repair budget consistently in the dry-run plan, manifest, generation config, per-trial state and summaries. Keep existing terminal statuses: `passed`, or `repair_limit` when an evaluated candidate fails with a zero repair allowance.

## Approach

Reuse the existing zero-repair controller and bounded response retry loop, with shared budget normalization at the batch and generation entrypoints. A second generation controller would duplicate evaluation and accounting rules. Disabling response retries would conflict with the user's explicit request.

Work in the requested current feature branch because the previous batch is complete and the checkout is clean. No dependency changes or model calls are needed for implementation tests.
