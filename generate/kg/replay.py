"""Isolated one-step check using an existing initial KG. Never publish it as a fresh trial."""
from dataclasses import dataclass
import json
from pathlib import Path
import time

from artifacts import ArtifactIntegrityError, snapshot_hashes, source_digest, write_json
from .controller import editor_input
from .editing import prepare_edit_request, propose_prd_revision
from .extract import extract_structure
from .graph import build_graph, graph_record
from .ranking import diagnose
from .requests import RequestLedger, now
from .results import check_bundle, read_kg_result, summarize_kg_trial
from .schema import POLICY, Diagnostic, PRDDocument, SourceRegistry
from .sources import build_registry, index_prd


@dataclass
class SavedDiagnosis:
    root: Path
    benchmark: Path
    hashes: dict
    state: dict
    document: PRDDocument
    registry: SourceRegistry
    diagnostic: Diagnostic
    context: dict

    def check_unchanged(self):
        if (snapshot_hashes(self.root) != self.hashes or
                snapshot_hashes(self.benchmark) != self.state['input_hashes']['benchmark']):
            raise ArtifactIntegrityError('Source trial or benchmark changed during replay')


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def _match(path, actual):
    if _read(path) != actual:
        raise ArtifactIntegrityError(f'Artifact does not match replay inputs: {path.name}')


def load_diagnosis(root, *, benchmark, interface, scored_items):
    """Rebuild static paths and ranks from the saved judgments without new LLM calls."""
    root, benchmark = Path(root).resolve(), Path(benchmark).resolve()
    hashes = snapshot_hashes(root)
    state = _read(root/'run.json')
    identity = state['identity']
    if (state['status'] == 'running' or state['feedback_policy'] not in ('kg-prd-repair-v11', POLICY)
            or identity['feedback_level'] != 3 or identity['task'] != benchmark.name
            or state['active_revision'] != 0 or len(state['revisions']) != 1
            or state['diagnosis_revision'] != 0 or state['diagnosis_status'] not in ('complete','partial')):
        raise ArtifactIntegrityError('Expected a stopped trial with its initial reviewed KG and active code')
    row = read_kg_result(root, benchmark_dir=benchmark)
    if row['status'] == 'integrity_error' or row['passed'] is None or row['all_passed']:
        raise ArtifactIntegrityError('Expected a verified initial bundle with failing tests')
    validation = check_bundle(root, _read(root/'active.json'), state=state)
    rev = root/'revisions/000'
    kg = rev/'kg'
    prd = benchmark/(identity['prd']+'_PRD.md')
    if prd.parent != benchmark or not prd.is_file():
        raise ArtifactIntegrityError('Unknown PRD variant')
    document = index_prd(prd.read_text(encoding='utf-8'), revision_id=0)
    registry = build_registry(prd, interface, benchmark/'src')
    _match(root/'inputs.json', registry.to_dict())
    _match(rev/'requirements.json', document.to_dict())
    structure = extract_structure(rev/'generation/src', benchmark/'evaluation', scored_items)
    domain_file = rev/'generation/modeling.json'
    if not domain_file.exists():
        domain_file = rev/'generation/modeling.txt'
    domain = domain_file.read_text(encoding='utf-8') if domain_file.exists() else ''
    review = state['revisions'][0]['review']
    _match(kg/'link-requests/status.json', review)
    _match(kg/'link-requests/unresolved.json', review['unresolved_candidates'])
    graph = build_graph(document, structure, domain, _read(kg/'link-requests/links.json'), review=review)
    _match(kg/'graph.json', graph_record(graph))
    diagnostic = diagnose(graph, {**validation,'prd_hash':document.sha256}, top_k=state['kg_top_k'])
    _match(kg/'ranking.json', diagnostic.to_dict())
    _match(kg/'spectrum.json', diagnostic.observations)
    if not diagnostic.selected:
        raise ArtifactIntegrityError('No eligible edit target')
    history = [{'revision':0, 'parent_revision':None, 'passed':row['passed'], 'total':validation['total'],
                'active_revision':0, 'active_passed':row['passed'], 'decision':'retained'}]
    context = editor_input(document, registry, diagnostic, validation, history, structure, domain)
    _match(kg/'feedback.json', context)
    result = SavedDiagnosis(root, benchmark, hashes, state, document, registry, diagnostic, context)
    result.check_unchanged()
    return result


def _profile(settings):
    runtime = {k:v for k,v in settings.get('runtime', {}).items()
               if k not in ('identifier','instance_reference')}
    return {**settings, 'runtime':runtime}


def replay_edit(source, destination, llm, *, code_generator, measure_only=False):
    destination = Path(destination).resolve()
    if any(destination.is_relative_to(p) for p in (source.root, source.benchmark)):
        raise ValueError('A replay needs an independent output directory')
    state = source.state
    identity = state['identity']
    name = getattr(llm, 'model_name', getattr(llm, 'model_id', type(llm).__name__))
    if name != identity['model'] or _profile(llm.settings) != _profile(state['settings']):
        raise ValueError('Replay model or settings differ from the archived trial')
    source.check_unchanged()
    destination.mkdir(parents=True, exist_ok=False)
    ledger = RequestLedger(destination)
    generated = []
    output = destination/'repair_attempts/000'
    started = time.monotonic()
    initial = source.context['validation']['passed']
    report = {'mode':'kg_edit_replay', 'policy':POLICY, 'started_at':now(),
              'source':str(source.root), 'source_hash':source_digest(source.hashes),
              'source_identity':identity, 'settings':llm.settings, 'measure_only':measure_only,
              'initial_passed':initial, 'total':source.context['validation']['total'],
              'final_passed':initial, 'candidate_passed':None, 'status':'running'}
    write_json(destination/'replay.json', report)
    try:
        if measure_only:
            prepare_edit_request(llm, source.context, '', output/'context-0.json')
            report.update(status='measured')
            return report
        decision = propose_prd_revision(llm, context=source.context, document=source.document,
            registry=source.registry, diagnostic=source.diagnostic, seen_prd_hashes={source.document.sha256},
            ledger=ledger, max_response_retries=state['max_response_retries'], output_dir=output)
        source.check_unchanged()
        report.update(edit_reason=decision.reason, accepted=decision.accepted)
        if not decision.accepted:
            report['status'] = decision.status
            return report
        directory = destination/'revisions/001'
        directory.mkdir(parents=True)
        (directory/'PRD.md').write_text(decision.document.text, encoding='utf-8')
        write_json(directory/'requirements.json', decision.document.to_dict())
        generated.append({})
        child = code_generator(llm, identity['task'], decision.document.text, identity['pipeline']=='modeling',
            directory/'generation', max_repairs=0, prd_name=identity['prd'], nth=identity['iter'],
            feedback_level=3, seed=identity['seed'], max_response_retries=state['max_response_retries'],
            request_ledger=ledger)
        generated[0] = child
        candidate = child.get('final_passed')
        report.update(status=child['status'], candidate_passed=candidate)
        if candidate is not None:
            report.update(final_passed=max(candidate, initial), rollback=candidate < initial)
        return report
    except BaseException as error:
        report.update(status='error',error=str(error))
        raise
    finally:
        report.update(usage=summarize_kg_trial({'revisions':generated}, ledger),
                      elapsed_seconds=time.monotonic()-started, finished_at=now())
        try:
            source.check_unchanged()
            report['source_unchanged'] = True
        except ArtifactIntegrityError:
            report.update(status='integrity_error',source_unchanged=False,final_passed=None)
            raise
        finally:
            write_json(destination/'replay.json', report)
