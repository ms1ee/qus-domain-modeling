"""Read-only integrity checking and accounting for outer PRD trials."""
from collections import Counter
import hashlib
import json
from pathlib import Path

from artifacts import ArtifactIntegrityError, snapshot_hashes, source_digest
from telemetry import usage_totals
from .schema import POLICY

SUMMARY_FIELDS = ['feedback_policy','repair_target','kg_schema_version','kg_top_k','active_revision',
    'latest_candidate_passed','prd_revision_count','prd_repairs_used','grounding_rejection_count',
    'kg_request_count','prd_edit_request_count','prd_verify_request_count','kg_seconds','prd_edit_seconds',
    'prd_verify_seconds','traceable_metric_count','unresolved_link_count','stop_reason','failed_stage','stage_usage']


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
    result.update(model_request_count=len(entries),
        response_rejection_count=sum(r.get('status') not in ('complete','started','api_error') for r in entries),
        response_retry_count=sum(r.get('retry',0)>0 for r in entries),
        grounding_rejection_count=sum(r.get('status')=='evidence_rejected' for r in entries),
        llm_seconds=sum(r.get('llm_seconds') or 0 for r in entries))
    stage_usage = {}
    for purpose,prefix in [('code_generation','code'),('domain_generation','modeling'),('kg_link','kg'),
                            ('prd_edit','prd_edit'),('prd_verify','prd_verify')]:
        rows = [r for r in entries if r['purpose']==purpose]
        result[prefix+'_request_count'] = len(rows)
        result[prefix+'_seconds'] = sum(r.get('llm_seconds') or 0 for r in rows)
        stage_usage[purpose] = usage_totals([r.get('usage') or {} for r in rows])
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


def check_bundle(trial_dir, bundle):
    root = Path(trial_dir)
    expected = f'revisions/{bundle["revision_id"]:03d}'
    if bundle['path'] != expected:
        raise ArtifactIntegrityError('Invalid revision bundle path')
    directory = root / expected
    for path in (root/'revisions',directory,directory/'generation'):
        if path.is_symlink():
            raise ArtifactIntegrityError('Symlink in revision path')
    gen = directory/'generation'
    if (file_hash(directory/'PRD.md')!=bundle['prd_hash'] or
            file_hash(directory/'requirements.json')!=bundle['requirements_hash'] or
            source_digest(snapshot_hashes(gen/'src'))!=bundle['source_hash'] or
            file_hash(gen/'result.json')!=bundle['evaluation_hash']):
        raise ArtifactIntegrityError('Revision PRD/code/evaluation differs from its recorded bundle')
    actual_domain = {name:file_hash(gen/name) for name in ('modeling.txt','modeling.json') if (gen/name).exists()}
    if actual_domain != bundle['domain_hashes']:
        raise ArtifactIntegrityError('Domain model differs from the active PRD bundle')
    validation = json.loads((gen/'result.json').read_text(encoding='utf-8'))
    if validation['source_hash']!=bundle['source_hash']:
        raise ArtifactIntegrityError('Bundle evaluation is stale')
    return validation


def read_kg_result(trial_dir, *, benchmark_dir=None):
    from config import BENCHMARK_DIR
    root=Path(trial_dir)
    state=json.loads((root/'run.json').read_text(encoding='utf-8'))
    row={**state,**state['identity'],'passed':None,'final_passed':None,'items':{}}
    for key in ('rounds','revisions','history','identity','settings','input_hashes'):
        row.pop(key,None)
    try:
        benchmark=Path(benchmark_dir) if benchmark_dir is not None else Path(BENCHMARK_DIR)/state['identity']['task']
        if snapshot_hashes(benchmark)!=state['input_hashes']['benchmark']:
            raise ArtifactIntegrityError('Benchmark inputs changed')
        if file_hash(root/'inputs.json')!=state['input_hashes']['registry']:
            raise ArtifactIntegrityError('Input evidence registry changed')
        if state.get('pending_promotion') is not None:
            raise ArtifactIntegrityError('Incomplete bundle promotion; no mixed result is valid')
        if state.get('active_revision') is None:
            if state.get('final_passed') is not None or (root/'active.json').exists():
                raise ArtifactIntegrityError('Score/pointer exists without an active revision')
            return row
        bundle=json.loads((root/'active.json').read_text(encoding='utf-8'))
        if bundle['revision_id']!=state['active_revision']:
            raise ArtifactIntegrityError('Active pointer and trial state disagree')
        validation=check_bundle(root,bundle)
        saved=json.loads((root/'result.json').read_text(encoding='utf-8'))
        if (file_hash(root/'result.json')!=state.get('result_hash') or
                saved.get('active_revision')!=bundle['revision_id'] or
                saved['source_hash']!=bundle['source_hash'] or
                saved['passed']!=validation['passed'] or state['final_passed']!=validation['passed'] or
                saved['items']!=validation['items'] or saved['total']!=validation['total'] or
                validation['input_hashes']!=state['input_hashes']['benchmark'] or
                any(saved.get(k)!=v for k,v in state['identity'].items()) or
                any(validation.get(k)!=v for k,v in state['identity'].items()
                    if k not in ('feedback_policy','repair_target'))):
            raise ArtifactIntegrityError('Saved evaluation and active bundle disagree')
        if state['status']=='passed' and not validation['all_passed']:
            raise ArtifactIntegrityError('Passed status lacks an all-passed evaluation')
        row.update(passed=validation['passed'],final_passed=validation['passed'],items=validation['items'],
                   all_passed=validation['all_passed'],failure_counts=validation.get('failure_counts',{}))
        if state['status']=='integrity_error':
            row.update(passed=None,final_passed=None,items={},all_passed=False)
    except (OSError,ValueError,KeyError,TypeError,ArtifactIntegrityError) as error:
        row.update(status='integrity_error',passed=None,final_passed=None,items={},all_passed=False,error=str(error))
    return row
