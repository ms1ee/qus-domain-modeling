# KG Link Reliability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Remove model quote-copying failures and add explicit, bounded conflict diagnosis.

**Architecture:** An ID-selection protocol materializes authoritative source anchors and
validates selective corrections. The existing request ledger runs separate mapping and
conflict stages; only fully validated stages can reach graph construction.

**Tech Stack:** Python, pytest, NetworkX, existing LM Studio runtime.

**Spec:** `docs/superpowers/specs/2026-12-11-kg-link-reliability-design.md`

## Global Constraints

- Feedback policy `kg-prd-repair-v2`; graph schema 1 remains additive and compatible.
- Keep model profiles, PRD authority verification and other feedback levels unchanged.
- One initial request plus existing bounded retries per stage/chunk; no partial ranking.
- Only a diagnosis-only live check and PRD-only negative control, no full experiment/push.

## Review Focus

- Invalid corrections must not erase pending entries or replace accepted entries.
- Missing/foreign symbol or domain IDs must not attach unrelated source evidence.
- Every conflict request must remain blind to code/test outcomes and defect labels.
- Pending/failed conflict requests must be included once in overall and stage costs.
- Unresolved static mappings and tied ranks must not be described as complete localization.

### Task 1: ID selection and selective correction protocol

**Files:** Create `generate/kg/link_protocol.py`, `tests/test_kg_link_protocol.py`;
modify `generate/kg/requests.py`, `tests/test_kg_requests.py`.

**Interfaces:** `LinkSelection` validates a stage response and supplies retry details;
`infer_links(...)` keeps its public arguments and returns fully anchored links.

- [x] Add tests for exact Markdown/space preservation, domain IDs, bad/foreign IDs,
  incremental correction, retained pending entries and no graph on exhaustion.
- [x] Run focused tests and verify failures arise from the missing behavior.
- [x] Implement ID materialization, per-entry validation and bounded targeted feedback.
- [x] Run focused tests and verify all pass.

### Task 2: Explicit conflicts and experiment accounting

**Files:** Modify `generate/kg/requests.py`, `generate/kg/results.py`,
`generate/kg/schema.py`, `generate/kg/controller.py`, KG integration tests,
`README_LMSTUDIO.md`.

**Interfaces:** `infer_conflicts(...)` consumes only current PRD and returns accepted
conflict edges; `infer_links` combines stages. `kg_request_count` includes both roles,
with `kg_link_*` and `kg_conflict_*` detail fields and `stage_usage` entries.

- [x] Add tests for conflict/non-conflict/uncertain records, outcome-blind inputs,
  conflict retry exhaustion, costs and historical policy isolation; observe failure.
- [x] Implement conflict requests, status artifacts, policy version and cost accounting.
- [x] Update canned integration responses for the intentional extra request.
- [x] Update README with exact behavior, bounded failures and tracing limitations.
- [x] Run complete Python suite, Node runtime tests and Level 3 dry-run.
- [x] Commit implementation and tests with validation evidence.

### Task 3: Review and live diagnostic

**Files:** Record verification in `docs/superpowers/reviews/2026-12-11-kg-link-reliability.md`;
store live artifacts under ignored `output/kg_checks/`.

- [x] Fresh-context review against spec; fix substantive findings with red/green tests.
- [x] Integrate verified change into `feat/lmstudio-kg` without changing benchmark inputs.
- [x] Run fixed archived-source Qwen44 diagnostic and non-conflicting PRD-only control.
- [x] Check hashes, exact anchors, 6.1 paths, conflict pairs, ranking/ties, usage, cleanup.
- [x] Record actual results and remaining limitations; do not launch the full batch.
