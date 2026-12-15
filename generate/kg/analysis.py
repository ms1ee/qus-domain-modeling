"""Post-batch diagnostics only. This module is not imported by any generation stage."""
import ast
from collections import defaultdict
from datetime import datetime
import csv
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

from artifacts import snapshot_hashes, write_json
from telemetry import failure_category, usage_totals
from .contracts import inspect_interface
from .results import check_bundle
from .schema import NORMAL_STOPS


def _load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def _rates(old, new, total):
    """Pair revisions against their initial code. None denotes an unavailable comparison."""
    paired=old is not None and new is not None
    fixed=len(new-old) if paired else None
    regressed=len(old-new) if paired else None
    return {'pass_rate':len(new)/total if total and new is not None else None,
            'fixed':fixed, 'regressed':regressed,
            'fix_rate':fixed/(total-len(old)) if paired and total>len(old) else None,
            'regression_rate':regressed/len(old) if paired and old else None}


def compare_scores(initial, candidate, *, baseline=False):
    """Report transitions even if gains and losses cancel out."""
    def items(score):
        return {m for m,v in score['items'].items() if v['status']=='pass'}
    before, after = items(initial),items(candidate)
    commands = [(m,i) for m,entry in candidate['items'].items() for i in range(len(entry['cases']))]
    def command_passes(result):
        return {(m,i) for m,i in commands if result['items'][m]['cases'][i]['status']=='pass'}
    old,new = command_passes(initial),command_passes(candidate)
    return {'passed':len(after),'total':len(candidate['items']),'gained':sorted(after-before),
            'lost':sorted(before-after), 'commands_passed':len(new),'commands_total':len(commands),
            'commands_gained':sorted(new-old),'commands_lost':sorted(old-new),
            **_rates(None if baseline else before,after,len(candidate['items'])),
            **{'commands_'+k:v for k,v in _rates(None if baseline else old,new,len(commands)).items()}}


def failure_signals(validation, interface, injected):
    """Find direct implementation signals. Target overlap alone never establishes causality."""
    failed, implementation, blocked = set(), {}, {}
    members = [set(re.findall(r'\b\w+\b',line)) for line in interface.splitlines()]
    missing = re.compile(r"""['"](\w+)['"] object has no attribute ['"](\w+)['"]""")
    for metric,item in validation['items'].items():
        if item['status']=='pass':
            continue
        failed.add(metric)
        causes, blockers = set(), set()
        for case in item.get('cases',[]):
            if case.get('status')=='pass':
                continue
            message = case.get('message') or ''
            kind = failure_category(case)
            if kind in ('syntax_error','import_error','collection_error','timeout','skipped'):
                blockers.add(kind)
            if kind=='syntax_error':
                causes.add('syntax_error')
            if kind=='import_error':
                # A test loader or absent dependency can also cause an import failure.
                # Attribute a relative import only to its innermost generated source frame.
                frames = re.findall(r'(?m)^\s*(\S+\.py):\d+: in ', message)
                if (frames and re.search(r'(?:^|/)src/',frames[-1]) and
                        re.search(r'ImportError: attempted relative import (?:with no known parent package|'
                                  r'beyond top-level package)', message)):
                    causes.add('invalid_relative_import')
            if any({owner,attr} <= line for owner,attr in missing.findall(message) for line in members):
                causes.add('missing_interface_attribute')
        if causes:
            implementation[metric]=sorted(causes)
        if blockers:
            blocked[metric]=sorted(blockers)
    overlap = failed.intersection((injected or {}).get('target_metrics',[]))
    unavailable = set(implementation) | set(blocked)
    return {'implementation':sorted(implementation), 'target_overlap':sorted(overlap),
            'implementation_reasons':implementation, 'blocked':sorted(blocked), 'blocked_reasons':blocked,
            'possible_requirement':sorted(overlap-unavailable),
            'unknown':sorted(failed-overlap-unavailable)}


def _injection_matches(initial, injected):
    """Link unambiguous substitutions in both directions, ignoring outer log indentation."""
    matches = defaultdict(list)
    for edit in (injected or {}).get('edits',[]):
        text = (edit.get('modified') or '').strip()
        ids = [rid for rid,row in initial.items() if row['text'].strip() == text]
        if text and len(ids)==1 and (edit.get('original') or '').strip():
            matches[ids[0]].append(edit)
    return {rid:rows[0] for rid,rows in matches.items() if len(rows)==1}


def impact_metrics(initial, candidate, changed, substitutions):
    """A union of annotated targets of actually changed requirements, if fully known."""
    result=dict(target_ids=None,target_failed_initial=None,target_fixed=None,target_fix_rate=None,
                unrelated_passed_initial=None,unrelated_lost=None,unrelated_regression_rate=None)
    before,after=initial['items'],candidate['items']
    if not changed or before.keys()!=after.keys():
        return result
    targets=set()
    for rid in changed:
        metrics=substitutions.get(rid,{}).get('target_metrics')
        if not isinstance(metrics,list) or not metrics or any(
                not isinstance(m,str) or m not in before for m in metrics):
            return result
        targets.update(metrics)
    initial_pass={m for m,v in before.items() if v['status']=='pass'}
    current_pass={m for m,v in after.items() if v['status']=='pass'}
    failed=targets-initial_pass
    other=initial_pass-targets
    fixed=failed & current_pass
    lost=other-current_pass
    return dict(target_ids=sorted(targets),target_failed_initial=len(failed),target_fixed=sorted(fixed),
                target_fix_rate=len(fixed)/len(failed) if failed else None,
                unrelated_passed_initial=len(other),unrelated_lost=sorted(lost),
                unrelated_regression_rate=len(lost)/len(other) if other else None)


def repair_cost(entries, first, end, fixed):
    """Cumulative work since the initial evaluation. One fix is one newly passing item."""
    fields=('input_tokens','output_tokens','reasoning_tokens','input_tokens_known','output_tokens_known',
            'reasoning_tokens_known','token_usage_missing_requests')
    result=dict.fromkeys((*fields,'requests','seconds','total_tokens','total_tokens_known',
                          'tokens_per_fix','seconds_per_fix'))
    begin,stop=first.get('request_end'),end.get('request_end')
    if (begin is None or stop is None or not 0<=begin<=stop<=len(entries)
            or not first.get('finished_at') or not end.get('finished_at')):
        return result
    elapsed=(datetime.fromisoformat(end['finished_at'])-datetime.fromisoformat(first['finished_at'])).total_seconds()
    usage=usage_totals([e.get('usage') or {} for e in entries[begin:stop]])
    total=usage['input_tokens']+usage['output_tokens'] if usage['token_usage_complete'] else None
    result.update({k:usage[k] for k in fields})
    result.update(requests=stop-begin,seconds=elapsed,total_tokens=total,
                  total_tokens_known=usage['input_tokens_known']+usage['output_tokens_known'],
                  tokens_per_fix=total/fixed if fixed and total is not None else None,
                  seconds_per_fix=elapsed/fixed if fixed else None)
    return result


def proposal_metrics(initial, injected, proposals):
    """Use original edit indices. Older policies applied all edits in an accepted proposal."""
    matches = _injection_matches(initial,injected)
    rows=[]
    for req,accepted,edits in proposals:
        for number,edit in enumerate(edits):
            applied = number in accepted if isinstance(accepted,set) else accepted
            rid=edit.get('target_id')
            match=matches.get(rid) if edit.get('op')=='replace_item' and isinstance(rid,str) else None
            text=edit.get('new_text')
            exact=(text.strip()==match['original'].strip()
                   if match and isinstance(text,str) and text.strip() else None)
            rows.append(dict(request_id=req,edit_index=number,target_id=rid,op=edit.get('op'),
                             accepted=applied,exact=exact,
                             target_metrics=match.get('target_metrics',[]) if match else []))
    counts={label+'_'+decision:sum(r['exact'] is exact and r['accepted'] is accepted for r in rows)
            for label,exact in [('exact',True),('nonexact',False)]
            for decision,accepted in [('accepted',True),('rejected',False)]}
    total=sum(counts.values())
    exact=counts['exact_accepted']+counts['exact_rejected']
    nonexact=total-exact
    return {**counts,'evaluable':total,'unmapped':len(rows)-total,'rows':rows,
            'exact_rate':exact/total if total else None,
            'rejection_rate_among_exact':counts['exact_rejected']/exact if exact else None,
            'acceptance_rate_among_nonexact':counts['nonexact_accepted']/nonexact if nonexact else None}


def analyze_proposals(root, initial, injected):
    """Read only actual proposals. Abstentions, malformed responses and retries without edits are excluded."""
    from .requests import RequestLedger
    from .response import decode_response
    ledger=RequestLedger(root)
    submitted,entries,missing=[],{},[]
    for entry in ledger.entries():
        if entry['purpose']!='prd_edit' or not entry.get('prd_edit_proposal'):
            continue
        req=entry['request_id']
        try:
            if not re.fullmatch(r'\d+-prd_edit',req):
                raise ValueError('Invalid request ID')
            text=(root/'calls'/req/'response.txt').read_text(encoding='utf-8')
            data,_=decode_response(text,allow_recovery=False)
            edits=data.get('edits') if isinstance(data,dict) else None
            if (not isinstance(edits,list) or not edits or not all(isinstance(e,dict) for e in edits)
                    or (not entry.get('prd_edit_accepted') and entry['status'] not in
                        ('evidence_rejected','policy_rejected','duplicate_rejected'))):
                raise ValueError('Missing decision or edit')
        except (OSError,ValueError):
            missing.append(req)
            continue
        reviews=entry.get('prd_item_reviews')
        applied=bool(entry.get('prd_edit_accepted'))
        if reviews:
            if (len(reviews)!=len(edits) or any(
                    r.get('index')!=i or r.get('target_id')!=edits[i].get('target_id')
                    or type(r.get('accepted')) is not bool for i,r in enumerate(reviews))
                    or any(r['accepted'] for r in reviews)!=applied):
                missing.append(req)
                continue
            applied={r['index'] for r in reviews if r['accepted']}
        entries[req]=entry
        submitted.append((req,applied,edits))
    result=proposal_metrics(initial,injected,submitted)
    for row in result['rows']:
        entry=entries[row['request_id']]
        reviews=entry.get('prd_item_reviews')
        review=reviews[row['edit_index']] if reviews else {}
        row.update(base_revision=entry.get('prd_base_revision'),
                   rejection_kind=review.get('rejection_kind',entry.get('rejection_kind')),
                   rejection_reason=review.get('reason',entry.get('error')),
                   precheck=review.get('precheck'),semantic=review.get('semantic'),
                   initial_citation_error=review.get('initial_citation_error'),
                   citation_retry=review.get('citation_retry'),citation_request_id=review.get('citation_request_id'),
                   consistency=review.get('consistency'),duplicate_of=entry.get('duplicate_of'),
                   semantic_recheck=review.get('semantic_recheck'),
                   consistency_recheck=review.get('consistency_recheck'),subset=review.get('subset'))
    result.update(missing=missing,duplicates=sum(bool(e.get('duplicate_of')) for e in entries.values()),
                  proposal_count=len(submitted))
    return result


def _miss_signal(rid,edit,ranking,references):
    """One observable barrier per missed injection, never a causal classification."""
    if rid in references:
        return 'read_only_neighbor'
    if rid in ranking.get('withheld_targets',{}):
        return 'withheld_target'
    metrics=edit.get('target_metrics',[])
    if not metrics:
        return 'no_target_metadata'
    observed=[ranking.get('observations',{}).get(m) for m in metrics]
    if not any(observed):
        return 'target_unobserved'
    failures=[m for m in observed if m and m.get('status')=='fail']
    if not failures:
        return 'no_target_failure'
    if not any(m.get('usable') for m in failures):
        return 'unusable_trace'
    row=ranking.get('rows',{}).get(rid,{})
    if row.get('reason')=='unlinked_requirement':
        return 'unlinked_requirement'
    if row.get('rank') is not None:
        return 'outside_selection'
    return 'no_ranked_failure_path'


def location_metrics(initial, final, ranking, injected):
    """Link only unique, unchanged input text in the injection log. Do not guess deleted IDs."""
    modified = {rid for rid,row in final.items()
                if rid not in initial or row['text'] != initial[rid]['text']}
    edits = injected['edits'] if injected else []
    substitutions = _injection_matches(initial,injected)
    matches = {r:e['original'].strip() for r,e in substitutions.items()}
    relevant = set(matches)
    restored = {rid for rid,text in matches.items()
                if rid in modified and final[rid]['text'].strip()==text}
    stats = {'injected_count':len(edits) if injected else None,
             'unmapped_count':len(edits)-len(matches) if injected else None,
             'mapped_ids':sorted(matches), 'changed_ids':sorted(modified),
             'exact_restored':sorted(restored),'other_changes':sorted(modified-relevant),
             'changed_injected':sorted(modified & relevant),
             'exact_restored_rate':len(restored)/len(relevant) if relevant else None}
    ranking = ranking or {}
    direct = set(ranking.get('selected',[]))
    editable = direct | set(ranking.get('conflict_partners',[]))
    references = {edge[k] for edge in ranking.get('conflict_evidence',[]) if edge.get('hop')==2
                  for k in ('requirement_id','other_requirement_id')} - editable
    stats['editable_misses']=({r:_miss_signal(r,substitutions[r],ranking,references)
                               for r in sorted(relevant-editable)} if ranking and injected else None)
    for label,ids in [('selected',direct),('editable',editable),('retrieved',editable|references)]:
        hits = relevant & ids
        stats.update({label+'_count':len(ids),label+'_hits':sorted(hits),
                      label+'_precision':len(hits)/len(ids) if ids and relevant else None,
                      label+'_recall':len(hits)/len(relevant) if relevant and ranking else None,
                      label+'_f1':2*len(hits)/(len(ids)+len(relevant)) if relevant and ranking else None})
    ranks = [r['rank'] for rid,r in ranking.get('rows',{}).items() if rid in matches and r.get('rank')]
    stats['first_injected_rank'] = min(ranks,default=None)
    stats['exact_repair_precision']=len(restored)/len(modified) if modified and relevant else None
    stats['exact_repair_recall']=stats['exact_restored_rate']
    for k in (1,3,5):
        stats[f'top{k}_hits']=sum(rank<=k for rank in ranks) if relevant and ranking else None
    observed=ranking.get('observations',{})
    metadata={rid for rid,e in substitutions.items() if e.get('target_metrics')}
    stats['with_target_count']=len(metadata) if injected else None
    for name,usable in [('failed_target',False),('usable_failed_target',True)]:
        pool={rid for rid in metadata if any(
            observed.get(m,{}).get('status')=='fail' and (not usable or observed[m].get('usable'))
            for m in substitutions[rid]['target_metrics'])}
        stats[name+'_count']=len(pool) if observed and injected else None
        stats['editable_'+name.removesuffix('_target')+'_recall']=len(pool&editable)/len(pool) if pool else None
    return stats


def fare_inputs(test_file):
    if not test_file.is_file():
        return {}
    cases = {}
    names = {'boundary_test_cases':'6.1','extended_test_cases':'6.2'}
    for node in ast.walk(ast.parse(test_file.read_text(encoding='utf-8'))):
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name):
            metric = names.get(node.targets[0].id)
            if metric:
                cases[metric] = [(distance,expected) for distance,expected,*_ in ast.literal_eval(node.value)]
    return cases


# Only distances go to this disposable process. Expected values stay in the reporting parent.
_FARE_WORKER = """
import json, math, sys, os
sys.path.insert(0, os.getcwd())
from fare_calculator import Sum_money
results = []
for distance in json.loads(sys.argv[1]):
    try:
        value = Sum_money(distance)
        results.append(value if type(value) in (int, float) and math.isfinite(value) else None)
    except Exception:
        results.append(None)
with open(sys.argv[2],'w') as out:
    json.dump(results,out)
"""


def measure_fare(src, inputs):
    if not inputs:
        return None
    cases = [(m,d,e) for m,rows in inputs.items() for d,e in rows]
    with TemporaryDirectory(prefix='kg-posthoc-') as tmp:
        root = Path(tmp)
        shutil.copytree(src,root/'src')
        out = root/'values.json'
        cmd = [sys.executable,'-I','-B','-c',_FARE_WORKER,json.dumps([d for _,d,_ in cases]),str(out)]
        with subprocess.Popen(cmd,cwd=root/'src',stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL,start_new_session=True) as worker:
            try:
                code = worker.wait(timeout=15)
            except BaseException as error:
                try:
                    os.killpg(worker.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
                if isinstance(error,subprocess.TimeoutExpired):
                    return {'status':'timeout'}
                raise
        if code or not out.is_file() or out.stat().st_size>65536:
            return {'status':'unavailable'}
        results = _load(out)
        if not isinstance(results,list) or len(results)!=len(cases):
            return {'status':'unavailable'}
    rows = [{'metric':m,'distance':d,'expected':e,'actual':a,'passed':a==e}
            for (m,d,e),a in zip(cases,results)]
    return {'status':'complete','cases':rows,'passed':sum(r['passed'] for r in rows),
            'total':len(rows),'errors':results.count(None),
            'by_metric':{m:sum(r['passed'] for r in rows if r['metric']==m) for m in inputs}}


def fare_metrics(initial, current):
    """Compare only identical test sets, keyed by metric and distance, independent of row order."""
    def index(report):
        if not report or report['status']!='complete':
            return {}
        cases=report['cases']
        rows={(r['metric'],r['distance']):r for r in cases}
        return rows if len(rows)==len(cases) else {}
    a,b=index(initial),index(current)
    paired=bool(b) and a.keys()==b.keys() and all(a[k]['expected']==b[k]['expected'] for k in a)
    old={k for k,row in a.items() if row['passed']} if paired else None
    new={k for k,row in b.items() if row['passed']}
    return {**_rates(old,new,len(b)),'gained':sorted(new-old) if paired else None,
            'lost':sorted(old-new) if paired else None}


# Restrict attribution to literal, single-point fare examples in the revised PRD.
# Never derive a specific price from a range, an ambiguous interval or the test oracle.
_FARE_CLAIM=re.compile(
    r'\s*[-*]?\s*(\d+)\s*(?:km|kilometers?)(?:\s*\((\d+)\s*(?:m|meters?)\))?'
    r'\s+calculated as\s+(\d+)\s+yuan(?:\s*\(entering [^()\n]+\))?\.?\s*',re.I)


def requirement_code_alignment(items, changed, initial, current):
    """Agreement with revised requirements is independent of the test oracle."""
    def observed(report):
        by_distance=defaultdict(set)
        if report and report['status']=='complete':
            for case in report['cases']:
                by_distance[case['distance']].add(case['actual'])
        return {d:next(iter(v)) for d,v in by_distance.items() if len(v)==1 and None not in v}
    before, after=observed(initial),observed(current)
    amounts=defaultdict(set)
    claims={}
    for rid,item in items.items():
        match=_FARE_CLAIM.fullmatch(item['text'])
        if match:
            distance=int(match[1])*1000
            if match[2] is not None and int(match[2])!=distance:
                continue
            price=int(match[3])
            amounts[distance].add(price)
            claims[rid]=(distance,price)
    observations,unmeasured={},{}
    for rid in changed:
        if rid not in claims:
            unmeasured[rid]='no_explicit_fare_point'
            continue
        distance,price=claims[rid]
        if len(amounts[distance])>1:
            unmeasured[rid]='conflicting_fare_points'
        elif distance not in after:
            unmeasured[rid]='no_unique_observation'
        else:
            observations[rid]={'distance':distance,'required':price,'initial_actual':before.get(distance),
                               'actual':after[distance],'matches':after[distance]==price}
    hits=sum(row['matches'] for row in observations.values())
    return {'matched':hits,'measured':len(observations),'rate':hits/len(observations) if observations else None,
            'observations':observations,'unmeasured':unmeasured}


def analyze_trial(root, benchmark):
    from .requests import RequestLedger
    state = _load(root/'run.json')
    identity = state['identity']
    if (state['status'] not in NORMAL_STOPS or identity['feedback_level'] != 3
            or snapshot_hashes(benchmark)!=state['input_hashes']['benchmark']):
        raise ValueError('Expected a finished KG trial with matching benchmark')
    if state['active_revision'] is None:
        return {'identity':identity,'status':'unmeasured','final':None}
    log = benchmark/(identity['prd']+'_log.json')
    injected = _load(log) if identity['prd']!='vanilla' else None
    interface = _load(root/'inputs.json')['sources']['interface']['text']
    inputs = fare_inputs(benchmark/'evaluation/tests/test_fare.py') if identity['task']=='44' else {}
    ranking_file = root/'revisions/000/kg/ranking.json'
    ranking = _load(ranking_file) if ranking_file.exists() else None
    versions = []
    entries=RequestLedger(root).entries()
    first=state['revisions'][0]
    first_fare = None
    for entry in state['revisions']:
        if not entry.get('bundle_hash'):
            continue
        revision = entry['revision_id']
        folder = root/f'revisions/{revision:03d}'
        bundle = {**_load(folder/'bundle.json'),'bundle_hash':entry['bundle_hash']}
        validation = check_bundle(root,bundle,state=state)
        items = _load(folder/'requirements.json')['items']
        if revision==0:
            initial,initial_items = validation,items
            substitutions=_injection_matches(initial_items,injected)
        fare = measure_fare(folder/'generation/src',inputs)
        location = location_metrics(initial_items,items,ranking,injected)
        score=compare_scores(initial,validation,baseline=revision==0)
        versions.append({'revision':revision,'parent':entry['parent_revision'],
                         **score,'regenerated_files':entry.get('regenerated_files'),
                         'interface':inspect_interface(folder/'generation/src',identity['task'],interface),
                         'impact':impact_metrics(initial,validation,location['changed_ids'],substitutions),
                         'repair_cost':repair_cost(entries,first,entry,score['fixed']),
                         'failure_signals':failure_signals(validation,interface,injected),
                         'location':location,'fare':fare,'fare_metrics':fare_metrics(first_fare,fare),
                         'requirement_code':requirement_code_alignment(items,location['changed_ids'],first_fare,fare)})
        if revision==0:
            first_fare = fare
    final = next(v for v in versions if v['revision']==state['active_revision'])
    finish={'request_end':len(entries),'finished_at':state.get('finished_at')}
    return {'identity':identity,'status':state['status'],'versions':versions,'final':final,
            'repair_cost':repair_cost(entries,first,finish,final['fixed']),
            'proposals':analyze_proposals(root,initial_items,injected)}


def analyze_batch(root, batch, plan):
    """Run after the last model is unloaded. Never called by the score reader or a dry run."""
    dest = batch/'analysis'
    dest.mkdir(exist_ok=True)
    reports,rows,proposals = [],[],[]
    for model in plan['models']:
        for path in sorted((root/'output'/model/plan['run_name']).glob('*/run.json')):
            task = _load(path)['identity']['task']
            report = analyze_trial(path.parent,root/'benchmark'/task)
            reports.append(report)
            proposals.extend({**report['identity'],**p} for p in report.get('proposals',{}).get('rows',[]))
            for version in report.get('versions',[]):
                fare = version['fare'] or {}
                rows.append({**report['identity'],'revision':version['revision'],
                    'active':version==report['final'], 'status':report['status'],
                    **{k:v for k,v in version.items() if k not in
                       ('location','fare','failure_signals','fare_metrics','requirement_code',
                        'impact','interface','repair_cost')},
                    **version['impact'],
                    **{'interface_'+k:v for k,v in version['interface'].items() if k!='checks'},
                    **{'repair_'+k:v for k,v in version['repair_cost'].items()},
                    **{'trial_repair_'+k:v for k,v in report['repair_cost'].items()},
                    **{'fare_'+k:v for k,v in version['fare_metrics'].items()},
                    **{'requirement_code_'+k:v for k,v in version['requirement_code'].items()},
                    **{'failure_'+k:v for k,v in version['failure_signals'].items()},
                    **version['location'],'fare_passed':fare.get('passed'),'fare_total':fare.get('total'),
                    'fare_status':fare.get('status')})
    write_json(dest/'metrics.json',reports)
    with (dest/'proposals.csv').open('w',encoding='utf-8',newline='') as stream:
        columns=['request_id','edit_index','target_id','op','accepted','exact','target_metrics',
                 'base_revision','rejection_kind','rejection_reason','precheck','semantic',
                 'consistency','semantic_recheck','consistency_recheck','subset','duplicate_of',
                 'initial_citation_error','citation_retry','citation_request_id']
        writer=csv.DictWriter(stream,fieldnames=[*reports[0]['identity'],*columns] if reports else columns)
        writer.writeheader()
        writer.writerows(proposals)
    if rows:
        with (dest/'revisions.csv').open('w',encoding='utf-8',newline='') as stream:
            writer = csv.DictWriter(stream,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return len(reports)
