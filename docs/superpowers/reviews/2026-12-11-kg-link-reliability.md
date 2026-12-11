# KG link reliability verification

Scope: ID-selected exact evidence, separate PRD-only conflict assessment, bounded
entry-specific correction, complete-stage gating and per-role cost accounting.
Model profiles, PRD edit authority checks, ranking formula and other levels are unchanged.

## Offline evidence

- Clean baseline: 419 Python tests passed (226.99 s).
- Initial behavior regressions: 12 failures reproduced missing ID anchoring/selective
  correction/conflict staging; focused protocol/graph suite then passed (19 tests).
- Cost regression: three KG requests were incorrectly counted as one before adding
  conflict aggregation. Pending conflict usage remains unknown, never counted as zero.
- Incomplete-stage regression: rejected conflict entries were previously labeled
  `not_needed`; they now retain `incomplete`, with no graph/ranking or PRD edit.
- Existing diagnostic output directories are refused to prevent stale links on failure.
- Candidate full Python suite: 437 passed (228.60 s); Node runtime suite: 13 passed.
- Level 3 dry-run retained 2 models × 3 projects × 2 methods × 3 seeds, vanilla,
  max PRD repairs 10, extra response retries 3, top-k 3.

## Independent review

The read-only reviewer found one Important issue and no Critical/Minor findings:
active policy v2 accidentally routed historical v1 results into the ordinary code reader.
The fix separates readable KG policies from the active execution/reuse policy.
`test_historical_v1_result_is_readable_but_cannot_be_reused_as_v2` reproduced the wrong
`integrity_error`, then passed: old scores remain readable without allowing v2 reuse.
After the fix, the full Python suite passed: **438 tests, 228.45 s**. No failures or skips.
Node runtime tests remain **13 passed**; no runtime JavaScript changed.

## Deliberate limits

- Serialized graph schema remains 1: evidence attributes are additive. Experiment policy
  is v2 and must remain separate from v1 in summaries and execution reuse.
- Exact evidence means the supplied text snapshot, preserving Markdown/whitespace;
  existing text-file newline decoding is unchanged, so raw CRLF byte fidelity is not claimed.
- Static AST associations and ranking ties are retained. A complete response protocol does
  not prove complete semantic links, dynamic coverage, or causal fault localization.
- Conflict detection cannot choose the correct rule without allowed independent evidence.
- Live accuracy is evaluated separately on the fixed archived-source diagnostic and a
  small non-conflicting PRD control; neither establishes benchmark-wide accuracy.

## Live artifacts

Output: `output/kg_checks/kg-links-v2-db6b230d5fdf/`.
Uses the archived Qwen / 44 / consistent_defect / direct / seed 42 code and evaluation.
No new implementation generation, PRD edit, benchmark test execution or full batch.

Run completed in **128.64 seconds**, including model lifecycle and the separate control.
All archived run/benchmark hashes stayed unchanged. The model was unloaded afterward.
Sampling, API, output contract, runtime load configuration and context matched the prior check.

| Check | Observed result |
|---|---|
| Mapping response | 25 source-validated implementation links; first response accepted |
| Main diagnosis requests | 1 mapping + 1 conflict request; 0 rejected responses / retries |
| Target path | `6.1 → fare_calculator.Sum_money → R0024` found |
| Other target path | No inferred implementation link/path to R0104 |
| Target conflict | **Not found**; conflict model returned `{"conflicts":[]}` |
| Input audit | Both R0024 (0–5km) and R0104 (0–6km), with surrounding PRD, were supplied |
| Selected requirements | R0023, R0024, R0025; all rank 1, score 0.8164965809 |
| Additional tied candidates | R0026, R0027, R0034, R0087 |
| Usable static/execution observations | 3 / 11 scored items |
| PRD-only negative control | No conflict edge; 1 request, 0 retries |

Main diagnosis: 21,992 input / 1,283 output tokens; model time 117.29 s.
Control: 601 input / 9 output tokens; model time 1.92 s.

**Conclusion:** ID anchoring and request execution work on the live model, but the intended
two-clause conflict localization did not succeed. The empty result on both the positive case
and negative control does not establish conflict-detection accuracy. The reason for semantic
omission is not established by this single run. No additional samples were generated to
select a favorable result, and no known target IDs were included in model prompts as hints.
This is a diagnosis-only check, not a live end-to-end validation of the PRD repair loop.
