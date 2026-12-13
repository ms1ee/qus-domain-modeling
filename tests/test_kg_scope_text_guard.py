"""Non-numeric applicability descriptions must agree with the overlap flag."""
import pytest

from test_kg_structured_assessment import assess, conflict_row


@pytest.mark.parametrize('condition', ['always applies', 'after each invoice is issued'])
def test_same_stated_conditions_cannot_support_a_disjoint_verdict(tmp_path, condition):
    row = conflict_row(overlap='no', compatible='no')
    row['left']['condition'] = condition
    row['right']['condition'] = condition.upper() + '  '
    result = assess(tmp_path, row, 'kg_conflict')
    assert result['verdict'] == 'uncertain'
    assert result['scope_guard'] == 'identical_conditions_claimed_disjoint'


def test_explicit_different_non_numeric_conditions_remain_non_conflicting(tmp_path):
    row = conflict_row(overlap='no', compatible='no')
    row['left']['condition'] = 'after an invoice is issued'
    row['right']['condition'] = 'before an invoice is issued'
    result = assess(tmp_path, row, 'kg_conflict')
    assert result['verdict'] == 'not_conflict'
    assert result['scope_guard'] is None
