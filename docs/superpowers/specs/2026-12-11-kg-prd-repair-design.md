# Feedback Level 3: KG-guided PRD repair design

Date: 2026-12-11. Status: **implemented; offline regression verified**.

Repository baseline: `feat/lmstudio-kg`, `b1cb52e5bf2f0d7196cb79ddb5236e76e25fb936`.

## Objective and agreed choices

Implement the PPT's upstream repair direction: failed tests identify candidate requirements through a provenance graph; repair supported PRD statements; regenerate code from the revised PRD. Level 3 is **Level 2's test-information boundary plus KG-guided PRD repair**, not ordinary code repair with extra graph text.

The user's choices are:

- Use the current experiment model for semantic links and PRD repair. No additional frontier model or API.
- Generate one representative code sample per PRD version. No auxiliary diagnostic samples and no best-of-N code sampling.
- Repair missing or defective requirements only when allowed evidence supports the change.
- Keep independent trials separate: model × project × method × seed.

The implementation defaults below carry forward the existing repair policy where possible. No live model effectiveness claim follows from the offline implementation tests.

| Setting | Level 3 design |
| --- | --- |
| Repair budget | Initial generation + up to `--max-repairs 10` PRD repairs; allowed range 0–30 |
| Representative | First response satisfying the existing code-file contract for each PRD version, regardless of its test score |
| Response retries | Keep `--max-response-retries 3`; rejected empty/format responses are not extra evaluated samples |
| Completion | All current scored unit-test items pass, budget exhausted, or a documented normal stop below |
| PRD candidates | Top 3 ranked items, plus explicitly linked conflict partners; record ties and cutoff |
| Lower score | Restore the best complete PRD/domain/code bundle; retain rejected candidate evidence |
| Equal score | Retain the new complete bundle, as the current code-repair policy retains equal scores |
| Domain model | `modeling`: regenerate once for each new PRD version; keep fixed during code-format retries |
| Model resources | Preserve current profiles, sampling settings, per-trial seed, reload policy and API retry settings |
| Other feedback levels | Preserve Levels 0, 1, 2 and 4 and default Level 1 |

Three independent repetitions still mean seeds 42, 43 and 44 by default. They do not supply three diagnostic samples to a single KG. Within one trial, all roles use its same model and seed, with separately constructed, stateless requests. Reloading remains between independent trials, not between each PRD edit.

## End-to-end behavior

1. Snapshot the selected PRD, interface and provided input files; assign requirement IDs and record hashes.
2. Generate the initial representative code. `modeling` first generates its domain model. Run the existing immutable unit tests.
3. If all items pass or repair budget is zero, finish without diagnostic model calls.
4. Build the graph for the active PRD/code version. Join test outcomes, calculate suspicion scores and select candidate PRD items.
5. Give the PRD editor the Level 2 projection, selected graph paths, allowed evidence and this trial's PRD-repair history.
6. Validate proposed edits and their citations, including a separate semantic support check by the same model. Unsupported or uncertain additions are not applied.
7. For an accepted changed PRD, create a fresh generation workspace containing only the original provided files. Regenerate the domain model if applicable, then one representative code sample. Do not pass the previous code, graph diagnosis, test results or repair history to these generation requests.
8. Evaluate the candidate with the same tests. Promote it on equal/higher score; on lower score restore the complete best bundle. Repeat from step 3 if budget remains.

The PRD editor can see diagnostic code excerpts and the current domain model. Their contents are not authoritative sources for changing requirements. Code/domain generation receives the resulting PRD and its ordinary generation inputs, not the editor's conversation.

Level 3 and Level 2 differ in both feedback and repair target. Their comparison estimates the effect of this overall PRD-repair strategy, not the isolated causal effect of adding a KG. A future no-KG PRD-repair baseline would be needed for that narrower claim.

## Evidence boundary

| Material | Permitted use |
| --- | --- |
| Initially selected PRD | Root evidence, including its contradictions; never assume the entire document is correct |
| Current revised PRD | Working input, with citations traceable back to allowed root evidence |
| Fixed interface | Root evidence for API names, signatures and other expressly specified behavior |
| Provided input data | Root evidence for facts actually encoded there; cite exact spans/JSON pointers |
| Generated code/domain model | Diagnostic artifacts only; cannot justify a new requirement value |
| Scored item IDs and pass/fail | Level 2 diagnostic feedback |
| Test AST | Runner-only extraction of production calls; never send test bodies, assertions, arguments or expected values to a model |
| Original vanilla PRD of a defect trial, injection/edit logs, reference implementation | Forbidden to all KG/editor/verifier/generation model inputs |
| Raw pytest output, tracebacks and detailed failure classification | Store for audit; not included in Level 3 model feedback |

When vanilla is the selected input, that selected PRD is naturally allowed. No sibling PRD variant is read into model evidence. Benchmark-wide integrity hashes may remain in audit metadata, but must not become prompt content. Variant names such as `consistent_defect` must not act as diagnosis hints.

At this baseline, only project 44 has a provided `src` input file (`subway_data.json`); projects 37 and 29 have no provided `src` directory. Absence of a source is not permission to infer its contents.

Every proposed edit must cite allowed source ID, content hash, exact quote/span or JSON pointer, and the claim it supports. A matching number elsewhere in a document is not enough to establish its meaning. Citations to a generated fare function, for example, cannot justify a missing fare threshold. Newly written PRD text must not become its own independent authority on the next round. When two conflicting clauses are both supported and no allowed evidence justifies preferring one, record uncertainty; test outcomes alone do not supply the missing business rule.

## Graph construction

Use Python `ast` for deterministic extraction and NetworkX `MultiDiGraph` for directed, typed relations. Serialize nodes/edges as JSON. No graph database, embeddings, external GraphRAG service or graph server is required in this scope.

Implemented node types: PRD source marker, requirement item/section, concept, optional domain element, code class/function/method, opaque test-command identifier and scored item. A scored item is distinct from a test function or pytest command: project 44 has 11 scored items backed by 15 commands. Module information is stored on code symbols; separate code-module nodes and connected root-source nodes are deferred.

Relations include requirement mentions concept, requirement modeled by domain element, concept/domain element implemented by code symbol, function calls function, test invokes production symbol, and scored item contains test. Conflict links are separate diagnostic relations. Requirement/code nodes carry source anchors and graph-level version hashes; test IDs hash their command. Test-file hashes remain in the trial's benchmark snapshot. Edges record extraction method (`ast` or `llm_inferred`) and supporting symbol IDs or quoted semantic anchors.

Construction order:

1. Index PRD paragraphs, list items and table rows with stable lineage IDs and exact source offsets. Preserve headings as parent/insert anchors. Edits retain the original item's ID; inserted items receive new IDs and provenance.
2. Parse generated code and allowed structural test information without importing or executing them. Resolve simple imported aliases, class/method targets and transitive static calls in statement order and lexical scope. Do not descend into uncalled nested function bodies. Record unresolved dynamic calls, parse failures and ambiguous targets explicitly; a partially mapped multi-test scored item is excluded in full.
3. Ask the current model for anchored semantic PRD/concept/domain/code links. These requests do not contain test bodies or pass/fail outcomes. Verify that every cited node/span exists before accepting a link. Model suggestions remain inferred links, not proven provenance.
4. Join the structural test mapping and test outcomes in the runner. Trace only allowed relation types/directions. Generic concept co-occurrence, mere imports, and conflict links do not automatically establish test reachability.

Build an immutable graph per active PRD/code bundle. A rollback can reuse that same bundle's cached graph; another PRD, code hash, seed or independent trial cannot reuse its diagnosis. No historical trial results enter a new trial.

This first implementation uses **static reachability**, not runtime coverage. It cannot establish which branch actually executed. Explicitly unresolved mappings stay unknown. Requirements with no anchored implementation link remain unranked. For usable observations, absence of a path in the accepted graph means only "not associated in this graph," not proof of no real relationship. If two PRD statements map to the same code/test set, identical suspicion scores are an honest result.

## Suspicion ranking with one code sample

Build a binary PRD-item × scored-item matrix from the current graph. Multiple commands/paths under a scored item count once. This is a static association spectrum over tests of one generated program; it is not the PPT's repeated-generation spectrum.

For each requirement, among usable, structurally mapped scored items:

- `ef`: failed and statically associated with the requirement.
- `ep`: passed and statically associated.
- `nf`: failed and not statically associated.
- Score: `ef / sqrt((ef + nf) * (ef + ep))` (Ochiai form).

An item is usable only when its relevant production-call mapping is resolved and its tests reached a recorded execution outcome. Pre-execution syntax/import/collection failures, skipped or missing results, timeouts, and unresolved test mappings are excluded from ranking with explicit reasons. Keep their original failed score in the ordinary evaluation. Do not use internal failure details as extra model feedback.

Zero denominators have a null score with a reason. With no usable failed items, there is no supported failure-based ranking. Positive scores sort descending; ties share a rank, with requirement ID providing only a deterministic presentation/cutoff order. Select at most 3 scored candidates and record any excluded cutoff ties. Include evidenced conflict partners as context without inventing scores for them.

An internal `ranking_observation_coverage` field records how many scored items were usable; it is a mapping-completeness measure, not dynamic code coverage. Ranking is a suspicion heuristic, not proof that a PRD rather than the generated code caused failure. No online localization precision/recall is claimed without independent labels.

## PRD edits and bounded attempts

Editor output is structured JSON with `replace_item` or `insert_item` operations, expected current-document hash, item/parent IDs, new text and citations. No arbitrary paths, full-file replacement, free-form patches or test/interface/data modification. Candidate targets are selected items and grounded conflict partners; an insertion must be anchored in their relevant section and supported by allowed evidence.

Validation has two gates:

1. Deterministic: valid JSON/schema, current document hash, allowed targets/operations, real citations with supported claims, non-overlapping edits, preservation of unrelated text, changed PRD hash and no repeated previously generated PRD hash. Compare conservative prose-layout normalization too; preserve whitespace in literals, code and Markdown indentation. Stable IDs/citations follow explicit edit offsets, never a lookup by duplicate text.
2. Semantic: a separate stateless same-model request checks every changed claim using the complete initial PRD/interface and independently selected surrounding data context. Current/proposed PRDs are labeled as derived. Only `supported` with a nonempty reason and substantive clarification/correction/addition is accepted; unsupported, uncertain, format-only or no-change findings are rejected. This check is fallible and must remain inspectable; it does not guarantee semantic correctness or detect every semantic equivalence.

Editor retrieval of large provided data is capped at 6,000 characters per source using lexical matches. Verification includes the cited span and up to 500 characters of context on either side (full sources when small); excerpts retain exact offsets and an explicit omission flag. Missing context must lead to uncertainty. Mandatory verification context is never silently truncated to fit the model budget.

A PRD proposal cycle allows at most `1 + max_response_retries` edit requests, including requests after invalid citations or unsupported changes. Return only the validation reason and permitted evidence; never supply hidden correct answers. Semantic verification and semantic-link JSON requests each have their own same bounded empty/format retry allowance. All requests are measured.

A declared `no_supported_edit` stops the trial normally. After proposal exhaustion, record `no_supported_prd_repair` for evidence/no-change/repeated-PRD exhaustion, or `response_retry_limit` when no valid structured response was obtained. A verifier/link response-format exhaustion uses `response_retry_limit` with its stage. Never silently fall back to direct code repair or resample unchanged PRD code.

`prd_repairs_used` increments when a grounded changed PRD is accepted and a new generation begins, including candidates later rolled back or whose code-format retries exhaust. Up to 10 repairs means up to 11 PRD generation stages, not 11 total LLM calls. The single representative is selected before observing its tests. Scores cannot trigger another code sample from the same PRD.

Normal terminal statuses: `passed`, `repair_limit`, `response_retry_limit`, and `no_supported_prd_repair`. Store a more specific `stop_reason`/`failed_stage`. API, context, evaluator and integrity errors remain separately recorded batch-stopping errors. Preserve the last evaluated active bundle if a later candidate cannot produce code; if initial generation never yields a testable candidate, the score is unmeasured, not zero.

## Persistence and rollback

Use a Level-3-specific parent controller; keep existing code-repair state schemas unchanged for other levels.

```text
<trial>/
  run.json                    # outer PRD-repair state, identity, counters and timings
  result.json                 # evaluation of active representative, with revision ID
  active.json                 # authoritative complete-bundle pointer and hashes
  inputs.json                 # immutable selected input registry and hashes
  requests.jsonl              # request lifecycle events; account each request ID once
  revisions/000/
    PRD.md
    requirements.json
    generation/               # existing generator artifacts, src, rounds, domain model
    kg/graph.json
    kg/spectrum.json
    kg/ranking.json
    kg/feedback.json
  revisions/001/ ...
  repair_attempts/000/
    proposal-*.json
    deterministic-audit-*.json
    semantic-audit-*.json
    prd.diff
    decision.json
  calls/<request-id>/          # KG/edit/verification prompt, response, usage and context
```

No mutable root `src` copy is authoritative for Level 3. Readers resolve `active.json` into the generation bundle and validate all recorded hashes. Stage a complete bundle before atomically replacing the active pointer. Persist enough transaction metadata to detect an interrupted pointer/state/result update; do not silently combine mismatched revisions or resume an unfinished trial. Keep candidate and active scores separately.

The best-score policy selects a PRD revision bundle across sequential repairs. It does not select the best code out of multiple samples of an unchanged PRD. Report initial, best, latest-candidate and final-active scores to make this distinction visible.

Persist `feedback_policy=kg-prd-repair-v1`, `repair_target=prd`, `kg_schema_version=1`, source hashes and KG settings. Archived `feedback_level=3` results without this policy are legacy detailed feedback, not new KG results. Skip/reuse checks and summaries must distinguish these conditions.

## Accounting and context management

Reuse existing score, failure, time, token-known/unknown and HTTP retry accounting. Extend it with:

- PRD versions accepted/evaluated, PRD repair budget used, grounded edit rejections and bundle rollbacks.
- Requests/time/tokens by purpose: domain generation, code generation, KG semantic linking, PRD editing, PRD support verification.
- Traceable scored-item count, unresolved links, selected/tied requirements and no-supported-edit reasons.

Use one authoritative request ledger with references to existing child usage files; never add both child totals and the same requests again. Record request starts durably and fold lifecycle events by unique request ID, so an unfinished call is accounted as usage unknown rather than absent. Record retries and failed calls with missing usage. Unknown totals stay null; known partial sums stay available. Reasoning tokens are a subset of output tokens.

New summary fields include `feedback_policy`, `repair_target`, `kg_schema_version`, `active_revision`, `latest_candidate_passed`, `prd_revision_count`, `prd_repairs_used`, `grounding_rejection_count`, `kg_request_count`, `prd_edit_request_count`, `prd_verify_request_count`, `kg_seconds`, `prd_edit_seconds`, `prd_verify_seconds`, `traceable_metric_count`, and `unresolved_link_count`. For Level 3, the existing `repairs_used` aliases `prd_repairs_used`; `modeling_request_count` may exceed one because domains are regenerated per PRD. Stage token subtotals use the same complete/known/missing semantics as overall usage. Graph-specific diagnostics are null with an explicit not-built reason when no diagnosis was needed.

Each request is rebuilt from permitted current state. Editing history contains only this independent trial's changed requirement IDs/diffs, scores, rejection/rollback decisions and current active version. Semantic-link requests use bounded AST excerpts and evidence anchors. Batch them deterministically to the actual context budget; record chunk coverage and omissions. A single indispensable oversized item causes an explicit context error rather than silent evidence loss. Editing may trim older history, but not required current PRD, selected evidence or conflict partners. Persist effective context choices.

New external option: `--kg-top-k N` (default 3, integer 1–10), valid only for Level 3. Other policies are fixed for this initial implementation and recorded in the manifest. No diagnostic-sample-count option is needed while the agreed sample count is exactly one.

## Validation and scope

Implementation must pass offline tests with fake model responses and temporary benchmarks before any live experiment. Test oracle exclusion, evidence checks, static reachability/ranking, source-version isolation, fresh generation, full-bundle rollback, bounded attempts, exact accounting and legacy summaries. Current model profiles and Levels 0/1/2/4 must remain unchanged.

An optional existing project-44 artifact may be used for an offline trace walkthrough. It must not become training/history/evidence for a new experiment. A small live Level-3 smoke experiment can be run after implementation if requested; planning does not authorize model calls or a full batch.

PPT basis: `/home/kg/Team5_midterm_v0.pptx`, especially slides 9–12. The one-code-sample choice and static traceability limitations are explicit adaptations. Full multi-generation SBFL, dynamic coverage, graph databases, separate judge models, new test metrics and oracle-assisted PRD repair are outside this scope.
