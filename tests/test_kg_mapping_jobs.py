from test_kg_structured_assessment import assess


def job_row():
    return {'candidate_id': 'M0001',
        'requirement_job': {'operation': 'transform', 'data': 'Geographic coordinates into grid coordinates'},
        'code_job': {'operation': 'transform', 'data': 'Geographic coordinates into grid coordinates'},
        'operation_relation': 'same', 'data_relation': 'same', 'value_alignment': 'different',
        'reason': 'Both convert coordinates, but use different origins.'}


def test_wrong_conversion_rule_still_maps_to_the_conversion_requirement(tmp_path):
    result = assess(tmp_path, job_row(), 'kg_link')
    assert result['verdict'] == 'related'
    assert result['value_alignment'] == 'different'


def test_same_operation_with_different_data_is_not_the_same_job(tmp_path):
    row = job_row()
    row['code_job']['data'] = 'Timestamps into date strings'
    row['data_relation'] = 'different'
    assert assess(tmp_path, row, 'kg_link')['verdict'] == 'unrelated'


def test_shared_data_with_different_operation_is_not_the_same_job(tmp_path):
    row = job_row()
    row['code_job']['operation'] = 'present'
    row['operation_relation'] = 'different'
    assert assess(tmp_path, row, 'kg_link')['verdict'] == 'unrelated'


def test_same_operations_claimed_different_are_held_for_review(tmp_path):
    row = job_row()
    row['operation_relation'] = 'different'
    result = assess(tmp_path, row, 'kg_link')
    assert result['verdict'] == 'uncertain'
    assert result['assessment_guard'] == 'identical_operations_claimed_different'
