"""Fixed-budget, matched Level 0-3 project study using the normal LM Studio runner."""
import argparse
from datetime import datetime
from itertools import product
import json
import re
import signal
import sys
import uuid
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
import run_batch as batch
from experiment import DIAGNOSTIC_POLICY, KG_POLICY, SHARED_POLICY, TEST_TIMEZONE
from provenance.coverage_run import check_dependencies


def reuse_baselines(plan, source, *, only_l0=False):
    """Reference either L0 alone or all compatible controls. L3 is always fresh."""
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,89}', source) or source == plan['study']:
        raise ValueError('Select an existing study with a different name')
    output = batch.ROOT / 'output'
    directory = output / 'studies' / source
    old = json.loads((directory / 'study.json').read_text())
    status = json.loads((directory / 'status.json').read_text())
    if old['study'] != source or old['initial_policy'] != plan['initial_policy']:
        raise ValueError('Incompatible source study or initial policy')
    completed = set(status['completed']) | set(status.get('reused_batches', []))

    def key(stage):
        return tuple(stage['projects']), stage['prd'], stage['feedback_level']

    controls = {}
    for stage in old['stages']:
        if stage['feedback_level'] > (0 if only_l0 else 2) or stage['run_name'] not in completed:
            continue
        if key(stage) in controls:
            raise ValueError('Duplicate source control')
        controls[key(stage)] = stage
    reused = []
    for stage in plan['stages']:
        projects, prd, level = key(stage)
        if level and (baseline := controls.get((projects, prd, 0))):
            stage['shared_initial'] = baseline['run_name']
        previous = controls.get((projects, prd, level))
        if previous:
            name = previous['run_name']
            if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,139}', name)
                    or {**stage, 'run_name': name} != previous):
                raise ValueError(f'Incompatible control settings: {name}')
            stage['run_name'] = name
            reused.append(name)
    if not reused or len({s['run_name'] for s in plan['stages']}) != len(plan['stages']):
        raise ValueError('No matching controls or duplicate batch names')
    plan.update(reused_from=source, reused_batches=reused, reuse_scope='l0' if only_l0 else 'l0-l2')
    sys.path.insert(0, str(batch.ROOT / 'eval'))
    from study_report import validate_baselines
    validate_baselines(plan, output)
    # Resolve every reused L0 against today's frozen inputs before the first model load.
    for stage in plan['stages']:
        if stage['feedback_level'] == 3 and stage['shared_initial'] in reused:
            batch.choose_initials(stage.copy())


def plan_study(name, models, projects, pipelines, variants, *, project_first=False):
    stages = []
    groups = [[t] for t in projects] if project_first else [projects]
    for tasks, (index, prd) in product(groups, enumerate(variants)):
        prefix = f'{name}_t{tasks[0]}' if project_first else name
        source = f'{prefix}_p{index}_l0'
        for level in range(4):
            plan = dict(run_name=f'{prefix}_p{index}_l{level}', models=models, projects=tasks,
                        pipelines=pipelines, prd=prd, feedback_level=level,
                        test_timezone=TEST_TIMEZONE, iters=1, seed_base=42, seeds=[42],
                        max_repairs=5 if level else 0, max_response_retries=3,
                        initial_policy=SHARED_POLICY)
            if level:
                plan['shared_initial'] = source
                plan['diagnostic_policy'] = DIAGNOSTIC_POLICY
            else:
                plan['neutral_initial'] = True
            if level == 3:
                plan['kg_policy'] = KG_POLICY
            stages.append(plan)
    count = len(models) * len(projects) * len(pipelines) * len(variants)
    return {'study': name, 'initial_policy': SHARED_POLICY, 'kg_policy': KG_POLICY,
            'diagnostic_policy': DIAGNOSTIC_POLICY,
            'initials': count, 'trials': count * 4, 'max_charged_repairs': count * 15,
            'project_first': project_first, 'stages': stages}


def run(plan, directory):
    with batch.experiment_lock():
        directory.mkdir(parents=True)
        batch.save_json(directory / 'study.json', plan)
        print(f'STUDY_DIR={directory}', flush=True)
        status = {'started_at': batch.timestamp(), 'status': 'running', 'completed': [],
                  'reused_batches': plan.get('reused_batches', []),
                  'completed_projects': []}
        try:
            sys.path.insert(0, str(batch.ROOT / 'eval'))
            from study_report import write_report
            stages = plan['stages']
            for index, stage in enumerate(stages):
                status.update(current=stage['run_name'], updated_at=batch.timestamp())
                batch.save_json(directory / 'status.json', status)
                if stage['run_name'] in status['reused_batches']:
                    print(f"REUSE {stage['run_name']}", flush=True)
                else:
                    batch.execute(stage, lock_held=True)
                status['completed'].append(stage['run_name'])
                if plan['project_first'] and (index + 1 == len(stages)
                                              or stages[index + 1]['projects'] != stage['projects']):
                    task, = stage['projects']
                    status.update(current=f'report/{task}', updated_at=batch.timestamp())
                    batch.save_json(directory / 'status.json', status)
                    write_report(directory, project=task)
                    status['completed_projects'].append(task)
            status.update(current='report', updated_at=batch.timestamp())
            batch.save_json(directory / 'status.json', status)
            # Defect annotations are only interpreted after the relevant trials finish.
            write_report(directory)
            status.update(current=None, status='completed')
        except BaseException as error:
            status.update(status='interrupted' if isinstance(error, KeyboardInterrupt) else 'failed',
                          error=str(error) or type(error).__name__)
            raise
        finally:
            status['finished_at'] = batch.timestamp()
            batch.save_json(directory / 'status.json', status)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--study', action='store_true', required=True,
                        help='Shared initial code, seed 42, one iteration, 5 repairs per arm, 3 response retries')
    parser.add_argument('--models', nargs='+', choices=batch.LOCAL_MODELS, default=batch.LOCAL_MODELS)
    parser.add_argument('--projects', nargs='+', choices=batch.PROJECTS, default=batch.DEFAULT_PROJECTS)
    parser.add_argument('--project-first', action='store_true',
                        help='Finish and report all PRDs and levels for each project in the given order')
    parser.add_argument('--pipeline', choices=['direct', 'modeling', 'both'], default='both')
    parser.add_argument('--prd', nargs='+', choices=batch.PRD_VARIANTS, default=batch.PRD_VARIANTS)
    parser.add_argument('--run-name', help='New unique study name')
    reuse = parser.add_mutually_exclusive_group()
    reuse.add_argument('--reuse-baselines-from', metavar='STUDY',
                       help='Reference completed matching L0–L2 batches and run missing stages plus all L3')
    reuse.add_argument('--reuse-l0-from', metavar='STUDY',
                       help='Reuse compatible completed neutral L0 batches only. Run all L1–L3 from L0')
    parser.add_argument('--dry-run', action='store_true', help='Validate inputs and print the plan only')
    args = parser.parse_args(argv)
    if any(len(set(v)) != len(v) for v in [args.models, args.projects, args.prd]):
        parser.error('Duplicate selections are not allowed')
    name = args.run_name or ('study_' + datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d-%H%M%S')
                             + '_' + uuid.uuid4().hex[:8])
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,89}', name):
        parser.error('Use a simple study name of up to 90 characters')
    plan = plan_study(name, args.models, args.projects,
                      ['direct', 'modeling'] if args.pipeline == 'both' else [args.pipeline], args.prd,
                      project_first=args.project_first)
    directory = batch.ROOT / 'output/studies' / name
    def interrupt(signum, frame):
        raise KeyboardInterrupt
    try:
        if args.reuse_baselines_from is not None:
            reuse_baselines(plan, args.reuse_baselines_from)
        elif args.reuse_l0_from is not None:
            reuse_baselines(plan, args.reuse_l0_from, only_l0=True)
        for stage in plan['stages']:
            batch.validate_prd_inputs(stage)
            if stage['run_name'] in plan.get('reused_batches', []):
                continue
            for parent in ('batches', *args.models):
                path = batch.ROOT / 'output' / parent / stage['run_name']
                if path.exists():
                    parser.error(f'Stage already exists: {path}')
        if directory.exists():
            parser.error(f'Study already exists: {directory}')
        if args.dry_run:
            print(json.dumps(plan, indent=2))
            return 0
        load_dotenv(batch.ROOT / '.env')
        check_dependencies()
        batch.check_project_packages(args.projects)
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, interrupt)
        run(plan, directory)
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1
