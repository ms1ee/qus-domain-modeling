"""Versioned PRD repair around the unchanged one-code-generation evaluator."""
from copy import deepcopy
import json
from pathlib import Path
import time

from artifacts import ArtifactIntegrityError, snapshot_hashes, write_json
from context import ContextBudgetError
from .schema import POLICY, SCHEMA_VERSION, NORMAL_STOPS, ResponseLimitError, validate_top_k, validate_scope, digest
from .regeneration import build_plan
from .sources import build_registry, index_prd
from .extract import extract_structure
from .graph import build_graph, write_graph
from .ranking import diagnose
from .runtime import collect_runtime, apply_runtime
from .requests import RequestLedger, infer_links, now
from .editing import build_edit_context, propose_prd_revision, canonical_prd
from .results import check_bundle, file_hash, summarize_kg_trial
from .relations import review_relations, attach_relations, with_relations


def editor_input(document, registry, diagnostic, validation, history, structure, domain, *, legacy=False):
    chosen = set(diagnostic.selected + diagnostic.conflict_partners)
    targets = {p['symbol_id'] for p in diagnostic.paths if p['requirement_id'] in chosen}
    return build_edit_context(document=document, registry=registry, diagnostic=diagnostic,
        validation=validation, history=history, legacy=legacy, artifacts={'domain_model':domain,
            'symbols':{sid:structure.symbols[sid] for sid in sorted(targets)}})


def promote_bundle(trial_dir, bundle, *, expected_active):
    root=Path(trial_dir)
    existing=json.loads((root/'active.json').read_text()) if (root/'active.json').exists() else None
    if existing!=expected_active:
        raise ArtifactIntegrityError('Active bundle changed during promotion')
    check_bundle(root,bundle)
    write_json(root/'active.json',bundle)


def run_kg_trial(llm, *, task, prd, use_modeling, run_dir, prd_name, nth, seed,
                 max_repairs, max_response_retries, top_k, code_generator, benchmark_dir, interface,
                 scored_items, regeneration_scope='full'):
    root,benchmark=Path(run_dir),Path(benchmark_dir)
    validate_top_k(top_k,3)
    scope=validate_scope(regeneration_scope,3)
    if root.is_symlink() or (root.exists() and any(root.iterdir())):
        raise FileExistsError('Trial directory must be fresh: '+str(root))
    root.mkdir(parents=True,exist_ok=True)
    started=time.monotonic()
    identity={'task':task,'prd':prd_name,'pipeline':'modeling' if use_modeling else 'direct',
              'iter':nth,'seed':seed,'feedback_level':3,'feedback_policy':POLICY,'repair_target':'prd','regeneration_scope':scope,
              'model':getattr(llm,'model_name',getattr(llm,'model_id',type(llm).__name__))}
    initial=root/'revisions/000'
    initial.mkdir(parents=True)
    (initial/'PRD.md').write_text(prd,encoding='utf-8')
    registry=build_registry(initial/'PRD.md',interface,benchmark/'src')
    write_json(root/'inputs.json',registry.to_dict())
    state={'identity':identity,'status':'running','phase':'initializing','started_at':now(),
           'feedback_policy':POLICY,'repair_policy':POLICY,'repair_target':'prd','kg_schema_version':SCHEMA_VERSION,
           'kg_top_k':top_k,'regeneration_scope':scope,'max_repairs':max_repairs,'max_response_retries':max_response_retries,
           'repairs_used':0,'prd_repairs_used':0,'active_revision':None,'best_revision':None,'rollback_count':0,
           'initial_passed':None,'best_passed':None,'final_passed':None,'latest_candidate_passed':None,
           'first_pass_round':None,'total':len(scored_items),'revisions':[],'history':[],
           'traceable_metric_count':None,'unresolved_link_count':None,'diagnosis_status':'not_needed',
           'settings':deepcopy(getattr(llm,'settings',{})),
           'input_hashes':{'benchmark':snapshot_hashes(benchmark),'registry':file_hash(root/'inputs.json')}}
    ledger=RequestLedger(root)
    active,best,validation=None,None,None
    docs={0:index_prd(prd,revision_id=0)}
    cache={}
    seen={docs[0].sha256}
    seen_canonical={digest(canonical_prd(prd))}

    def save():
        state.update(summarize_kg_trial(state,ledger))
        state['elapsed_seconds']=time.monotonic()-started
        state['updated_at']=now()
        write_json(root/'run.json',state)

    def guard():
        if snapshot_hashes(benchmark)!=state['input_hashes']['benchmark']:
            raise ArtifactIntegrityError('Benchmark changed during KG repair')
        if file_hash(root/'inputs.json')!=state['input_hashes']['registry']:
            raise ArtifactIntegrityError('Root evidence registry changed')
        if active:
            check_bundle(root,active)

    def publish_result():
        if active is not None:
            state.update(summarize_kg_trial(state,ledger))
            state['elapsed_seconds']=time.monotonic()-started
            state.update(failure_counts=validation.get('failure_counts',{}),all_passed=validation['all_passed'])
            # Child metrics describe one code sample; outer counters include every KG/PRD/code request.
            grading={k:validation[k] for k in ('passed','total','items','all_passed','failure_counts',
                                               'source_hash','input_hashes') if k in validation}
            excluded={'identity','revisions','history','settings','input_hashes','result_hash','pending_promotion'}
            result={**grading,**{k:v for k,v in state.items() if k not in excluded},**identity}
            write_json(root/'result.json',result)
            state['result_hash']=file_hash(root/'result.json')

    def finish(status,reason=None,error=None):
        state.update(status=status,phase='finished',stop_reason=reason,finished_at=now())
        if error is not None:
            state['error']=str(error)
        if status=='integrity_error':
            state['final_passed']=None
        else:
            publish_result()
        save()
        print(f'  [KG Trial] {status}; PRD repairs={state["prd_repairs_used"]}/{max_repairs}; '
              f'final={state["final_passed"]}/{state["total"]}',flush=True)
        return state

    def generate_revision(document,parent_revision,regeneration=None):
        nonlocal active,best,validation
        guard()
        revision=document.revision_id
        directory=root/f'revisions/{revision:03d}'
        directory.mkdir(parents=True,exist_ok=True)
        (directory/'PRD.md').write_text(document.text,encoding='utf-8')
        write_json(directory/'requirements.json',document.to_dict())
        entry={'revision_id':revision,'parent_revision':parent_revision,'prd_hash':document.sha256,
               'status':'running','started_at':now(),'request_start':len(ledger.entries())}
        if regeneration:
            entry['regenerated_files']=regeneration['plan']['files']
        state['revisions'].append(entry)
        state['phase']='generating_code'
        state['latest_candidate_passed']=None
        save()
        print(f'  [KG] Generate PRD revision {revision}; representative sample 1/1',flush=True)
        child=code_generator(llm,task,document.text,use_modeling,directory/'generation',
                  max_repairs=0,prd_name=prd_name,nth=nth,feedback_level=3,seed=seed,
                  max_response_retries=max_response_retries,request_ledger=ledger,
                  **({'regeneration':regeneration} if regeneration else {}))
        entry.update(request_end=len(ledger.entries()),finished_at=now())
        for key in ('status','passed','final_passed','evaluation_count','code_change_count','validation_seconds',
                    'evaluation_failure_counts'):
            entry[key]=child.get(key)
        guard()
        result_path=directory/'generation/result.json'
        if child['status'] not in NORMAL_STOPS:
            state['error']=child.get('error')
            state['failed_stage']='generating_code'
            return child['status']
        if not result_path.exists():
            return 'response_retry_limit'
        candidate=json.loads(result_path.read_text(encoding='utf-8'))
        bundle={'revision_id':revision,'parent_revision':parent_revision,'path':f'revisions/{revision:03d}',
                'prd_hash':document.sha256,'requirements_hash':file_hash(directory/'requirements.json'),
                'source_hash':candidate['source_hash'],'evaluation_hash':file_hash(result_path),
                'generation_inputs_hash':file_hash(directory/'generation/inputs.json'),
                'generation_state_hash':file_hash(directory/'generation/run.json'),
                'domain_hashes':{name:file_hash(directory/'generation'/name) for name in ('modeling.txt','modeling.json')
                                 if (directory/'generation'/name).exists()}}
        write_json(directory/'bundle.json',bundle)
        bundle['bundle_hash']=file_hash(directory/'bundle.json')
        entry['bundle_hash']=bundle['bundle_hash']
        state.update(latest_candidate_passed=candidate['passed'],total=candidate['total'])
        if revision==0:
            state['initial_passed']=candidate['passed']
        if best is None or candidate['passed']>state['best_passed']:
            best=bundle
            state.update(best_passed=candidate['passed'],best_revision=revision)
        chosen=bundle
        if candidate['passed']<state['best_passed']:
            chosen=best
            state['rollback_count']+=1
        state['pending_promotion']=chosen['revision_id']
        save()
        promote_bundle(root,chosen,expected_active=active)
        active=chosen
        validation=check_bundle(root,active)
        state.update(active_revision=active['revision_id'],source_hash=active['source_hash'],
                     final_passed=validation['passed'])
        if validation['all_passed'] and state['first_pass_round'] is None:
            state['first_pass_round']=revision
        state['history'].append({'revision':revision,'parent_revision':parent_revision,
              'passed':candidate['passed'],'total':candidate['total'],'active_revision':active['revision_id'],
              'active_passed':validation['passed'],'decision':'rollback' if chosen!=bundle else 'retained'})
        publish_result()
        state['pending_promotion']=None
        save()
        return 'passed' if validation['all_passed'] else None

    save()
    try:
        outcome=generate_revision(docs[0],None)
        if outcome:
            return finish(outcome,'initial_generation')
        while state['prd_repairs_used']<max_repairs:
            guard()
            document=docs[active['revision_id']]
            directory=root/active['path']
            state['phase']='diagnosing';save()
            if active['revision_id'] not in cache:
                state.update(diagnosis_status='incomplete', diagnosis_revision=document.revision_id,
                             traceable_metric_count=None, unresolved_link_count=None)
                save()
                structure=extract_structure(directory/'generation/src',benchmark/'evaluation',scored_items)
                record=collect_runtime(structure,validation,directory/'generation/src',
                                       benchmark/'evaluation',directory/'kg/runtime-reports')
                apply_runtime(structure,record)
                trace_file=directory/'kg/runtime.json'
                write_json(trace_file,record)
                metrics=list(structure.metrics.values())
                state['revisions'][document.revision_id]['runtime']={
                    'sha256':file_hash(trace_file),'seconds':record['elapsed_seconds'],
                    'command_count':len(record['commands'])}
                state.update(static_metric_count=sum(m['resolved'] for m in metrics),
                             runtime_metric_count=sum(bool(m.get('runtime_targets')) for m in metrics),
                             runtime_recovered_count=sum(not m['resolved'] and bool(m.get('runtime_targets'))
                                                         for m in metrics),reference_item_count=None)
                guard()
                save()
                print(f'  [KG] AST={state["static_metric_count"]} runtime={state["runtime_metric_count"]}'
                      f'/{len(metrics)} recovered={state["runtime_recovered_count"]}',flush=True)
                write_json(directory/'kg/structure.json', {'source_hash':structure.source_hash,
                    'metrics':structure.metrics, 'unresolved':structure.unresolved,
                    'statically_resolved_metric_count':sum(m['resolved'] for m in structure.metrics.values()),
                    'scored_metric_count':len(structure.metrics)})
                model_path=directory/'generation/modeling.json'
                if not model_path.exists():
                    model_path=directory/'generation/modeling.txt'
                domain=model_path.read_text(encoding='utf-8') if model_path.exists() else ''
                review={}
                state['revisions'][document.revision_id]['review']=review
                links=infer_links(llm,document=document,structure=structure,domain_model=domain,
                    registry=registry,ledger=ledger,max_response_retries=max_response_retries,
                    output_dir=directory/'kg/link-requests',review=review)
                guard()
                graph=build_graph(document,structure,domain,links,review=review)
                diagnostic=diagnose(graph,{**validation,'prd_hash':document.sha256},top_k=top_k)
                write_json(directory/'kg/spectrum.json',diagnostic.observations)
                write_json(directory/'kg/ranking.json',diagnostic.to_dict())
                state['phase']='reviewing_relations'
                save()
                relations,stats=review_relations(llm,document=document,diagnostic=diagnostic,
                    ledger=ledger,max_response_retries=max_response_retries,output_dir=directory/'kg/relations')
                guard()
                state['revisions'][document.revision_id]['relations']=stats
                attach_relations(graph.graph,document,relations)
                write_graph(graph,directory/'kg/graph.json')
                cache[active['revision_id']]=(diagnostic,structure,domain,review,relations)
            diagnostic,structure,domain,review,relations=cache[active['revision_id']]
            state.update(diagnosis_status=review['status'], diagnosis_revision=document.revision_id,
                         traceable_metric_count=sum(o['usable'] for o in diagnostic.observations.values()),
                         unresolved_link_count=len(structure.unresolved))
            print(f'  [KG] {review["status"]} revision={document.revision_id} '
                  f'selected={len(diagnostic.selected)} withheld={len(diagnostic.withheld_targets)} '
                  f'unresolved={len(review["unresolved_candidates"])}', flush=True)
            if not diagnostic.selected:
                reason = 'unresolved_edit_targets' if diagnostic.withheld_targets else 'no_traceable_failed_requirement'
                return finish('no_supported_prd_repair',reason)
            context=editor_input(document,registry,diagnostic,validation,state['history'],structure,domain)
            context=with_relations(context,relations)
            state['reference_item_count']=len(context['reference_items'])
            write_json(directory/'kg/feedback.json',context)
            attempt_dir=root/f'repair_attempts/{state["prd_repairs_used"]:03d}'
            state['phase']='editing_prd';save()
            decision=propose_prd_revision(llm,context=context,document=document,registry=registry,
                diagnostic=diagnostic,seen_prd_hashes=seen,ledger=ledger,max_response_retries=max_response_retries,
                output_dir=attempt_dir,seen_canonical_hashes=seen_canonical)
            guard()
            if not decision.accepted:
                if decision.status=='response_retry_limit':
                    state['failed_stage']='prd_edit'
                return finish(decision.status,decision.reason)
            parent=active['revision_id']
            regeneration=None
            if scope=='affected':
                plan=build_plan(decision.edits,diagnostic,structure,
                                {p for p in state['input_hashes']['benchmark'] if p.startswith('src/')})
                write_json(attempt_dir/'regeneration.json',plan)
                if plan['unmapped'] or not plan['files']:
                    state['unmapped_regeneration_targets']=plan['unmapped']
                    return finish('no_supported_prd_repair','no_verified_regeneration_scope')
                regeneration={'plan':plan,'parent_src':directory/'generation/src'}
                print('[KG] Regenerate only '+', '.join(plan['files']),flush=True)
            document=decision.document
            document.revision_id=len(state['revisions'])
            docs[document.revision_id]=document
            seen.add(document.sha256)
            seen_canonical.add(digest(canonical_prd(document.text)))
            state['prd_repairs_used']+=1
            state['repairs_used']=state['prd_repairs_used']
            state['history'].append({'revision':document.revision_id,'parent_revision':parent,
                'changed_items':[e['target_id'] for e in decision.edits],
                'changes':[{'target_id':e['target_id'],'new_text':e['new_text']} for e in decision.edits],
                'decision':'grounded_edit_accepted'})
            outcome=generate_revision(document,parent,regeneration)
            if outcome:
                return finish(outcome,'candidate_generation')
        return finish('repair_limit','prd_repair_budget_exhausted')
    except ResponseLimitError as error:
        state['failed_stage']=error.stage
        return finish('response_retry_limit',str(error))
    except BaseException as error:
        state['failed_stage']=state['phase']
        status=('interrupted' if isinstance(error,(KeyboardInterrupt,SystemExit)) else
                'integrity_error' if isinstance(error,ArtifactIntegrityError) else
                'context_limit' if isinstance(error,ContextBudgetError) else
                'api_error' if hasattr(error,'kg_request_stage') else 'kg_error')
        finish(status,error=error)
        if isinstance(error,(KeyboardInterrupt,SystemExit)):
            raise
        return state
