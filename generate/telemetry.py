"""Pure accounting helpers: no inference, grading changes or source mutation."""
from collections import Counter
import re

TOKEN_FIELDS = ('input_tokens', 'output_tokens', 'reasoning_tokens')
COUNTER_FIELDS = ('model_request_count', 'modeling_request_count', 'code_request_count',
                  'response_rejection_count', 'response_retry_count', 'code_change_count',
                  'evaluation_count', 'rollback_count')
USAGE_FIELDS = (['usage_request_count', 'token_usage_missing_requests', 'token_usage_complete']
                + [name + suffix for name in TOKEN_FIELDS for suffix in ('_known', '_missing_requests')])
POLICY = 'best-rollback-response-retries-v1'
DEFAULT_RESPONSE_RETRIES = 3
EXEMPT_RESPONSES = frozenset(('empty_response', 'format_error'))
TERMINAL_RESULTS = ('passed', 'repair_limit', 'response_retry_limit')


def validate_response_retries(value):
    if type(value) is not int or not 0 <= value <= 10:
        raise ValueError('max_response_retries must be an integer between 0 and 10')
    return value


def usage_totals(usages):
    result = {'usage_request_count': len(usages)}
    for name in (*TOKEN_FIELDS, 'cache_read_tokens', 'http_attempts', 'retries'):
        values = [u.get(name) for u in usages]
        result[name] = sum(values) if all(v is not None for v in values) else None
        if name in TOKEN_FIELDS:
            result[name + '_known'] = sum(v for v in values if v is not None)
            result[name + '_missing_requests'] = sum(v is None for v in values)
    result['token_usage_missing_requests'] = sum(
        any(u.get(k) is None for k in ('input_tokens', 'output_tokens')) for u in usages)
    result['token_usage_complete'] = result['token_usage_missing_requests'] == 0
    return result


def execution_counts(records, modeling=False):
    requests = [r for r in records if r.get('request_started_at') is not None or r.get('usage') is not None]
    return {
        'modeling_request_count': int(modeling),
        'code_request_count': len(requests),
        'model_request_count': len(requests) + int(modeling),
        'response_rejection_count': sum(r.get('response_status') not in (None, 'complete') for r in requests),
        'response_retry_count': sum(r.get('response_retry', 0) > 0 for r in requests),
        'code_change_count': sum(bool(r.get('changed_paths')) for r in requests),
        'evaluation_count': sum(bool(r.get('evaluation_executed')) for r in records),
        'rollback_count': sum(r.get('rollback_to_round') is not None for r in records),
    }


def failure_category(case):
    status = case.get('status')
    if status == 'pass':
        return None
    if status == 'timeout':
        return 'timeout'
    if status == 'skip':
        return 'skipped'
    message = case.get('message') or ''
    if re.search(r'\b(?:SyntaxError|IndentationError|TabError)\b', message):
        return 'syntax_error'
    if re.search(r'\b(?:ImportError|ModuleNotFoundError)\b', message):
        return 'import_error'
    if re.search(r'ERROR collecting|found no collectors|no tests ran|not found:.*test', message, re.I):
        return 'collection_error'
    if re.search(r'\bAssertionError\b|(?:^|\n)\s*(?:E\s+)?assert\b', message):
        return 'assertion_failure'
    if re.search(r'\b\w+(?:Error|Exception)\b', message):
        return 'runtime_error'
    return 'test_error' if status == 'error' else 'other_failure'


def failure_counts(items):
    """One primary cause per scored item; counts sum to the failed-item count."""
    priority = ('timeout', 'syntax_error', 'import_error', 'collection_error',
                'runtime_error', 'assertion_failure', 'skipped', 'test_error', 'other_failure')
    counts = Counter()
    for item in items.values():
        if item['status'] == 'pass':
            continue
        categories = {failure_category(c) for c in item.get('cases', []) if c.get('status') != 'pass'}
        category = next((x for x in priority if x in categories), 'other_failure')
        counts[category] += 1
    return dict(counts)


KG_FIELDS = ('kg_build_count', 'kg_seconds', 'kg_failed_items', 'kg_linked_items', 'kg_coverage_items',
             'kg_static_items', 'kg_request_count', 'kg_feedback_count', 'kg_feedback_rate', 'kg_input_tokens', 'kg_interface_items')


def kg_totals(records):
    """Compute item counts per graph build and exposure per submitted repair request."""
    entries = [r for r in records if r.get('kg')]
    builds = [r['kg'] for r in entries if r['kg']['built']]
    requests = [r['kg'] for r in entries if r.get('request_started_at')]
    shown = sum(bool(row.get('limit')) for row in requests)
    return {'kg_build_count': len(builds),
            **{'kg_' + name: sum(row[name] for row in builds)
               for name in ('seconds', 'failed_items', 'linked_items', 'coverage_items', 'static_items')},
            'kg_input_tokens': (sum(r['input_tokens'] for r in requests)
                                if all(r.get('input_tokens') is not None for r in requests) else None),
            'kg_interface_items': sum(r.get('interface_items', 0) for r in builds),
            'kg_request_count': len(requests), 'kg_feedback_count': shown,
            'kg_feedback_rate': shown / len(requests) if requests else None}
