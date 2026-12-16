"""Reconstruct a single request from authoritative current artifacts."""
import json
from itertools import product

from prompt import INITIAL_CODE_RULES, STATE_CODE_RULES
from experiment import DEFAULT_FEEDBACK_LEVEL, validate_feedback_level


class ContextBudgetError(ValueError):
    pass


def _excerpt(text, limit):
    if len(text) <= limit:
        return text
    marker = '\n[excerpt; full output is saved in the round logs]\n'
    head = (limit - len(marker)) // 3
    tail = limit - len(marker) - head
    return text[:head] + marker + text[-tail:]


def _validation_view(validation, limit, level):
    if level == 0:
        return {'feedback_enabled': False}
    if validation is None:
        return {'evaluated': False, 'message': 'No valid test result yet.'}
    view = {key: validation.get(key) for key in ('passed', 'total')}
    if level == 1:
        return view
    if level in (2, 3):
        view['items'] = {metric: {'status': 'pass' if item['status'] == 'pass' else 'fail'}
                         for metric, item in validation.get('items', {}).items()}
        return view
    if level == 4:
        view['source_hash'] = validation.get('source_hash')
        view['items'] = {}
        for metric, item in validation.get('items', {}).items():
            cases = []
            for case in item['cases']:
                if case['status'] != 'pass':
                    cases.append({'node': case.get('node'), 'command': case.get('command'),
                                  'status': case['status'], 'message': _excerpt(case.get('message', ''), limit)})
            view['items'][metric] = {'status': item['status'], 'failures': cases}
        return view
    raise ValueError(f'No validation view for feedback_level {level}')


def _history_view(history, mode, feedback_level):
    if feedback_level == 0 or mode == 'none':
        return []
    rows = []
    for index, item in enumerate(history):
        recent = index >= len(history) - 2
        if not recent and mode == 'recent':
            continue
        keys = ('round', 'passed', 'total', 'changed_paths', 'response_status',
                'repeat_of_round', 'validation_round', 'budget_round', 'counts_as_repair',
                'response_retry', 'rollback_to_round', 'active_passed', 'active_validation_round')
        row = {key: item.get(key) for key in keys}
        if feedback_level in (2, 3):
            # History must not reveal error/skip/timeout details hidden by level 2.
            row['failed_items'] = {metric: 'fail' for metric in (item.get('failed_items') or {})}
        elif feedback_level == 4:
            row['failed_items'] = item.get('failed_items')
        if recent:
            row['source_hash'] = item.get('source_hash')
        rows.append(row)
    return rows


def build_prompt(fixed: dict, files: dict[str, str], validation: dict | None, history: list[dict], *,
                 format_error: str | None = None, history_mode='full', error_chars=6000,
                 feedback_level=DEFAULT_FEEDBACK_LEVEL, kg_text=None) -> str:
    validate_feedback_level(feedback_level)
    neutral = fixed.get('neutral_initial') and fixed.get('budget_round', 0) == 0
    if neutral and (validation is not None or files):
        raise ValueError('Neutral generation cannot use earlier code or test results')
    packages = fixed.get('allowed_packages') or []
    extra = ' and these third-party packages: ' + ', '.join(packages) if packages else ''
    sections = [INITIAL_CODE_RULES % extra] if neutral else [STATE_CODE_RULES % extra,
                f'Code request round {fixed.get("round", 0)}; repair limit {fixed.get("max_repairs", 10)}.',
                f'Repair budget step {fixed.get("budget_round", fixed.get("round", 0))}; '
                f'response retry {fixed.get("response_retry", 0)}. Step 0 is initial generation.']
    sections += ['<PRD>\n' + fixed['prd'] + '\n</PRD>',
                '<Interface>\n' + fixed['interface'] + '\n</Interface>']
    if fixed.get('domain_model'):
        sections.append('<DomainModel>\n' + fixed['domain_model'] + '\n</DomainModel>')
    sections.append('<ProvidedFiles>\n' + json.dumps(fixed.get('provided_files', {}), sort_keys=True,
                                                    ensure_ascii=False) + '\n</ProvidedFiles>')
    if neutral:
        if format_error:
            sections.append('<ResponseFeedback>\n' + _excerpt(format_error, error_chars) + '\n</ResponseFeedback>')
        return '\n\n'.join(sections)
    sections.append('<CurrentCode>\n' + '\n'.join(
        f'<file path="{path}">\n{files[path]}\n</file>' for path in sorted(files)) + '\n</CurrentCode>')
    sections.append('<LatestValidation>\n' + json.dumps(_validation_view(validation, error_chars, feedback_level),
                                                       ensure_ascii=False, indent=2) + '\n</LatestValidation>')
    if feedback_level in (1, 2, 3) and validation and fixed.get('code_diagnostics'):
        sections.append('<CodeDiagnostics>\n' + fixed['code_diagnostics'] + '\n</CodeDiagnostics>')
    if feedback_level == 3 and validation and kg_text:
        sections.append('<Provenance>\n' + kg_text + '\n</Provenance>')
    if format_error:
        sections.append('<ResponseFeedback>\n' + _excerpt(format_error, error_chars) + '\n</ResponseFeedback>')
    sections.append('<RepairHistory>\n' + json.dumps(_history_view(history, history_mode, feedback_level),
                                                    ensure_ascii=False) + '\n</RepairHistory>')
    return '\n\n'.join(sections)


def fit_prompt(fixed: dict, files: dict, validation: dict | None, history: list[dict], *, preflight,
               format_error: str | None = None, feedback_level=DEFAULT_FEEDBACK_LEVEL, kg_views=None) -> dict:
    validate_feedback_level(feedback_level)
    policies = [('none', 6000)] if feedback_level == 0 else [('full', 6000), ('recent', 6000), ('none', 6000)]
    if feedback_level == 4 or format_error:
        policies.extend([('none', 1500), ('none', 400)])
    # Preserve the level-2 history and code budget. Reduce optional evidence first.
    views = kg_views if feedback_level == 3 and validation and kg_views else {}
    options = [(fixed, limit, text) for limit, text in [*views.items(), (0, '')]]
    if fixed.get('code_diagnostics'):
        options.append(({**fixed, 'code_diagnostics': ''}, 0, ''))
    for (mode, chars), (selected, limit, kg_text) in product(policies, options):
        prompt = build_prompt(selected, files, validation, history, format_error=format_error,
                              history_mode=mode, error_chars=chars, feedback_level=feedback_level, kg_text=kg_text)
        measured = preflight(prompt)
        context = measured['runtime']['context_length']
        budget = context - fixed.get('output_reserve_tokens', 8192) - fixed.get('template_margin_tokens', 1024)
        if measured['tokens'] <= budget:
            omissions = []
            if views and limit < max(views):
                omissions.append('kg_reduced' if limit else 'kg_omitted')
            if fixed.get('code_diagnostics') and not selected.get('code_diagnostics'):
                omissions.append('code_diagnostics_omitted')
            if feedback_level != 0 and mode != 'full':
                omissions.append('older_history')
            if feedback_level != 0 and mode == 'none':
                omissions.append('recent_history')
            if chars < 6000:
                label = 'failure_excerpts' if feedback_level == 4 else 'response_feedback'
                omissions.append(f'{label}_{chars}_characters')
            delta = 0
            if kg_text:
                # Tokenize an otherwise identical prompt with exactly the same history.
                baseline = build_prompt(fixed, files, validation, history, format_error=format_error,
                                        history_mode=mode, error_chars=chars, feedback_level=feedback_level)
                delta = measured['tokens'] - preflight(baseline)['tokens']
            return {'prompt': prompt, 'rendered_tokens': measured['tokens'], 'input_budget': budget,
                    'feedback_level': feedback_level, 'history_mode': mode, 'error_chars': chars,
                    'omissions': omissions, 'runtime': measured['runtime'],
                    **({'kg_limit': limit, 'kg_input_tokens': delta} if feedback_level == 3 else {})}
    raise ContextBudgetError(f'Mandatory input exceeds context budget: {measured["tokens"]} > {budget}/{context}. '
                             'PRD, interface, domain model and current code were preserved.')
