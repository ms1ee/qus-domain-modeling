"""Account for every source fragment before publishing a pair-level assessment.

Coverage checks syntax and source identity, not the truth of a model's interpretation.
"""
from copy import deepcopy
from .schema import EvidenceError
from .pair_protocol import PAIR_PROTOCOL, AssessmentFormatError, _fields, _text, _choice, validate_assessment


def validate_single_coverage(value, candidate, requirements):
    """Keep the established simple response contract when each side has one fragment."""
    validate_assessment(value, candidate, 'kg_conflict')
    scalar={k:v for k,v in value['assessments'][0].items() if k!='candidate_id'}
    return validate_coverage({'assessments':[{'candidate_id':candidate['candidate_id'],
        'comparisons':[{'left_id':requirements[0]['fragments'][0]['id'],
                        'right_id':requirements[1]['fragments'][0]['id'],**scalar}],
        'unmatched_left':[],'unmatched_right':[]}]},candidate,requirements)


def validate_coverage(value, candidate, requirements):
    _fields(value, 'assessments')
    if not isinstance(value['assessments'], list) or len(value['assessments']) != 1:
        raise EvidenceError('Exactly one pair assessment is required')
    row = value['assessments'][0]
    _fields(row, 'candidate_id comparisons unmatched_left unmatched_right')
    if row['candidate_id'] != candidate['candidate_id']:
        raise EvidenceError('Use the assigned candidate ID')
    sources = [{f['id']: f for f in view['fragments']} for view in requirements]
    if not isinstance(row['comparisons'], list):
        raise EvidenceError('comparisons must be an array')
    compared, comparisons, seen = [set(), set()], [], set()
    for index, comparison in enumerate(row['comparisons']):
        _fields(comparison, 'left_id right_id left right same_subject_property scope_overlap values_compatible reason')
        ids = (comparison['left_id'], comparison['right_id'])
        if any(not isinstance(sid, str) or sid not in sources[i] for i, sid in enumerate(ids)):
            raise EvidenceError('Use fragment IDs from the assigned left/right requirement respectively')
        if ids in seen:
            raise AssessmentFormatError([{'path': f'assessments[0].comparisons[{index}]',
                'repair': f'Duplicate fragment comparison {ids[0]} and {ids[1]}. Review this pair once.'}])
        seen.add(ids)
        scalar = {k: v for k, v in comparison.items() if k not in ('left_id', 'right_id')}
        try:
            decision = validate_assessment({'assessments': [{'candidate_id': row['candidate_id'], **scalar}]},
                                           candidate, 'kg_conflict')
        except AssessmentFormatError as error:
            raise AssessmentFormatError([{**e, 'path': e['path'].replace('assessments[0]',
                f'assessments[0].comparisons[{index}]', 1)} for e in error.field_errors]) from error
        for i, sid in enumerate(ids):
            compared[i].add(sid)
        comparisons.append({**decision, **comparison,
            'left_source': deepcopy(sources[0][ids[0]]), 'right_source': deepcopy(sources[1][ids[1]])})
    uncertain = any(c['verdict'] == 'uncertain' for c in comparisons)
    errors = []
    for i, side in enumerate(('left', 'right')):
        entries, unmatched = row['unmatched_' + side], set()
        if not isinstance(entries, list):
            raise EvidenceError('unmatched_' + side + ' must be an array')
        for index, entry in enumerate(entries):
            _fields(entry, 'fragment_id status reason')
            sid = entry['fragment_id']
            problem = None
            if not isinstance(sid, str) or sid not in sources[i]:
                problem = f'Only supplied {side} fragment IDs are valid.'
            elif sid in compared[i]:
                problem = f'{sid} is already compared. A compared ID cannot also be unmatched.'
                if compared[i] == set(sources[i]):
                    problem += f' If keeping these comparisons, use "unmatched_{side}": [].'
            elif sid in unmatched:
                problem = f'{sid} is repeated. Use each unmatched ID exactly once.'
            if problem:
                errors.append({'path': f'assessments[0].unmatched_{side}[{index}].fragment_id',
                               'fragment_id': sid, 'repair': problem})
                continue
            _choice(entry['status'], 'no_counterpart uncertain',f'assessments[0].unmatched_{side}[{index}].status')
            _text(entry['reason'], path=f'assessments[0].unmatched_{side}[{index}].reason')
            unmatched.add(sid)
            uncertain |= entry['status'] == 'uncertain'
        missing = set(sources[i]) - compared[i] - unmatched
        if missing:
            errors.append({'path': 'assessments[0].unmatched_' + side,
                           'repair': 'Unreviewed ' + side + ' fragments: ' + ', '.join(sorted(missing))})
    if errors:
        raise AssessmentFormatError(errors)
    verdict = ('conflict' if any(c['verdict'] == 'conflict' for c in comparisons)
               else 'uncertain' if uncertain else 'not_conflict')
    decisive = [c for c in comparisons if c['verdict'] == verdict]
    reason = '; '.join(c['reason'] for c in decisive) or (
        'Unmatched source fragments remain uncertain.' if uncertain
        else 'All source fragments accounted for; the model reported no incompatible shared rule.')
    return {**candidate, **deepcopy(row), 'comparisons': comparisons, 'verdict': verdict,
        'reason': reason, 'protocol': PAIR_PROTOCOL,
        'coverage': {'complete': True, 'left_fragments': list(sources[0]),
                     'right_fragments': list(sources[1]), 'semantic_completeness_verified': False}}
