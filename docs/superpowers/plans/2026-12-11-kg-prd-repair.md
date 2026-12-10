# Feedback Level 3 KG-guided PRD Repair Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement `--feedback-level 3` as Level-2-bounded diagnostic feedback plus provenance-KG-guided PRD repair and fresh code generation, without changing Levels 0/1/2/4.

**Architecture:** Add a PRD-version controller outside the existing code-generation/test loop. Use AST extraction and anchored same-model semantic links to build a local NetworkX graph, rank suspicious requirements, validate grounded PRD edits, and generate one representative program per accepted PRD version. Persist version bundles and an authoritative active pointer for complete rollback.

**Tech Stack:** Python 3.12 in the existing environment, `ast`, NetworkX `MultiDiGraph`, existing LM Studio/OpenAI-compatible client, pytest and the current batch runtime. Select and pin a NetworkX release compatible with Python 3.12 during implementation; no graph server or new external model provider.

**Spec:** [2026-12-11-kg-prd-repair-design.md](../specs/2026-12-11-kg-prd-repair-design.md)

Status: **implemented; offline regression verified, 2026-12-11**. Implemented in an isolated worktree from baseline `feat/lmstudio-kg` at `b1cb52e5bf2f0d7196cb79ddb5236e76e25fb936`. Tasks 6–8 share an integration commit because bundle promotion and reading require a common contract. No live model experiment or remote push is part of this implementation request. The checklist below records the original planned steps; final verification and review resolution are recorded in `../reviews/2026-12-11-kg-prd-repair.md`.

## Global Constraints

- One representative code sample per PRD version; use the current experiment model for semantic links, PRD editing and support verification.
- Initial generation + up to `--max-repairs 10` PRD repairs; allowed range 0–30.
- Keep `--max-response-retries 3`; rejected empty/format responses are not extra evaluated samples.
- `--kg-top-k N`: default 3, integer 1–10, valid only for Level 3.
- Root authorities are the selected initial PRD, fixed interface and provided input data; generated code/domain models are diagnostic artifacts only.
- Exclude sibling PRDs, injection logs, reference implementations, test bodies/arguments/assertions/expected values and raw test errors from model inputs.
- Preserve current profiles, sampling settings, per-trial seed, reload policy and API retry settings.
- Preserve Levels 0, 1, 2 and 4 and default Level 1.
- Level 3 regenerates code from clean provided inputs after each accepted PRD change; `modeling` also regenerates its domain model.
- `feedback_policy=kg-prd-repair-v1`, `repair_target=prd`, `kg_schema_version=1`; do not mix archived detailed-feedback Level 3 with this policy.
- Static links and Ochiai-form scores are diagnostic hypotheses, not runtime coverage or causal proof.

## Review Focus

1. Generated code or a revised PRD self-cites an invented business value: reject authority laundering (Task 5, `test_generated_constant_and_self_citation_cannot_support_edit`).
2. Several pytest commands or graph paths describe one scored item: count it once, preserve unknowns and ties (Task 3, `test_scored_item_union_and_unknowns`, `test_tied_requirements_share_score`).
3. A candidate improves code but belongs to a different PRD/domain version: pointer promotion/rollback must be all-or-nothing (Tasks 6–7, `test_rollback_restores_complete_bundle`, `test_mismatched_bundle_is_integrity_error`).
4. A retry-only loop or repeated PRD hash causes unbounded calls or same-PRD resampling: bounded calls, explicit normal stop (Tasks 4–6, `test_invalid_json_is_bounded`, `test_repeated_prd_never_regenerates`).
5. Missing usage or historical Level 3 files corrupt new summaries: partial sums and distinct policies (Task 7, `test_kg_usage_unknown_and_no_double_count`, `test_legacy_three_is_not_kg`).

## File map and contracts

New focused modules under `generate/kg/`:

| File | Responsibility |
| --- | --- |
| `schema.py` | Typed records, policy/schema identifiers and normal-stop definitions |
| `sources.py` | Allowed-source registry, PRD item index, hashes, span and lineage checks |
| `extract.py` | Non-executing AST extraction and test-to-production call mapping |
| `graph.py` | Typed NetworkX graph, validated semantic links and serialization |
| `ranking.py` | Usable-item matrix, suspicion scores and candidate/tie selection |
| `requests.py` | Role-specific JSON calls, bounded retries, context chunks and request ledger |
| `editing.py` | Filtered editor context, edit schema, deterministic and semantic evidence gates |
| `controller.py` | Outer PRD repair state machine, clean generation and bundle promotion |
| `results.py` | Parent result validation, accounting projection and summary fields |

Existing touchpoints: `generate/generate.py`, `experiment.py`, `context.py`, `run_batch.py`, `telemetry.py`, `eval/evaluate.py`, dependency files, `README_LMSTUDIO.md` and focused regression tests. Keep `generate/repair.py`'s existing code-repair policy intact; reuse it only with zero code repairs for Level-3 revision generation.

Core records in `schema.py`:

- `SourceRegistry`: initial allowed source IDs/kinds/hashes and derived-citation lineage; separate diagnostic artifacts from authorities.
- `PRDDocument`: revision ID, text/hash, stable `RequirementItem` IDs, exact offsets, parent sections and root citations.
- `Structure`: code symbol anchors, imported aliases/static calls, test-to-production calls and unresolved mappings; no raw test text in model projection.
- `GraphSnapshot`: graph, input hashes, schema version and unresolved links.
- `Diagnostic`: per-item counts/scores, usable/unknown metric IDs, selected IDs, conflict partners and ties.
- `EditDecision`: supported edits/new document or explicit rejection/no-supported reason, with audit file references.
- `RevisionBundle`: revision/PRD/code/domain hashes, generation path and validation path.
- `RequestLedger`: durable request-start/completion events folded by unique logical request ID, purpose, status, usage/timing and source-file references; HTTP retries remain inside each request's usage record.

## Task 1: Source registry and versioned PRD indexing

**Files:** create `generate/kg/__init__.py`, `schema.py`, `sources.py`; test `tests/test_kg_sources.py`.

**Interfaces:**
- `build_registry(selected_prd: Path, interface: str, provided_dir: Path | None) -> SourceRegistry`
- `index_prd(text: str, *, revision_id: int, previous: PRDDocument | None = None, edits: list | None = None) -> PRDDocument`
- `validate_citation(registry: SourceRegistry, citation: dict) -> dict` returning a root-resolved citation or raising a typed evidence error.

- [ ] Write tests: `test_registry_excludes_sibling_prds_and_tests` (put unique oracle strings in sibling PRDs/evaluation files; none enter the registry's model projection); `test_source_offsets_and_lineage` (replacement retains ID, insertion gets a new ID and root lineage); `test_no_provided_directory` (37/29-style missing directory is valid); `test_invalid_quote_hash_or_path_rejected` (changed quote, stale hash and traversal are rejected).
- [ ] Run `/home/kg/.venvs/prdbench/bin/python -m pytest tests/test_kg_sources.py -q`; expect missing-module/function failures before implementation.
- [ ] Implement the contracts with standard-library Markdown block/span indexing. Preserve original bytes outside edits; test paragraphs, nested lists and table rows. Do not scan the entire benchmark for model evidence.
- [ ] Run the same tests; require PASS and inspect the serialized registry fixture for oracle strings.
- [ ] Commit only this coherent source/contract change when implementation is authorized: `feat: add versioned PRD evidence registry`.

## Task 2: Deterministic code/test structure and typed graph

**Files:** create `generate/kg/extract.py`, `graph.py`; update both requirements files with the chosen pinned NetworkX version; test `tests/test_kg_graph.py`.

**Interfaces:**
- Consumes `PRDDocument` and source anchors from Task 1.
- `extract_structure(code_dir: Path, test_dir: Path, scored_items: dict) -> Structure`
- `build_graph(document: PRDDocument, structure: Structure, domain_model: str, links: list[dict]) -> GraphSnapshot`
- `write_graph(snapshot: GraphSnapshot, path: Path) -> None`; serialized graph must preserve all typed parallel edges and anchors.

- [ ] Write `test_alias_and_transitive_calls` using `Sum_money as calculate_fare`, a wrapper call and a method; assert resolved qualified symbols. Write `test_extraction_does_not_import_code` with a top-level side effect and assert it never executes. Write `test_test_literals_and_assertions_not_in_projection` with unique argument/expected-value strings. Write `test_dynamic_calls_remain_unresolved` and `test_graph_round_trip_preserves_edge_evidence`.
- [ ] Run `/home/kg/.venvs/prdbench/bin/python -m pytest tests/test_kg_graph.py -q`; expect new-feature failures.
- [ ] Implement read-only AST extraction. Build test invocation links in the runner; expose only production symbol evidence to semantic-link requests. Do not treat an import alone as execution. Validate semantic link endpoints and source spans before graph insertion.
- [ ] Verify a Python-3.12-compatible NetworkX release from its official distribution metadata, pin the same version in both environment requirement files, install in the intended development environment, and run the test command to PASS.
- [ ] Commit: `feat: build anchored PRD code test graph`.

## Task 3: One-program suspicion ranking

**Files:** create `generate/kg/ranking.py`; test `tests/test_kg_ranking.py`.

**Interfaces:**
- Consumes `GraphSnapshot` and the existing evaluator's `validation['items']`.
- `diagnose(snapshot: GraphSnapshot, validation: dict, *, top_k: int = 3) -> Diagnostic`

- [ ] Write `test_ochiai_counts`: for `ef=2, ep=1, nf=1`, assert score `2/3`; do not assert LLM-produced rankings. Write `test_scored_item_union_and_unknowns`: duplicate paths/commands do not increase counts; pre-execution failures/unresolved mappings stay excluded with reasons. Write `test_tied_requirements_share_score`: identical reachable sets have identical scores and deterministic cutoff metadata. Write `test_zero_denominator_and_no_failed_items`: null/no-candidate, not NaN. Write `test_unlinked_requirement_is_unranked`, `test_cross_revision_observations_rejected` and `test_conflict_partner_is_context_not_extra_coverage`.
- [ ] Run `/home/kg/.venvs/prdbench/bin/python -m pytest tests/test_kg_ranking.py -q`; expect failures until implemented.
- [ ] Implement the spec's allowed typed traversal, metric-level union and Ochiai form. Require matching graph/code/PRD version hashes; do not pool different versions or seeds. Persist excluded observations and cutoff ties.
- [ ] Run the ranking tests to PASS and manually check the small matrix fixture against its saved counts.
- [ ] Commit: `feat: rank requirements from current static test associations`.

## Task 4: Same-model semantic-link requests and role-specific accounting

**Files:** create `generate/kg/requests.py`; extend graph assembly; test `tests/test_kg_requests.py`.

**Interfaces:**
- `request_json(llm, *, purpose: str, prompt: str, validate, ledger: RequestLedger, max_response_retries: int, output_dir: Path) -> dict`
- `infer_links(llm, *, document: PRDDocument, structure: Structure, domain_model: str, registry: SourceRegistry, ledger: RequestLedger, max_response_retries: int, output_dir: Path) -> list[dict]`
- Purpose values: `kg_link`, `prd_edit`, `prd_verify`; code/domain requests are registered from the existing generator's evidence once, not reissued here.

- [ ] Write `test_invalid_json_is_bounded`: with retries 3, four empty/malformed responses produce `response_retry_limit`; API errors remain API errors. Write `test_role_retry_does_not_request_file_blocks`: JSON-stage feedback never asks for `<file>` output. Write `test_model_seed_and_profiles_unchanged`: every role uses the same provider/profile/seed. Write `test_links_are_anchored_and_outcome_blind`: nonexistent IDs rejected and no pass/fail, raw tests or defect labels enter the link prompt. Write `test_chunks_cover_all_anchors_or_fail_explicitly` and `test_request_ledger_keeps_missing_usage`.
- [ ] Run `/home/kg/.venvs/prdbench/bin/python -m pytest tests/test_kg_requests.py -q`; expect failures for missing helpers.
- [ ] Implement the existing final-answer contract with stage-specific JSON validation/feedback and bounded retries. Preserve usage attached to exceptional responses. Fit deterministic semantic-link chunks to the actual context budget, recording item coverage; do not silently skip oversized mandatory input.
- [ ] Run tests to PASS using fake endpoints; do not contact a live loaded model.
- [ ] Commit: `feat: add bounded semantic KG requests and accounting`.

## Task 5: Grounded PRD proposal and verification

**Files:** create `generate/kg/editing.py`; test `tests/test_kg_editing.py`.

**Interfaces:**
- Consumes Task 1 registry/document, Task 3 diagnostic and Task 4 request helpers.
- `build_edit_context(*, document: PRDDocument, registry: SourceRegistry, diagnostic: Diagnostic, validation: dict, history: list[dict], artifacts: dict) -> dict`
- `validate_edit(proposal: dict, *, document: PRDDocument, registry: SourceRegistry, diagnostic: Diagnostic, seen_prd_hashes: set[str]) -> EditDecision`
- `propose_prd_revision(llm, *, context: dict, document: PRDDocument, registry: SourceRegistry, diagnostic: Diagnostic, seen_prd_hashes: set[str], ledger: RequestLedger, max_response_retries: int, output_dir: Path) -> EditDecision`

- [ ] Write `test_editor_receives_level_two_and_graph_only`: include counts/item outcomes and anchored graph paths; exclude expected values, test names/body, raw messages, defect labels and other-trial history. Write `test_generated_constant_and_self_citation_cannot_support_edit` with a made-up code constant and a derived PRD self-citation. Write `test_real_quote_with_wrong_meaning_rejected`: deterministic citation validation passes but fake verifier returns unsupported, so no write occurs. Write `test_uncertain_semantic_verdict_rejected`, `test_unresolved_conflict_cannot_be_decided_from_scores`, `test_grounded_insertion_preserves_unrelated_text`, `test_wrong_target_and_overlapping_edits_rejected` and `test_repeated_prd_never_regenerates`.
- [ ] Run `/home/kg/.venvs/prdbench/bin/python -m pytest tests/test_kg_editing.py -q`; expect failures until implemented.
- [ ] Implement structured replace/insert operations and the two evidence gates. Reuse the Level 2 test projection explicitly; do not reuse code-only editing instructions. Keep required current evidence/conflict context; log any older-history trimming. Stop normally on declared insufficient evidence. Limit proposal attempts to `1 + max_response_retries` including rejected citations/semantic claims.
- [ ] Run editing tests to PASS. Inspect the fake request log to confirm the verifier sees cited authorities rather than a hidden correct PRD/test oracle.
- [ ] Commit: `feat: validate evidence grounded PRD repairs`.

## Task 6: Outer PRD-repair controller and clean code regeneration

**Files:** create `generate/kg/controller.py`; modify `generate/generate.py` (`run_once` dispatch and extraction of existing code-trial body), `generate/experiment.py`, `generate/context.py`; test `tests/test_kg_controller.py`, extend generation/feedback regression tests.

**Interfaces:**
- Keep public `run_once(...)` behavior for other levels; add a validated `kg_top_k` argument for Level 3.
- Extract existing `run_once` body into `run_code_trial(...)` with the same ordinary parameters. For Level 3, this internal function accepts only `max_repairs=0`, keeps identity `feedback_level=3`, and uses the ordinary generation/file-format retry behavior.
- `run_kg_trial(llm, *, task: str, prd: str, use_modeling: bool, run_dir: Path, prd_name: str, nth: int, seed: int | None, max_repairs: int, max_response_retries: int, top_k: int, code_generator) -> dict`
- `promote_bundle(trial_dir: Path, bundle: RevisionBundle, *, expected_active: dict | None) -> None`
- Context projection for logical Level 3 is explicitly Level 2; no test-directed code-repair loop runs inside a revision.

- [ ] Write `test_l3_repairs_prd_not_previous_code`: after a supported edit, new generator input has the changed PRD and no prior-code/test-history sentinels; assert inner `max_repairs==0`. Write `test_modeling_regenerates_once_per_prd_version`: two accepted versions yield two domain requests, format retries yield no extra domain request. Write `test_rollback_restores_complete_bundle` with scores 2→1 and distinct PRD/domain/code hashes; active tuple must be version 0. Write `test_equal_score_promotes_complete_bundle`.
- [ ] Write `test_budget_and_one_representative_per_prd`: default budget permits at most initial+10 generation stages, never best-of-N; accepted rolled-back edits consume budget. Write `test_all_pass_and_zero_budget_skip_diagnosis`, `test_insufficient_evidence_stops_normally`, `test_candidate_format_exhaustion_preserves_active_result`, `test_initial_format_exhaustion_is_unmeasured`, and `test_trial_history_isolation`.
- [ ] Run `/home/kg/.venvs/prdbench/bin/python -m pytest tests/test_kg_controller.py tests/test_generation.py tests/test_feedback.py -q`; expect new-controller failures but preserve baseline fixtures.
- [ ] Implement the outer state machine, isolated revisions, cached active-version diagnosis, bounded proposals and atomic bundle pointer. Preserve all candidate artifacts; do not auto-resume interrupted trials. Enable Level 3 validation in `experiment.py`, keeping detailed behavior at Level 4.
- [ ] Run the command to PASS; compare representative old-level prompts and response-policy behavior with their baseline fixtures. Confirm benchmark/test/interface/data files are byte-identical.
- [ ] Commit: `feat: orchestrate KG PRD repair and clean regeneration`.

## Task 7: Level-3 results, partial usage and compatibility

**Files:** create `generate/kg/results.py`; modify `generate/telemetry.py`, `generate/generate.py` finished-skip checks and `eval/evaluate.py` managed result/summary dispatch; test `tests/test_kg_results.py`, extend `tests/test_summary.py`.

**Interfaces:**
- `summarize_kg_trial(state: dict, ledger: RequestLedger) -> dict`
- `read_kg_result(trial_dir: Path) -> dict` verifies the active PRD/domain/code/test hashes and returns the existing result-row format plus KG fields.
- `feedback_policy_for_result(row: dict) -> str` distinguishes explicit KG policy, legacy detailed Level 3 and other established levels.

- [ ] Write `test_kg_usage_unknown_and_no_double_count`: add code/domain/KG/edit/verify and rejected requests; assert exact request counts, known sums, null incomplete totals and no duplicated child usage; a start-only event counts once with unknown usage. Write `test_score_and_counts_match_active_bundle`: initial/best/latest-candidate/final-active remain distinct; PRD revisions and code-format retries are separate. Write `test_mismatched_bundle_is_integrity_error`: a stale PRD, domain, code, pointer or result invalidates the result without silently repairing it.
- [ ] Write `test_legacy_three_is_not_kg`: archived Level 3 without policy never groups with KG Level 3 and cannot satisfy a KG skip check. Write `test_new_normal_stop_continues_batch` and `test_failed_call_costs_are_preserved`.
- [ ] Run `/home/kg/.venvs/prdbench/bin/python -m pytest tests/test_kg_results.py tests/test_summary.py -q`; expect failures for new policy/results.
- [ ] Implement result-reader dispatch rather than fabricating a root `src` copy. Extend CSV/JSON with policy, repair target, version IDs, stage requests/times/tokens and mapping diagnostics. Keep old files readable without rewriting their stored metadata.
- [ ] Run tests to PASS. Check ledger totals against the fixture's unique request IDs and active result against its retained evaluation; no test rerun is needed to read summaries.
- [ ] Commit: `feat: report KG repair lineage costs and compatible summaries`.

## Task 8: Batch integration, documentation and end-to-end regression

**Files:** modify `generate/run_batch.py`, `generate/generate.py` CLI/logging, `README_LMSTUDIO.md`, `eval/README.md`; test `tests/test_kg_batch.py`; update affected existing CLI/batch tests.

**Interfaces:**
- Both entrypoints accept Level 3 and `--kg-top-k N`; batch forwards effective settings to each independent trial.
- Default remains Level 1; manifest and result identity include KG policy/settings only when applicable.
- Validate invalid top-k and explicit KG-only flags used with another level before model loading/output creation. Preserve seed schedule, fresh model identifiers and unload/finally behavior.

- [ ] Write `test_l3_batch_forwards_policy_and_top_k`, `test_invalid_kg_options_rejected_before_load`, `test_each_trial_reloads_and_has_empty_history`, `test_normal_grounding_stop_advances_and_api_error_stops`, and `test_dry_run_never_calls_models`. Mock the runtime; test a direct and a modeling trial end-to-end with canned responses and tiny immutable tests.
- [ ] Run `/home/kg/.venvs/prdbench/bin/python -m pytest tests/test_kg_batch.py tests/test_batch.py tests/test_batch_cleanup.py -q`; expect new-option failures.
- [ ] Implement dispatch/manifest/log updates. Update README with the PRD-repair sequence, evidence limits, difference from Level 2, one-sample interpretation, full-bundle rollback, stop reasons, result paths, stage costs and legacy Level-3 warning. Make clear that no-supported-edit is not an all-passed result.
- [ ] Run the targeted tests to PASS, then `/home/kg/.venvs/prdbench/bin/python -m pytest tests -q` and `node --test tests/lmstudio_runtime.test.mjs`. Resolve any regressions before claiming implementation complete.
- [ ] Verify dry-run commands below produce the expected plan and no model requests. Inspect `git diff --check`, `git diff --stat`, and profile/benchmark diffs (must be unchanged).
- [ ] Commit: `feat: expose KG PRD repair through LM Studio batch runner`. Push or start real experiments only within the implementation request's actual scope; this planning request authorizes neither.

## Implemented command examples

```bash
# Verify setup/plan without loading a model.
./run_lmstudio.sh --feedback-level 3 --kg-top-k 3 --dry-run

# Small smoke trial, only when a live run is requested.
./run_lmstudio.sh --models Qwen3-Coder-30B --projects 44 \
  --pipeline direct --iters 1 --feedback-level 3 --max-repairs 1

# Full default comparison shape: 2 models × 3 projects × 2 methods × 3 seeds.
./run_lmstudio.sh --feedback-level 3

# Same protocol on a selected defective PRD; evidence excludes its vanilla sibling.
./run_lmstudio.sh --feedback-level 3 --prd consistent_defect
```

## Definition of done

- User-selected model, one sample per PRD and evidence-only changes are enforced, not just described in a prompt.
- Tests prove clean regeneration, immutable benchmark inputs, complete-bundle rollback and independent histories.
- Costs include every role and rejected response, with no double-counting or fabricated missing usage.
- Archived detailed Level 3 remains distinct; Levels 0/1/2/4 and model/runtime profiles retain their behavior.
- README explains how to run, inspect graphs/edits/active code and interpret no-supported-edit stops and static suspicion scores.
- Offline regression checks pass. A real model's semantic diagnosis accuracy or score improvement is measured separately and is not promised by passing software tests.
