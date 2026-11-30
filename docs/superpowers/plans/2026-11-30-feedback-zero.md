# Feedback Level 0 Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this task inline. Steps use checkbox syntax for tracking.

**Goal:** Add a no-repair condition with bounded output retries, push the current branch and launch the requested batch.

**Architecture:** Share effective repair-budget normalization across both CLIs and Python entrypoints. Reuse the current controller and evaluator; suppress test evidence in level-0 prompts.

**Tech Stack:** Python, pytest, Bash, LM Studio, tmux.

**Spec:** `docs/superpowers/specs/2026-11-30-feedback-zero-design.md`

## Global Constraints

- Level 0 forces `max_repairs=0`; keep `max_response_retries=3` by default.
- No changes to levels 1–3, model settings, source benchmark/tests, independent trial isolation or seed schedules.
- Preserve unknown scores when no candidate can be evaluated.
- Push `feat/lmstudio-prdbench`, then run `./run_lmstudio.sh --feedback-level 0` in tmux.

## Review Focus

- Positive repair overrides must not re-enable repairs through either CLI or Python entrypoint.
- Invalid responses must be retried without running tests or exposing test feedback.
- Retry exhaustion must remain bounded and advance the batch with null scores.
- Modeling must be generated once, including when code-format retries occur.
- Summaries and resume checks must use the effective zero budget, with default levels unchanged.

### Task 1: Add and verify level 0 end to end

**Files:** `generate/experiment.py`, `generate/generate.py`, `generate/run_batch.py`, `generate/repair.py`, `generate/session.py`, `generate/context.py`, `tests/test_feedback_zero.py`, existing feedback/batch tests, `README_LMSTUDIO.md`.

**Interfaces:** Add `effective_max_repairs(max_repairs, feedback_level)` returning 0 at level 0 and the validated original budget otherwise.

- [x] Add failing tests for a failing first candidate, invalid-then-valid responses, exhausted retries, frozen modeling and suppressed test evidence.
- [x] Add CLI integration coverage for both models, both pipelines, independent seeds, stored metadata and dry-run overrides.
- [x] Run the focused tests and observe failure because level 0 is not supported.
- [x] Implement shared normalization and level-0 prompt projection; update documentation and obsolete invalid-level tests.
- [x] Run focused tests, the full Python suite, runtime Node tests and a level-0 dry run; review the change.
- [ ] Commit and push the current branch; verify the remote commit.
- [ ] Launch the exact requested command in tmux, verify the effective conditions and initial execution, and report result/log locations.

## Verification record

- Baseline: 310 Python tests passed before production changes.
- New coverage: 13 cases failed on unsupported level 0, then passed after implementation.
- Independent review found an initial-state API path that saved budget 10 despite executing with budget 0. A pre-created-state regression reproduced it, and normalization in `session.create_state` fixed it. Focused tests including session tests: 16 passed.
- Runtime JavaScript suite: 13 passed. Model profiles and runtime implementation were not changed.
- Dry-run verifies 36 independent trials, seeds 42/43/44, effective repair budget 0 and default response retries 3; an explicit positive repair budget is also normalized to 0.
- Final Python suite after the review fix: 324 passed. Shell syntax and whitespace checks passed. No changes to model profiles, runtime configuration or benchmark inputs/tests.
