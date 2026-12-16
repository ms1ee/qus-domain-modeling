#!/usr/bin/env python3
import os, re, sys, json, time, shutil, argparse, subprocess
from pathlib import Path
import signal
from dotenv import load_dotenv
from config import *
from prompt import *
from llm import LMStudio, make_llm, request_completion
from artifacts import snapshot_hashes, write_json, ArtifactIntegrityError, source_digest
from session import create_state
import initial
from repair import run_trial, response_complete, finish_trial, evaluation
from context import ContextBudgetError
from experiment import (DEFAULT_FEEDBACK_LEVEL, DEFAULT_SEED_BASE, SUPPORTED_FEEDBACK_LEVELS,
                        FEEDBACK_HELP, KG_POLICY, TEST_TIMEZONE, SHARED_POLICY, DIAGNOSTIC_POLICY,
                        iteration_seed, seed_schedule, effective_max_repairs)
from telemetry import DEFAULT_RESPONSE_RETRIES, POLICY, TERMINAL_RESULTS, validate_response_retries

load_dotenv(os.path.join(ROOT_DIR, ".env"))

FILE_BLOCK = re.compile(r'<file path="([^"]+)">\n?(.*?)</file>', re.DOTALL)
FENCE = re.compile(r"^```[\w-]*\n(.*?)\n?```\s*$", re.DOTALL)


def write_file(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def parse_json(text):
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None


def extract_files(response):
    files, rejected = {}, []
    for path, content in FILE_BLOCK.findall(response):
        norm = os.path.normpath(path.strip())
        if os.path.isabs(norm) or norm.startswith("..") or not norm.startswith("src" + os.sep):
            rejected.append(path)
            continue
        m = FENCE.match(content.strip())
        files[norm] = m.group(1) + "\n" if m else content
    return files, rejected


def run_once(llm, task, prd, use_modeling, run_dir, *, max_repairs=10, prd_name='vanilla', nth=0,
             feedback_level=DEFAULT_FEEDBACK_LEVEL, seed=None, max_response_retries=DEFAULT_RESPONSE_RETRIES,
             paired=None, neutral_initial=False):
    max_repairs = effective_max_repairs(max_repairs, feedback_level)
    validate_response_retries(max_response_retries)
    run_dir = Path(run_dir)
    if run_dir.exists() and any(run_dir.iterdir()):
        raise FileExistsError(f'Trial directory is not empty; use a new run name: {run_dir}')
    check_project_packages([task])
    if isinstance(llm, LMStudio):
        seed = iteration_seed(DEFAULT_SEED_BASE, nth) if seed is None else iteration_seed(seed, 0)
        llm.set_trial_options(seed=seed, feedback_level=feedback_level)
    elif seed is not None:
        raise ValueError('Explicit seed control is supported only for LM Studio models')
    benchmark = Path(BENCHMARK_DIR) / task
    inputs = snapshot_hashes(benchmark)
    identity = {'task': task, 'prd': prd_name, 'pipeline': 'modeling' if use_modeling else 'direct',
                'iter': nth, 'feedback_level': feedback_level, 'seed': seed,
                'model': getattr(llm, 'model_name', getattr(llm, 'model_id', type(llm).__name__))}
    shared = paired and paired.metadata['initial_mode'] == 'shared_l0'
    if neutral_initial and (feedback_level != 0 or paired):
        raise ValueError('A neutral baseline must be generated once at Level 0')
    if shared or neutral_initial:
        identity.update(initial_policy=SHARED_POLICY, initial_mode='shared_l0' if shared else 'neutral')
    if feedback_level in (1, 2, 3):
        identity['diagnostic_policy'] = DIAGNOSTIC_POLICY
    if feedback_level == 3:
        from provenance.coverage_run import check_dependencies
        check_dependencies()
        identity['kg_policy'] = KG_POLICY
        identity.setdefault('initial_mode', 'level2' if paired else 'fresh')
    elif paired and not shared:
        raise ValueError('Paired generation requires Level 3')
    state = create_state(run_dir, identity, max_repairs=max_repairs, inputs={'benchmark': inputs},
                         settings=getattr(llm, 'settings', {}), max_response_retries=max_response_retries)
    try:
        evaluation.ensure_test_runner()
        provided = benchmark / 'src'
        if provided.is_dir():
            shutil.copytree(provided, run_dir / 'src')
        else:
            (run_dir / 'src').mkdir()
        domain = ''
        if paired:
            state.update(paired.metadata)
            domain = paired.domain
            if use_modeling:
                (run_dir / 'modeling.txt').write_text(domain, encoding='utf-8')
                model = parse_json(domain)
                if model is not None:
                    write_json(run_dir / 'modeling.json', model)
        elif use_modeling:
            state['phase'] = 'modeling'
            write_json(run_dir / 'run.json', state)
            modeling_prompt = MODELING_PROMPT % prd
            (run_dir / 'modeling-prompt.txt').write_text(modeling_prompt, encoding='utf-8')
            print('  [*] Modeling (once; frozen for all repairs)', flush=True)
            started = time.monotonic()
            try:
                modeling, usage = request_completion(llm, modeling_prompt)
            except BaseException as error:
                if getattr(error, 'request_usage', None) is not None:
                    state['modeling_usage'] = error.request_usage
                    write_json(run_dir / 'modeling-usage.json', error.request_usage)
                raise
            finally:
                state['modeling_seconds'] = time.monotonic() - started
            state['modeling_usage'] = usage
            write_json(run_dir / 'modeling-usage.json', usage)
            (run_dir / 'modeling.txt').write_text(modeling, encoding='utf-8')
            if not response_complete(modeling, usage):
                return finish_trial(run_dir, state, 'modeling_error', error='Empty or incomplete domain model')
            model = parse_json(modeling)
            usage['json_ok'] = model is not None
            domain = json.dumps(model, indent=2) if model is not None else modeling.strip()
            if model is not None:
                write_json(run_dir / 'modeling.json', model)
        if snapshot_hashes(benchmark) != inputs:
            raise ArtifactIntegrityError('Benchmark inputs changed during preparation/modeling')
        api = getattr(llm, 'profile', {}).get('api', {})
        fixed = {'neutral_initial': neutral_initial, 'prd': prd, 'interface': BENCHMARKS[task]['interface'], 'domain_model': domain,
                 'allowed_packages': BENCHMARKS[task].get('packages', []),
                 'provided_files': {'src/' + name: digest for name, digest in snapshot_hashes(provided).items()},
                 'output_reserve_tokens': api.get('output_reserve_tokens', 8192),
                 'template_margin_tokens': api.get('template_margin_tokens', 1024)}
    except BaseException as error:
        status = ('interrupted' if isinstance(error, KeyboardInterrupt) else
                  'integrity_error' if isinstance(error, ArtifactIntegrityError) else
                  'context_limit' if isinstance(error, ContextBudgetError) else
                  'api_error' if state['phase'] == 'modeling' else 'validation_error')
        finish_trial(run_dir, state, status, error=error)
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
        return state
    return run_trial(llm, identity=identity, fixed=fixed, run_dir=run_dir, max_repairs=max_repairs, state=state, paired=paired,
                     max_response_retries=max_response_retries)


def log_gen_info(outdir, args, llm):
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT_DIR, check=True,
                                capture_output=True, text=True).stdout.strip()
    except subprocess.CalledProcessError:
        commit = "none"
    with open(os.path.join(outdir, "gen.config"), "a") as f:
        f.write("Model: %s %s\n" % (args.model, MODELS[args.model][1]))
        if MODELS[args.model][0] == "lmstudio":
            f.write("LM Studio settings: %s\n" % json.dumps(llm.settings, sort_keys=True))
        else:
            f.write("Effort: %s, Max tokens: %d\n" % (EFFORT, MAX_TOKENS))
        f.write("Task: %s, PRD: %s, Pipeline: %s, Iterations: %d\n"
                % (args.task, args.prd, "modeling" if args.modeling else "direct", args.iters))
        if getattr(args, 'iteration_index', None) is not None:
            f.write("Selected iteration index: %d\n" % args.iteration_index)
        f.write("Start Time: %d\n" % int(time.time()))
        f.write("Max repairs after initial generation: %d\n" % getattr(args, 'max_repairs', 10))
        f.write("Repair policy: %s; additional response retries per step: %d\n" %
                (POLICY, getattr(args, 'max_response_retries', DEFAULT_RESPONSE_RETRIES)))
        f.write("Feedback level: %d\n" % getattr(args, 'feedback_level', DEFAULT_FEEDBACK_LEVEL))
        if isinstance(llm, LMStudio):
            base = getattr(args, 'seed_base', None)
            f.write("Seed schedule by independent iteration: %s\n" %
                    seed_schedule(DEFAULT_SEED_BASE if base is None else base, args.iters))
        f.write("Commit Hash: %s\n\n" % commit)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=list(MODELS))
    parser.add_argument("task", choices=list(BENCHMARKS))
    parser.add_argument("prd", help="vanilla or <type>_defect (benchmark/<task>/<prd>_PRD.md)")
    parser.add_argument("iters", type=int)
    parser.add_argument("outdir", help="output/<model>/<outdir>")
    parser.add_argument('--iteration-index', type=int,
                        help='Run only this zero-based iteration from iters; preserve its index and seed')
    parser.add_argument("--modeling", action="store_true", help="PRD -> Modeling -> Code")
    parser.add_argument('--max-repairs', type=int, default=10,
                        help='Repair requests after initial generation (default: 10; forced to 0 at feedback level 0)')
    parser.add_argument('--max-response-retries', type=int, default=DEFAULT_RESPONSE_RETRIES,
                        help='Additional empty/format response retries per repair step (default: 3; 0..10)')
    parser.add_argument('--feedback-level', type=int, choices=SUPPORTED_FEEDBACK_LEVELS, default=DEFAULT_FEEDBACK_LEVEL,
                        help=FEEDBACK_HELP)
    parser.add_argument('--seed-base', type=int,
                        help='LM Studio only: repetition i uses base+i (default: 42)')
    parser.add_argument('--initial-from', help='Level 3 Level 2 source batch name, auto or fresh')
    parser.add_argument('--initial-hash', help=argparse.SUPPRESS)
    parser.add_argument('--neutral-initial', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--shared-initial', help=argparse.SUPPRESS)
    parser.add_argument('--initial-state-hash', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.neutral_initial or args.shared_initial:
        if (args.initial_from or args.iters != 1 or args.neutral_initial != (args.feedback_level == 0)
                or (args.neutral_initial and args.shared_initial)):
            parser.error('Incompatible shared study options')

    if not 0 <= args.max_repairs <= 30 or args.iters < 1:
        parser.error('--max-repairs must be between 0 and 30 and iters must be positive')
    try:
        validate_response_retries(args.max_response_retries)
        args.max_repairs = effective_max_repairs(args.max_repairs, args.feedback_level)
    except ValueError as error:
        parser.error(str(error))
    if args.iteration_index is not None and not 0 <= args.iteration_index < args.iters:
        parser.error('--iteration-index must be between 0 and iters - 1')
    local = MODELS[args.model][0] == 'lmstudio'
    if not local and args.seed_base is not None:
        parser.error('--seed-base is supported only for LM Studio models')
    try:
        seeds = seed_schedule(DEFAULT_SEED_BASE if args.seed_base is None else args.seed_base, args.iters) if local else [None] * args.iters
    except ValueError as error:
        parser.error(str(error))
    def interrupt(signum, frame):
        raise KeyboardInterrupt
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, interrupt)

    prd_path = os.path.join(BENCHMARK_DIR, args.task, "%s_PRD.md" % args.prd)
    if not os.path.isfile(prd_path):
        print("PRD not found: %s" % prd_path)
        exit(1)
    with open(prd_path, encoding="utf-8") as f:
        prd = f.read()

    outdir = os.path.join(OUTDIR_BASE, args.model, args.outdir)
    pipeline = "modeling" if args.modeling else "direct"
    pending = []
    # Check every existing trial before starting any missing trial or appending
    # settings. A rejected condition must leave the recorded experiment intact.
    iterations = range(args.iters) if args.iteration_index is None else [args.iteration_index]
    if (args.initial_from or args.shared_initial or args.neutral_initial) and not local:
        parser.error('--initial-from requires an LM Studio model')
    pairs = initial.resolve({'feedback_level': args.feedback_level, 'models': [args.model],
                             'projects': [args.task], 'pipelines': [pipeline], 'prd': args.prd,
                             'shared_initial': args.shared_initial, 'max_response_retries': args.max_response_retries,
                             'seeds': [seeds[i] for i in iterations]}, OUTDIR_BASE, BENCHMARK_DIR,
                            args.initial_from if args.initial_from is not None else
                            ('fresh' if args.feedback_level == 3 else None))
    for i in iterations:
        paired = pairs.get(initial.key(args.model, args.task, pipeline, seeds[i]))
        if args.shared_initial and args.initial_state_hash != paired.metadata['initial_state_hash']:
            parser.error('Common baseline changed after batch preflight')
        if args.initial_hash and (not paired or args.initial_hash != paired.metadata['initial_source_hash']):
            parser.error('Initial source changed after batch preflight')
        run_dir = os.path.join(outdir, "%s-%s-%s-iter-%d" % (args.task, args.prd, pipeline, i))
        state_path = Path(run_dir) / 'run.json'
        if state_path.exists():
            previous = json.loads(state_path.read_text())
            if (previous['status'] in TERMINAL_RESULTS
                    and previous.get('test_timezone') == TEST_TIMEZONE
                    and previous['max_repairs'] == args.max_repairs
                    and previous.get('repair_policy') == POLICY
                    and previous.get('max_response_retries') == args.max_response_retries
                    and previous['identity'].get('feedback_level') == args.feedback_level
                    and (args.feedback_level not in (1, 2, 3)
                         or previous['identity'].get('diagnostic_policy') == DIAGNOSTIC_POLICY)
                    and (args.feedback_level != 3 or previous['identity'].get('kg_policy') == KG_POLICY)
                    and previous['identity'].get('initial_policy') == (
                        SHARED_POLICY if args.shared_initial or args.neutral_initial else None)
                    and previous.get('initial_state_hash') == args.initial_state_hash
                    and previous.get('initial_source_hash') == (paired.metadata['initial_source_hash'] if paired else None)
                    and previous.get('initial_batch') == (paired.metadata['initial_batch'] if paired else None)
                    and previous['identity'].get('seed') == seeds[i]
                    and evaluation.managed_result(run_dir)['status'] == previous['status']):
                print('[*] Skip %s (%s)' % (run_dir, previous['status']))
                continue
            raise RuntimeError('Existing trial is incomplete or differs from this request; use a new outdir: ' + run_dir)
        if Path(run_dir).exists() and any(Path(run_dir).iterdir()):
            raise RuntimeError('Existing trial is incomplete; use a new outdir: ' + run_dir)
        pending.append((i, run_dir, paired))

    if pending:
        llm = make_llm(args.model)
        if isinstance(llm, LMStudio):
            llm.set_trial_options(seed=seeds[pending[0][0]], feedback_level=args.feedback_level)
        os.makedirs(outdir, exist_ok=True)
        log_gen_info(outdir, args, llm)

    for i, run_dir, paired in pending:
        print("[*] Generating %s" % run_dir)
        state = run_once(llm, args.task, prd, args.modeling, run_dir, max_repairs=args.max_repairs,
                         prd_name=args.prd, nth=i, feedback_level=args.feedback_level, seed=seeds[i],
                         max_response_retries=args.max_response_retries, paired=paired,
                         neutral_initial=args.neutral_initial)
        if state['status'] not in TERMINAL_RESULTS:
            raise SystemExit(1)

    print("All generations done!")


if __name__ == "__main__":
    main()
