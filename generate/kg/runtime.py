"""Non-scoring replay of eligible tests. Never send arguments, locals or test text to the KG."""
from collections import defaultdict
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time

from artifacts import snapshot_hashes, source_digest
from telemetry import failure_category
from .schema import digest

EXCLUDED = {'syntax_error', 'import_error', 'collection_error', 'skipped', 'timeout'}


def _resolve(rows, structure):
    by_location = {(s['path'], sid[len(s['module']) + 1:]):sid
                   for sid,s in structure.symbols.items()}
    matched = defaultdict(set)
    for path, qualname, lines in rows:
        sid = by_location.get((path, qualname))
        if not sid:
            continue
        info = structure.symbols[sid]
        observed = {i for i in lines if type(i) is int and info['start_line'] <= i <= info['end_line']}
        if observed:
            matched[sid].update(observed)
            if sid.endswith('.__init__') and sid[:-9] in structure.symbols:
                matched[sid[:-9]].update(observed)
    return {sid:sorted(nums) for sid, nums in sorted(matched.items())}


def collect_runtime(structure, validation, src, tests, logs):
    """A command is replayed once per diagnosed revision, in a clean workspace."""
    from repair import evaluation
    if structure.source_hash != validation['source_hash']:
        raise ValueError('Trace and official score refer to different sources')
    started = time.monotonic()
    jobs, eligible = {}, {}
    for metric, info in structure.metrics.items():
        cases = validation['items'].get(metric, {}).get('cases', [])
        commands = {}
        for case in cases:
            cmd = case.get('command')
            if (not cmd or case.get('status') not in ('pass','fail')
                    or failure_category(case) in EXCLUDED):
                break
            tid = 'test:' + digest(cmd)[:20]
            want = (cmd, case['status'], failure_category(case))
            if tid in commands and commands[tid] != want:
                break
            commands[tid] = want
        else:
            if commands and set(commands) == set(info['test_ids']):
                eligible[metric] = sorted(commands)
                for tid,want in commands.items():
                    if jobs.setdefault(tid, want) != want:
                        jobs[tid] = None
    record = {'source_hash':structure.source_hash, 'eligible':eligible,'commands':{}}
    test_hashes = snapshot_hashes(Path(tests))
    with TemporaryDirectory(prefix='kg-trace-') as tmp:
        for tid,job in jobs.items():
            entry = record['commands'][tid] = {'status':'inconsistent_score'}
            if job is None:
                continue
            cmd, status, category = job
            workspace = Path(tmp)/tid
            traces = workspace/'observations.json'
            shutil.copytree(src, workspace/'src')
            shutil.copytree(tests, workspace/'evaluation')
            case = evaluation.run_case(workspace,cmd,Path(logs)/tid,trace_path=traces)
            if (source_digest(snapshot_hashes(workspace/'src')) != structure.source_hash
                    or snapshot_hashes(workspace/'evaluation') != test_hashes):
                entry['status'] = 'workspace_changed'
            elif (case['status'], failure_category(case)) != (status, category):
                entry['status'] = 'replay_mismatch'
            elif not traces.is_file():
                entry['status'] = 'trace_missing'
            else:
                raw = json.loads(traces.read_text())
                lines = _resolve(raw['call'],structure)
                entry['phase'] = 'call' if lines else 'setup'
                if not lines:
                    # Fixture-only tests (e.g. a supplied data loader). Never let shared
                    # setup dominate the spectrum for tests that directly execute code.
                    lines = _resolve(raw['setup'],structure)
                entry.update(status='matched' if lines else 'no_mapped_execution', lines=lines)
            shutil.rmtree(workspace)
    record['elapsed_seconds'] = round(time.monotonic()-started,3)
    return record


def apply_runtime(structure, record):
    if structure.source_hash != record['source_hash']:
        raise ValueError('Stale trace source')
    for metric,info in structure.metrics.items():
        for field in ('runtime_targets','runtime_lines','runtime_tests','runtime_status'):
            info.pop(field,None)
        tests = record['eligible'].get(metric)
        if not tests or tests != info['test_ids']:
            info['runtime_status'] = 'ineligible'
            continue
        rows = {tid:record['commands'][tid] for tid in tests}
        bad = {row['status'] for row in rows.values() if row['status'] != 'matched'}
        if bad:
            info['runtime_status'] = ','.join(sorted(bad))
            continue
        lines = defaultdict(set)
        for row in rows.values():
            for sid,nums in row['lines'].items():
                if sid not in structure.symbols or not nums:
                    raise ValueError('Unknown runtime target')
                lines[sid].update(nums)
        info.update(runtime_status='matched',runtime_targets=sorted(lines),
                    runtime_lines={s:sorted(v) for s,v in lines.items()},
                    runtime_tests={tid:row['lines'] for tid,row in rows.items()})
