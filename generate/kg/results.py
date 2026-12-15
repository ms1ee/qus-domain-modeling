"""Read-only integrity checking and accounting for outer PRD trials."""
from collections import Counter
import hashlib
import json
from pathlib import Path

from artifacts import ArtifactIntegrityError, snapshot_hashes, source_digest
from telemetry import usage_totals
from .schema import RELATION_POLICIES, POLICY

SUMMARY_FIELDS = ['feedback_policy','repair_target','kg_schema_version','kg_top_k','regeneration_scope','active_revision',
    'latest_candidate_passed','prd_revision_count','prd_repairs_used','grounding_rejection_count',
    'kg_request_count','kg_link_request_count','kg_conflict_request_count',
    'kg_relation_request_count','kg_relation_seconds','relation_candidate_count',
    'relation_linked_count','relation_uncertain_count','relation_unresolved_count',
    'prd_edit_request_count','prd_verify_request_count','prd_verify_recheck_count','prd_verify_subset_count',
    'prd_citation_request_count','prd_citation_seconds',
    'kg_seconds','kg_link_seconds','kg_conflict_seconds','prd_edit_seconds',
    'prd_verify_seconds','traceable_metric_count','unresolved_link_count','stop_reason','failed_stage','stage_usage',
    'json_recovery_count','duplicate_response_count','diagnosis_status','diagnosis_revision',
    'prd_normalized_count','prd_duplicate_count','prd_format_rejection_count',
    'prd_citation_rejection_count','prd_semantic_rejection_count','prd_policy_rejection_count',
    'conflict_recheck_count','conflict_recheck_positive_count',
    'traceable_metric_ratio','unresolved_count','unresolved_rate','prd_edit_proposal_count',
    'prd_edit_accepted_count','prd_repair_acceptance_rate','pass_rate_improvement_pp',
    'candidate_pass_rate_change_pp','static_metric_count','runtime_metric_count',
    'runtime_recovered_count','runtime_seconds','runtime_command_count','reference_item_count']
PAIR_COUNTS = ('total', 'reviewed', 'uncertain', 'unresolved')
PAIR_PHASES = ('conflict', 'mapping')
SUMMARY_FIELDS += [phase + '_' + key for phase in PAIR_PHASES for key in
                   ('candidate_count','reviewed_count','uncertain_count','unresolved_count',
                    'review_coverage','unresolved_rate')]


def _review_totals(state, entries):
    """Sum candidates once per diagnosed PRD revision, including cached rollback targets only once."""
    revisions = state.get('revisions', [])
    reviews = [r['review'] for r in revisions if r.get('review')]
    result = {}
    total = unresolved = 0
    has_stage = False
    for phase in PAIR_PHASES:
        stages = [review[phase] for review in reviews if phase in review]
        has_stage |= bool(stages)
        counts = {key: sum(stage[key] for stage in stages) for key in PAIR_COUNTS}
        n = counts['total']
        for key, value in counts.items():
            name = 'candidate' if key == 'total' else key
            result[f'{phase}_{name}_count'] = value if stages else None
        result[phase + '_review_coverage'] = counts['reviewed'] / n if n else None
        result[phase + '_unresolved_rate'] = counts['unresolved'] / n if n else None
        total += n
        unresolved += counts['unresolved']
    proposals = sum(bool(r.get('prd_edit_proposal')) for r in entries)
    accepted = sum(bool(r.get('prd_edit_accepted')) for r in entries)
    traceable, metrics = state.get('traceable_metric_count'), state.get('total')
    initial, final = state.get('initial_passed'), state.get('final_passed')
    latest = state.get('latest_candidate_passed')
    regenerated = any(r.get('bundle_hash') for r in revisions[1:]) and metrics and initial is not None
    result.update(
        unresolved_count=unresolved if has_stage else None,
        unresolved_rate=unresolved / total if total else None,
        traceable_metric_ratio=traceable / metrics if traceable is not None and metrics else None,
        prd_edit_proposal_count=proposals, prd_edit_accepted_count=accepted,
        prd_repair_acceptance_rate=accepted / proposals if proposals else None,
        pass_rate_improvement_pp=100 * (final - initial) / metrics if regenerated and final is not None else None,
        candidate_pass_rate_change_pp=100 * (latest - initial) / metrics
            if regenerated and final is not None and latest is not None else None)
    return result


def file_hash(path):
    path = Path(path)
    if path.is_symlink():
        raise ArtifactIntegrityError('Symlink in KG artifacts')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def feedback_policy_for_result(row):
    if row.get('feedback_policy'):
        return row['feedback_policy']
    return 'legacy-detailed-feedback-v1' if row.get('feedback_level') == 3 else 'code-feedback-v1'


def summarize_kg_trial(state, ledger):
    entries = ledger.entries()
    result = usage_totals([r.get('usage') or {} for r in entries])
    if state.get('feedback_policy', POLICY) in ('kg-prd-repair-v14','kg-prd-repair-v15', *RELATION_POLICIES):
        edits = [r for r in entries if r['purpose']=='prd_edit']
        phases = [r.get('review',{}).get('conflict',{}) for r in state.get('revisions',[])]
        result.update(prd_normalized_count=sum(bool(r.get('prd_normalized')) for r in edits),
                      prd_duplicate_count=sum(bool(r.get('duplicate_of')) for r in edits),
                      prd_format_rejection_count=sum(r.get('status')=='format_error' for r in edits),
                      conflict_recheck_count=sum(p.get('rechecked',0) for p in phases),
                      conflict_recheck_positive_count=sum(p.get('recheck_conflicts',0) for p in phases))
        for kind in ('citation','semantic','policy'):
            result[f'prd_{kind}_rejection_count'] = sum(
                r.get('rejection_kind')==kind and r.get('status') in ('evidence_rejected','policy_rejected')
                for r in edits)
    if state.get('feedback_policy', POLICY) in ('kg-prd-repair-v11', 'kg-prd-repair-v12', 'kg-prd-repair-v13',
                                               'kg-prd-repair-v14','kg-prd-repair-v15', *RELATION_POLICIES):
        result.update(_review_totals(state, entries))
        traces = [r['runtime'] for r in state.get('revisions',[]) if 'runtime' in r]
        if traces:
            result.update(runtime_seconds=sum(t['seconds'] for t in traces),
                          runtime_command_count=sum(t['command_count'] for t in traces))
        result.update(json_recovery_count=sum(bool(r.get('json_recovered')) for r in entries),
                      duplicate_response_count=sum(bool(r.get('duplicate_of')) for r in entries))
    result.update(model_request_count=len(entries),
        response_rejection_count=sum(r.get('status') not in ('complete','started','api_error') for r in entries),
        response_retry_count=sum(r.get('retry',0)>0 for r in entries),
        grounding_rejection_count=sum(r.get('status')=='evidence_rejected' for r in entries),
        llm_seconds=sum(r.get('llm_seconds') or 0 for r in entries))
    stage_usage = {}
    for purpose,prefix in [('code_generation','code'),('domain_generation','modeling'),
                            ('kg_link','kg_link'),('kg_conflict','kg_conflict'),
                            ('prd_edit','prd_edit'),('prd_verify','prd_verify')]:
        rows = [r for r in entries if r['purpose']==purpose]
        result[prefix+'_request_count'] = len(rows)
        result[prefix+'_seconds'] = sum(r.get('llm_seconds') or 0 for r in rows)
        stage_usage[purpose] = usage_totals([r.get('usage') or {} for r in rows])
    if state.get('feedback_policy', POLICY)==POLICY:
        calls=[r for r in entries if r['purpose']=='prd_citation']
        result['prd_citation_request_count']=len(calls)
        result['prd_citation_seconds']=sum(r.get('llm_seconds') or 0 for r in calls)
        stage_usage['prd_citation']=usage_totals([r.get('usage') or {} for r in calls])
    if state.get('feedback_policy', POLICY) in ('kg-prd-repair-v18',POLICY):
        for action in ('recheck','subset'):
            result['prd_verify_'+action+'_count'] = sum(
                r['purpose']=='prd_verify' and r.get('verify_action')==action for r in entries)
    if state.get('feedback_policy', POLICY) in RELATION_POLICIES:
        calls = [r for r in entries if r['purpose']=='kg_relation']
        result['kg_relation_request_count'] = len(calls)
        result['kg_relation_seconds'] = sum(r.get('llm_seconds') or 0 for r in calls)
        stage_usage['kg_relation'] = usage_totals([r.get('usage') or {} for r in calls])
        phases = [r['relations'] for r in state.get('revisions',[]) if 'relations' in r]
        for key in ('candidate','linked','uncertain','unresolved'):
            result['relation_'+key+'_count'] = sum(p[key] for p in phases) if phases else None
    for suffix in ('request_count','seconds'):
        result['kg_'+suffix] = sum(result.get('kg_'+stage+'_'+suffix,0)
                                   for stage in ('link','conflict','relation'))
    result['stage_usage'] = stage_usage
    revisions = state.get('revisions',[])
    for field in ('evaluation_count','code_change_count','validation_seconds'):
        result[field] = sum(r.get(field) or 0 for r in revisions)
    counts = Counter()
    for revision in revisions:
        counts.update(revision.get('evaluation_failure_counts',{}))
    result['evaluation_failure_counts'] = dict(counts)
    result['prd_revision_count'] = len(revisions)
    return result


def check_bundle(trial_dir, bundle, *, state=None):
    root = Path(trial_dir)
    expected = f'revisions/{bundle["revision_id"]:03d}'
    if bundle['path'] != expected:
        raise ArtifactIntegrityError('Invalid revision bundle path')
    directory = root / expected
    for path in (root/'revisions',directory,directory/'generation'):
        if path.is_symlink():
            raise ArtifactIntegrityError('Symlink in revision path')
    gen = directory/'generation'
    staged_path=directory/'bundle.json'
    staged=json.loads(staged_path.read_text(encoding='utf-8'))
    if (file_hash(staged_path)!=bundle.get('bundle_hash') or
            staged!={k:v for k,v in bundle.items() if k!='bundle_hash'}):
        raise ArtifactIntegrityError('Active pointer differs from the immutable staged bundle')
    if state is None:
        state=json.loads((root/'run.json').read_text(encoding='utf-8'))
    entries=[r for r in state['revisions'] if r['revision_id']==bundle['revision_id']]
    if (len(entries)!=1 or entries[0].get('bundle_hash')!=bundle['bundle_hash'] or
            entries[0]['prd_hash']!=bundle['prd_hash'] or
            entries[0]['parent_revision']!=bundle['parent_revision']):
        raise ArtifactIntegrityError('Revision bundle differs from its parent trial record')
    if (file_hash(directory/'PRD.md')!=bundle['prd_hash'] or
            file_hash(directory/'requirements.json')!=bundle['requirements_hash'] or
            source_digest(snapshot_hashes(gen/'src'))!=bundle['source_hash'] or
            file_hash(gen/'result.json')!=bundle['evaluation_hash'] or
            file_hash(gen/'inputs.json')!=bundle['generation_inputs_hash'] or
            file_hash(gen/'run.json')!=bundle['generation_state_hash']):
        raise ArtifactIntegrityError('Revision PRD/code/evaluation differs from its recorded bundle')
    actual_domain = {name:file_hash(gen/name) for name in ('modeling.txt','modeling.json') if (gen/name).exists()}
    if actual_domain != bundle['domain_hashes']:
        raise ArtifactIntegrityError('Domain model differs from the active PRD bundle')
    prd=(directory/'PRD.md').read_text(encoding='utf-8')
    indexed=json.loads((directory/'requirements.json').read_text(encoding='utf-8'))
    fixed=json.loads((gen/'inputs.json').read_text(encoding='utf-8'))
    child=json.loads((gen/'run.json').read_text(encoding='utf-8'))
    registry=json.loads((root/'inputs.json').read_text(encoding='utf-8'))
    if (indexed.get('text')!=prd or indexed.get('sha256')!=bundle['prd_hash'] or
            indexed.get('revision_id')!=bundle['revision_id'] or fixed.get('prd')!=prd or
            fixed.get('interface')!=registry['sources']['interface']['text'] or
            child['input_hashes']['fixed_artifacts']!={'inputs.json':bundle['generation_inputs_hash'],**actual_domain} or
            child['input_hashes']['benchmark']!=state['input_hashes']['benchmark'] or
            fixed.get('provided_files')!={k:v for k,v in state['input_hashes']['benchmark'].items() if k.startswith('src/')}):
        raise ArtifactIntegrityError('Generation inputs, PRD index and root evidence disagree')
    if state.get('regeneration_scope')!=state['identity'].get('regeneration_scope'):
        raise ArtifactIntegrityError('Mismatch in recorded regeneration scope')
    parent=bundle['parent_revision']
    if state.get('regeneration_scope')=='affected' and parent is not None:
        from .regeneration import check_preserved
        plan=fixed.get('regeneration')
        if not plan or plan['files']!=entries[0].get('regenerated_files') or not 0<=parent<bundle['revision_id']:
            raise ArtifactIntegrityError('Missing or inconsistent regeneration plan')
        check_preserved(plan,snapshot_hashes(root/f'revisions/{parent:03d}/generation/src'),
                        snapshot_hashes(gen/'src'),set(fixed['provided_files']))
    elif 'regeneration' in fixed:
        raise ArtifactIntegrityError('Unexpected partial regeneration')
    if state['identity']['pipeline']=='modeling':
        if 'modeling.txt' not in actual_domain:
            raise ArtifactIntegrityError('Modeling bundle has no domain artifact')
        domain=(json.dumps(json.loads((gen/'modeling.json').read_text()),indent=2)
                if 'modeling.json' in actual_domain else (gen/'modeling.txt').read_text().strip())
    else:
        domain=''
        if actual_domain:
            raise ArtifactIntegrityError('Direct bundle unexpectedly contains a domain model')
    if fixed.get('domain_model')!=domain:
        raise ArtifactIntegrityError('Code generation used a different domain model')
    validation = json.loads((gen/'result.json').read_text(encoding='utf-8'))
    if validation['source_hash']!=bundle['source_hash']:
        raise ArtifactIntegrityError('Bundle evaluation is stale')
    return validation


def read_kg_result(trial_dir, *, benchmark_dir=None):
    from config import BENCHMARK_DIR
    from .requests import RequestLedger
    root=Path(trial_dir)
    state=json.loads((root/'run.json').read_text(encoding='utf-8'))
    row={**state,**state['identity'],'passed':None,'final_passed':None,'items':{},'all_passed':False}
    for key in ('rounds','revisions','history','identity','settings','input_hashes'):
        row.pop(key,None)
    try:
        # Replay durable starts/finishes even when the process stopped before its next outer checkpoint.
        row.update(summarize_kg_trial(state,RequestLedger(root)))
        benchmark=Path(benchmark_dir) if benchmark_dir is not None else Path(BENCHMARK_DIR)/state['identity']['task']
        if snapshot_hashes(benchmark)!=state['input_hashes']['benchmark']:
            raise ArtifactIntegrityError('Benchmark inputs changed')
        if file_hash(root/'inputs.json')!=state['input_hashes']['registry']:
            raise ArtifactIntegrityError('Input evidence registry changed')
        if state.get('pending_promotion') is not None:
            raise ArtifactIntegrityError('Incomplete bundle promotion; no mixed result is valid')
        if state.get('active_revision') is None:
            if (state.get('final_passed') is not None or (root/'active.json').exists() or
                    (root/'result.json').exists() or
                    state['status'] in ('passed','repair_limit','no_supported_prd_repair')):
                raise ArtifactIntegrityError('Score/pointer exists without an active revision')
            return row
        bundle=json.loads((root/'active.json').read_text(encoding='utf-8'))
        if bundle['revision_id']!=state['active_revision']:
            raise ArtifactIntegrityError('Active pointer and trial state disagree')
        validation=check_bundle(root,bundle,state=state)
        saved=json.loads((root/'result.json').read_text(encoding='utf-8'))
        if (file_hash(root/'result.json')!=state.get('result_hash') or
                saved.get('active_revision')!=bundle['revision_id'] or
                saved['source_hash']!=bundle['source_hash'] or
                saved['passed']!=validation['passed'] or state['final_passed']!=validation['passed'] or
                saved['items']!=validation['items'] or saved['total']!=validation['total'] or
                validation['input_hashes']!=state['input_hashes']['benchmark'] or
                any(saved.get(k)!=v for k,v in state['identity'].items()) or
                any(validation.get(k)!=v for k,v in state['identity'].items()
                    if k not in ('feedback_policy','repair_target','regeneration_scope'))):
            raise ArtifactIntegrityError('Saved evaluation and active bundle disagree')
        if state['status']=='passed' and not validation['all_passed']:
            raise ArtifactIntegrityError('Passed status lacks an all-passed evaluation')
        row.update(passed=validation['passed'],final_passed=validation['passed'],items=validation['items'],
                   all_passed=validation['all_passed'],failure_counts=validation.get('failure_counts',{}))
        if state['status']=='integrity_error':
            row.update(passed=None,final_passed=None,items={},all_passed=False)
    except (OSError,ValueError,KeyError,TypeError,ArtifactIntegrityError) as error:
        row.update(status='integrity_error',passed=None,final_passed=None,items={},all_passed=False,error=str(error))
    if row['status']=='integrity_error':
        row.update(pass_rate_improvement_pp=None, candidate_pass_rate_change_pp=None)
    return row
