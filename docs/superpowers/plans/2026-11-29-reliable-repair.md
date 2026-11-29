# Reliable Repair Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.

**Goal:** Implement the six selected repair/accounting improvements and restart
the complete feedback-level-1 batch in tmux.

**Architecture:** Strict output parsing; separate request and repair counters;
immutable candidate snapshots plus verified best-state restoration; shared
telemetry functions for per-trial and summary reporting.

**Tech Stack:** Python, pytest, existing LM Studio runtime and tmux.

**Spec:** docs/superpowers/specs/2026-11-29-reliable-repair-design.md

## Global Constraints
- Preserve benchmark inputs, model resources/sampling, seed schedule and feedback 1.
- Initial generation + 10 charged repairs; 3 additional response retries per step.
- No syntax rejection, automated code rewriting, or edits to old experiment data.
- Implement in the requested existing feature checkout; no push requested.

## Review Focus
- Patch-looking strings inside valid Python must not be rejected as diffs.
- First generation may be rejected repeatedly without consuming repair slots.
- Rollback on the last allowed repair must leave a consistent final source/result.
- Missing usage on one request must not erase other known tokens.
- Restored state must not hide failed candidate evaluations or leak test details.

### Task 1: Output contracts and telemetry
- [x] Write failing tests for embedded patches, legitimate strings, partial token
  totals and deterministic failure categories.
- [x] Implement artifacts validation and generate/telemetry.py; connect evaluator.
- [x] Run targeted tests and verify pass.

### Task 2: Repair control and state
- [x] Write integration tests for excluded retry budgets, exhaustion, rollback,
  ties, candidate preservation, snapshot corruption and level-1 history.
- [x] Update repair.py, session.py, context.py and artifact restore helper.
- [x] Run focused integration tests and update assertions for intentional changes.

### Task 3: CLI, summaries and documentation
- [x] Add retry option through batch and generation CLI; record policy in manifest.
- [x] Add telemetry to JSON/CSV without rewriting historical results.
- [x] Test batch continuation and option validation; update README_LMSTUDIO.md.

### Task 4: Review, verification and launch
- [x] Run full Python and runtime test suites, CLI dry run and diff checks.
- [x] Fresh reviewer checks changed behavior; address actionable findings.
- [x] Record implementation commit for provenance (no push).
- [ ] Start fresh tmux batch with requested command; verify model load and first
  response/evaluation, then report paths and effective limits.
