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

Planned output: `output/kg_checks/kg-links-v2-db6b230d5fdf/`.
Uses the archived Qwen / 44 / consistent_defect / direct / seed 42 code and evaluation.
No new implementation generation, PRD edit, benchmark test execution or full batch.
