"""Applicability gates value comparison; contradictory extracted scopes stay unknown."""
import pytest

from test_kg_structured_assessment import assess, conflict_row, scope


@pytest.mark.parametrize('compatible', ['no', 'not_applicable', 'uncertain'])
def test_disjoint_applicability_does_not_require_equal_values(tmp_path, compatible):
    row=conflict_row(overlap='no',compatible=compatible,
        left_scope=scope(18,18),right_scope=scope(18,None,False,None))
    result=assess(tmp_path,row,'kg_conflict')
    assert result['verdict']=='not_conflict'
    assert result['decision_basis']=='disjoint_applicability'
    assert result['value_comparison_used'] is False


def test_different_subjects_do_not_require_equal_values(tmp_path):
    row=conflict_row()
    row['same_subject_property']='no'
    result=assess(tmp_path,row,'kg_conflict')
    assert result['verdict']=='not_conflict'
    assert result['decision_basis']=='different_subject_or_property'
    assert result['value_comparison_used'] is False


def test_overlapping_numeric_scopes_cannot_be_called_disjoint_under_identical_conditions(tmp_path):
    row=conflict_row(overlap='no',left_scope=scope(20,60),right_scope=scope(40,80))
    result=assess(tmp_path,row,'kg_conflict')
    assert result['verdict']=='uncertain'
    assert result['scope_guard']=='overlapping_numeric_scopes_with_same_condition'


def test_equal_numeric_ranges_do_not_erase_other_conditions(tmp_path):
    row=conflict_row(overlap='no',left_scope=scope(20,60),right_scope=scope(20,60))
    row['left']['condition']='On weekdays, for distances between 20 and 60 km.'
    row['right']['condition']='On weekends, for distances between 20 and 60 km.'
    result=assess(tmp_path,row,'kg_conflict')
    assert result['verdict']=='not_conflict'
    assert result['scope_guard'] is None


@pytest.mark.parametrize('field', ['scope_overlap','same_subject_property'])
def test_missing_applicability_cannot_be_skipped_by_a_value_agreement(tmp_path, field):
    row=conflict_row(compatible='yes')
    row[field]='uncertain'
    assert assess(tmp_path,row,'kg_conflict')['verdict']=='uncertain'


def test_shared_case_requires_an_actual_value_comparison(tmp_path):
    result=assess(tmp_path,conflict_row(compatible='not_applicable'),'kg_conflict')
    assert result['verdict']=='uncertain'
    assert result['assessment_guard']=='missing_value_comparison_for_shared_case'


def test_numeric_overlap_of_different_subjects_is_not_a_conflict(tmp_path):
    row=conflict_row(overlap='no',left_scope=scope(20,60),right_scope=scope(20,60))
    row['same_subject_property']='no'
    assert assess(tmp_path,row,'kg_conflict')['verdict']=='not_conflict'


def test_large_finite_integer_bound_does_not_crash_schema_validation(tmp_path):
    row=conflict_row(left_scope=scope(0,10**400))
    assert assess(tmp_path,row,'kg_conflict')['verdict']=='conflict'
