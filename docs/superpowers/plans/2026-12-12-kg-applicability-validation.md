# KG applicability-first decisions and new-case validation

Scope: user requested conflict/abstention rule improvements and new-case diagnostics.
Do not run the actual project-44 PRD-edit/regeneration experiment in this task.

## Change

- Derive a conflict only after establishing the same subject/property and an overlapping applicability situation.
- Different responsibilities or disjoint conditions can legitimately prescribe different values.
- Allow `not_applicable` for a skipped value comparison; retain all raw judgments.
- Keep inconsistent extracted numeric evidence unknown, including an overlapping interval denied under identical condition descriptions.
- Do not infer unit conversions or let numeric overlap override different categorical conditions.
- Preserve uncertain judgments as observations, not graph edges.
- Policy `kg-prd-repair-v5`; pair protocol `structured-pair-review-v4`. Historical v1–v4 results remain readable, not reusable under v5.
- Preserve all generation, evaluation, model resource/sampling, grounding, and repair-budget settings.

## Tests and fixed validation

1. Reproduce the applicability failures with new unit tests, then verify the implementation and full repository tests.
2. Before model calls freeze 23 new cases: 9 actual PRD pairs, 6 synthetic applicability controls, and 8 requirement/code pairs from archived generated code.
3. Ground manual labels in the displayed clauses/code. They are evaluation judgments, not an independently annotated benchmark.
4. Run each model once per case, seed 42; at most 3 additional format-only requests. No retries for a valid but wrong or uncertain judgment.
5. Measure labeled conflict-pair retrieval separately from conditional semantic accuracy. Obtain full-PRD code-link proposals with production inputs/chunking, expand neighbors, and measure labeled mapping coverage separately.
6. No expected labels, defect logs, hidden original PRD, assertions, expected outputs, or test failures enter model inputs. Static test traces and saved evaluation outcomes are inspected outside semantic prompts.
7. Preserve prompts, responses, request accounting, settings, source hashes and cleanup records. Check archived code/test inputs match saved evaluations. Neither benchmark inputs nor archives are mutated.

Frozen manifest: `output/kg_checks/kg-applicability-v5-20261212/manifest.json`.
Initial SHA-256: `7ec56341f11737cb0ee6febf1922332f7bd5543a6a62702c49f493d2ea141355`.

## Predeclared gate for suggesting a small project-44 pilot

This is a conservative engineering gate, not a statistical guarantee. Per model:

- At least 12/15 conflict judgments match the manual labels, with no false conflict on a clear negative and no confident non-conflict on a true conflict.
- At least 7/8 mapping judgments match, with no false positive link.
- Conflict candidate retrieval covers at least 5/6 labeled real positive pairs; mapping candidate retrieval covers at least 4/5 labeled positive pairs.
- Integrity checks and repository tests pass.

Abstention on an uncertain-unit control is correct; abstention on a decidable case is a miss. Conditional accuracy does not hide candidate-retrieval misses. A passing gate would justify only a bounded pilot (44, consistent defect, direct, one seed, one PRD repair), not a whole benchmark or a claim of validated diagnosis/correction efficacy.

## Follow-up guard identified during the fixed validation

Two gpt-oss answers described both applicability conditions identically ("always applies" or "none") but declared no overlap. The numeric-only consistency guard did not catch these answers. Two additional failing unit examples reproduce this without benchmark-specific values; an explicit different-condition control passes.

Complete the original frozen run before changing production code. Then extend the defensive consistency check to identical non-numeric condition descriptions, retaining the known-disjoint numeric exception. Preserve original results, prompt text, manual labels and readiness thresholds. Reapply only the deterministic parser to saved answers, with zero new model calls. This follow-up is regression validation on observed examples, not an additional independent semantic validation. Record the final policy separately as v6 and keep v5 results readable.
