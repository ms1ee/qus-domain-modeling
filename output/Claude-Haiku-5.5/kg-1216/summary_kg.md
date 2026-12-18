# kg-1216 condition summary (Claude-Haiku-5.5)

Pass rate = passed items / total items, from each run's `result.json` (`initial_passed`, `final_passed`, `total`).
Input tokens = input + cache read + cache write; modeling call included. Unfinished runs are counted, not averaged.
KG failure rounds = fb3 rounds followed by a repair whose `rounds/NN/kg/meta.json` is missing or not ok.
KG partial rounds = KG ok, but its failing items != the level 2 failed items of that round (provenance/loop.py NOT_PASS has no "timeout", so timed-out items are left out of the KG block).
Timeout rounds = rounds with at least one test case that hit the 60 s scoring timeout.

| Task | PRD | Pipeline | fb | Runs | Unfinished | Initial pass rate (mean) | Final pass rate (mean) | KG failure rounds / KG rounds | KG partial rounds | Timeout rounds | Repairs with no files | Truncated calls | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 29 | complete_defect | direct | 2 | 10 | 0 | 0.622 | 0.756 | - | - | 0 | 3 | 0 | 3624842 | 817544 |
| 29 | complete_defect | direct | 3 | 10 | 0 | 0.589 | 0.778 | 0 / 50 | 0 | 0 | 9 | 0 | 3910279 | 819248 |
| 29 | complete_defect | modeling | 2 | 10 | 0 | 0.544 | 0.778 | - | - | 0 | 6 | 0 | 3606572 | 783408 |
| 29 | complete_defect | modeling | 3 | 10 | 0 | 0.622 | 0.767 | 0 / 50 | 0 | 0 | 6 | 0 | 3617895 | 782219 |
| 29 | consistent_defect | direct | 2 | 10 | 0 | 0.267 | 0.556 | - | - | 0 | 1 | 0 | 3743620 | 910277 |
| 29 | consistent_defect | direct | 3 | 10 | 0 | 0.356 | 0.533 | 0 / 50 | 0 | 0 | 7 | 0 | 3853930 | 855924 |
| 29 | consistent_defect | modeling | 2 | 10 | 0 | 0.400 | 0.578 | - | - | 0 | 5 | 0 | 3390526 | 817168 |
| 29 | consistent_defect | modeling | 3 | 10 | 0 | 0.367 | 0.567 | 0 / 50 | 0 | 0 | 8 | 0 | 3900778 | 860284 |
| 29 | unambiguous_defect | direct | 2 | 10 | 0 | 0.589 | 0.789 | - | - | 0 | 5 | 0 | 3795122 | 875240 |
| 29 | unambiguous_defect | direct | 3 | 10 | 0 | 0.600 | 0.767 | 0 / 50 | 0 | 0 | 4 | 0 | 4012412 | 919649 |
| 29 | unambiguous_defect | modeling | 2 | 10 | 0 | 0.611 | 0.800 | - | - | 0 | 4 | 0 | 3878433 | 891447 |
| 29 | unambiguous_defect | modeling | 3 | 10 | 0 | 0.567 | 0.733 | 0 / 50 | 0 | 0 | 9 | 0 | 4298038 | 964653 |
| 44 | complete_defect | direct | 2 | 10 | 0 | 0.700 | 0.900 | - | - | 1 | 2 | 0 | 2573377 | 682072 |
| 44 | complete_defect | direct | 3 | 10 | 0 | 0.700 | 0.773 | 0 / 50 | 5 | 6 | 11 | 0 | 3108002 | 662173 |
| 44 | complete_defect | modeling | 2 | 10 | 0 | 0.655 | 0.855 | - | - | 0 | 6 | 0 | 3293408 | 778989 |
| 44 | complete_defect | modeling | 3 | 10 | 0 | 0.736 | 0.800 | 0 / 46 | 4 | 5 | 10 | 0 | 3306885 | 780482 |
| **All** | | | | 160 | 0 | | | 0 / 396 | 9 | 12 | 96 | 0 | 57914119 | 13200777 |

## Notes (recorded facts, no analysis)

- Code: commit 6e1b5b7, `kg_policy=kgonly-v1`. 160/160 runs finished (16 pilot runs on 2026-12-16 09:51-10:14, 144 main runs 10:16-13:01). `run_kg.sh` last line: `runs 160, finished 160, unfinished 0, KG failures in rounds 0`.
- Order of execution: `run_kg.sh` feeds the 8 fb2 conditions before the 8 fb3 conditions with 8 jobs, so fb2 runs mostly ran before fb3 runs.
- No truncated calls (every call `stop_reason=end_turn`), no API errors or warnings in `logs/`.
- Format error: 1 round. `29-complete_defect-direct-fb2-iter-5/rounds/01/response.txt` opens `<file path="src/config.py">` without `</file>`, so no file was extracted and the code stayed as in round 00. It is counted in "Repairs with no files".
- "Repairs with no files" otherwise are answers where the model wrote that it would not change the files (no file block).
- `usage.json`: the `kg` summary of round NN sits on the call that produced round NN (`codegen` for round 00, `repairs[NN-1]` after), not on the repair that used it. The sha256 values match `rounds/NN/kg/meta.json`.

### KG partial rounds (9)

These KG blocks are `ok: true` but cover 2 of the 8 failed items: the 6 timed-out items are not in `NOT_PASS` of `provenance/loop.py`. The coverage re-run used its full 180 s limit and is still recorded as `coverage.status: "ok"` (`agree 0/14`).

- 44-complete_defect-direct-fb3-iter-9/rounds/00, 01, 02, 03, 04
- 44-complete_defect-modeling-fb3-iter-8/rounds/01, 02, 03, 04

### Timeout rounds (12, 9 timed-out test cases each, passed 3/11)

- 44-complete_defect-direct-fb2-iter-1/rounds/00
- 44-complete_defect-direct-fb3-iter-9/rounds/00-05
- 44-complete_defect-modeling-fb3-iter-8/rounds/01-05
