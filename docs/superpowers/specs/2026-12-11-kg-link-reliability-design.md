# KG link reliability

Approved scope: apply the improvement proposal following the failed Qwen / project 44 /
consistent PRD / direct / seed 42 diagnostic. Retain model profiles and PRD edit grounding.

- The model selects supplied requirement, code-symbol and optional domain-span IDs. The
  runner attaches exact text, original coordinates and hashes. Relations remain inferred,
  never proof of semantic correctness. Do not fuzzy-match or normalize evidence text.
- Separate implementation mapping from a PRD-only cross-section conflict assessment.
  Require a concise evidence statement and `conflict`, `not_conflict`, or `uncertain` verdict.
  Only conflicts become graph edges. No code, test bodies/outcomes, expected values,
  defect labels or known diagnostic target pairs are provided to the conflict model.
- Validate each response entry independently. Preserve valid entries provisionally and
  request corrections only for invalid indices, with field-specific errors and the previous
  entry. Reject unknown IDs, wrong chunks, duplicate/foreign correction indices and extra
  fields. Empty or omitted corrections cannot erase unresolved entries.
- Each stage/chunk keeps the existing initial request plus `max_response_retries` bound.
  On exhaustion, retain incomplete diagnostic artifacts and produce no usable graph/ranking.
  No new model sampling, no hidden retries, no silent partial graph.
- Conflict calls and mapping calls both count toward KG cost; retain separate stage totals.
  Use `kg-prd-repair-v2` so v1 and v2 experiments are not silently reused or averaged together.
  Serialized graph schema stays compatible: new evidence attributes are additive.
- Preserve Level 0/1/2/4, all PRD edit authority checks, code-generation conditions, the
  ranking formula and tie policy. Report unresolved static mappings and ties explicitly.
- Validate offline, then run only the preselected archived-source diagnostic and a
  non-conflicting PRD-only control. No full experiment, PRD repair, code regeneration,
  benchmark/source edits or remote push in this task.

Success: exact runner-attached evidence survives Markdown/whitespace; corrections are
bounded and selective; conflict assessments are outcome-blind and separately recorded;
partial failures cannot reach diagnosis; all request costs persist. Live semantic findings
are reported honestly, including missing target relations, ties and partial static coverage.
