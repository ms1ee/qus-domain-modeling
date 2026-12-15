import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / 'eval'))


def test_matched_budget_counts_retries_and_uses_rollback_before_next_step():
    from paired_report import at_budget
    initial = dict(response_status='complete', budget_round=0, active_passed=1, validation_seconds=3,
                   elapsed_seconds=300, usage={})
    def edit(budget, score, active, charged=True):
        return dict(budget_round=budget, response_status='complete' if charged else 'empty_response',
                    active_passed=active, passed=score, counts_as_repair=charged,
                    elapsed_seconds=50, usage={'input_tokens': 40,'output_tokens': 20})
    r = dict(status='repair_limit', initial_round=0, rounds=[initial, edit(1, 4, 4),
             edit(2, 4, 4, False), edit(2, 0, 4), edit(3, 5, 5)])
    sliced = at_budget(r, 2)
    assert sliced['passed'] == 4 and sliced['requests'] == 3
    assert sliced['seconds'] == 153 and sliced['input_tokens_known'] == 120
    assert at_budget(r, 0)['passed'] == 1
    with pytest.raises(ValueError, match='budget'):
        at_budget(r, 4)
    r['status'] = 'passed'
    assert at_budget(r, 5)['passed'] == 5
