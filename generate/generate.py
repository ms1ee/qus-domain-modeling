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
from repair import run_trial, response_complete, finish_trial, evaluation
from context import ContextBudgetError
from experiment import (DEFAULT_FEEDBACK_LEVEL, DEFAULT_SEED_BASE, SUPPORTED_FEEDBACK_LEVELS,
                        iteration_seed, seed_schedule, effective_max_repairs)
from telemetry import DEFAULT_RESPONSE_RETRIES, POLICY, TERMINAL_RESULTS, validate_response_retries
from kg.schema import POLICY as KG_POLICY, validate_top_k, validate_scope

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
             kg_top_k=None, regeneration_scope=None):
    max_repairs = effective_max_repairs(max_repairs, feedback_level)
    validate_response_retries(max_response_retries)
    top_k = validate_top_k(kg_top_k, feedback_level)
    scope = validate_scope(regeneration_scope, feedback_level)
    if feedback_level == 3:
        from kg.controller import run_kg_trial
        if isinstance(llm, LMStudio):
            seed = iteration_seed(DEFAULT_SEED_BASE, nth) if seed is None else iteration_seed(seed, 0)
            llm.set_trial_options(seed=seed, feedback_level=3)
        elif seed is not None:
            raise ValueError('Explicit seed control is supported only for LM Studio models')
        return run_kg_trial(llm, task=task, prd=prd, use_modeling=use_modeling, run_dir=run_dir,
                            prd_name=prd_name, nth=nth, seed=seed, max_repairs=max_repairs,
                            max_response_retries=max_response_retries, top_k=top_k,
                            code_generator=run_code_trial, benchmark_dir=Path(BENCHMARK_DIR)/task, regeneration_scope=scope,
                            interface=BENCHMARKS[task]['interface'], scored_items=dict(evaluation.unit_test_items(task)))
    return run_code_trial(llm, task, prd, use_modeling, run_dir, max_repairs=max_repairs, prd_name=prd_name,
                          nth=nth, feedback_level=feedback_level, seed=seed, max_response_retries=max_response_retries)


def run_code_trial(llm, task, prd, use_modeling, run_dir, *, max_repairs=10, prd_name='vanilla', nth=0,
                   feedback_level=DEFAULT_FEEDBACK_LEVEL, seed=None,
                   max_response_retries=DEFAULT_RESPONSE_RETRIES, request_ledger=None, regeneration=None):
    if feedback_level == 3 and max_repairs != 0:
        raise ValueError('Level 3 inner generator cannot repair code')
    max_repairs = effective_max_repairs(max_repairs, feedback_level)
    validate_response_retries(max_response_retries)
    run_dir = Path(run_dir)
    if run_dir.exists() and any(run_dir.iterdir()):
        raise FileExistsError(f'Trial directory is not empty; use a new run name: {run_dir}')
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
    state = create_state(run_dir, identity, max_repairs=max_repairs, inputs={'benchmark': inputs},
                         settings=getattr(llm, 'settings', {}), max_response_retries=max_response_retries)
    try:
        evaluation.ensure_test_runner()
        provided = benchmark / 'src'
        if regeneration is not None:
            from kg.regeneration import copy_parent
            if feedback_level!=3:
                raise ValueError('Affected regeneration requires Level 3')
            copy_parent(regeneration,run_dir/'src')
        elif provided.is_dir():
            shutil.copytree(provided, run_dir / 'src')
        else:
            (run_dir / 'src').mkdir()
        domain = ''
        if use_modeling:
            state['phase'] = 'modeling'
            write_json(run_dir / 'run.json', state)
            modeling_prompt = MODELING_PROMPT % prd
            (run_dir / 'modeling-prompt.txt').write_text(modeling_prompt, encoding='utf-8')
            print('  [*] Modeling (once; frozen for all repairs)', flush=True)
            started = time.monotonic()
            try:
                if request_ledger is None:
                    modeling, usage = request_completion(llm, modeling_prompt)
                else:
                    modeling, usage = request_ledger.completion(llm, modeling_prompt, purpose='domain_generation')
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
        fixed = {'prd': prd, 'interface': BENCHMARKS[task]['interface'], 'domain_model': domain,
                 'provided_files': {'src/' + name: digest for name, digest in snapshot_hashes(provided).items()},
                 'output_reserve_tokens': api.get('output_reserve_tokens', 8192),
                 'template_margin_tokens': api.get('template_margin_tokens', 1024)}
        if regeneration is not None:
            fixed['regeneration']=regeneration['plan']
    except BaseException as error:
        status = ('interrupted' if isinstance(error, KeyboardInterrupt) else
                  'integrity_error' if isinstance(error, ArtifactIntegrityError) else
                  'context_limit' if isinstance(error, ContextBudgetError) else
                  'api_error' if state['phase'] == 'modeling' else 'validation_error')
        finish_trial(run_dir, state, status, error=error)
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
        return state
    return run_trial(llm, identity=identity, fixed=fixed, run_dir=run_dir, max_repairs=max_repairs, state=state,
                     max_response_retries=max_response_retries, request_ledger=request_ledger)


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
                (KG_POLICY if getattr(args, 'feedback_level', None) == 3 else POLICY,
                 getattr(args, 'max_response_retries', DEFAULT_RESPONSE_RETRIES)))
        if getattr(args, 'feedback_level', None) == 3:
            f.write("KG top-k: %d; repair target: PRD\n" % getattr(args, 'kg_top_k', 3))
            f.write("Regeneration scope: %s\n" % getattr(args,'regeneration_scope','full'))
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
                        help='0: initial evaluation only, keeping output retries; 1: score (default); '
                             '2: score and item outcomes; 3: KG-guided PRD repair and regeneration; '
                             '4: detailed failures (previously 3)')
    parser.add_argument('--regeneration-scope',choices=['full','affected'],
                        help='Level 3 only. Regenerate the whole program (default) or KG-linked files.')
    parser.add_argument('--kg-top-k', type=int, default=None,
                        help='Level 3 only: top PRD candidates including boundary ties (default 3; 1..10)')
    parser.add_argument('--seed-base', type=int,
                        help='LM Studio only: repetition i uses base+i (default: 42)')
    args = parser.parse_args()
    if not 0 <= args.max_repairs <= 30 or args.iters < 1:
        parser.error('--max-repairs must be between 0 and 30 and iters must be positive')
    try:
        validate_response_retries(args.max_response_retries)
        args.max_repairs = effective_max_repairs(args.max_repairs, args.feedback_level)
        args.kg_top_k = validate_top_k(args.kg_top_k, args.feedback_level)
        args.regeneration_scope = validate_scope(args.regeneration_scope,args.feedback_level)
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
    for i in iterations:
        run_dir = os.path.join(outdir, "%s-%s-%s-iter-%d" % (args.task, args.prd, pipeline, i))
        state_path = Path(run_dir) / 'run.json'
        if state_path.exists():
            previous = json.loads(state_path.read_text())
            if (previous['status'] in TERMINAL_RESULTS
                    and previous['max_repairs'] == args.max_repairs
                    and previous.get('repair_policy') == (KG_POLICY if args.feedback_level == 3 else POLICY)
                    and (args.feedback_level != 3 or (previous.get('feedback_policy') == KG_POLICY
                         and previous.get('kg_top_k') == args.kg_top_k
                         and previous.get('regeneration_scope') == args.regeneration_scope))
                    and previous.get('max_response_retries') == args.max_response_retries
                    and previous['identity'].get('feedback_level') == args.feedback_level
                    and previous['identity'].get('seed') == seeds[i]
                    and evaluation.managed_result(run_dir)['status'] == previous['status']):
                print('[*] Skip %s (%s)' % (run_dir, previous['status']))
                continue
            raise RuntimeError('Existing trial is incomplete or differs from this request; use a new outdir: ' + run_dir)
        if Path(run_dir).exists() and any(Path(run_dir).iterdir()):
            raise RuntimeError('Existing trial is incomplete; use a new outdir: ' + run_dir)
        pending.append((i, run_dir))

    if pending:
        llm = make_llm(args.model)
        if isinstance(llm, LMStudio):
            llm.set_trial_options(seed=seeds[pending[0][0]], feedback_level=args.feedback_level)
        os.makedirs(outdir, exist_ok=True)
        log_gen_info(outdir, args, llm)

    for i, run_dir in pending:
        print("[*] Generating %s" % run_dir)
        state = run_once(llm, args.task, prd, args.modeling, run_dir, max_repairs=args.max_repairs,
                         prd_name=args.prd, nth=i, feedback_level=args.feedback_level, seed=seeds[i],
                         max_response_retries=args.max_response_retries, kg_top_k=args.kg_top_k,
                         regeneration_scope=args.regeneration_scope)
        if state['status'] not in TERMINAL_RESULTS:
            raise SystemExit(1)

    print("All generations done!")


if __name__ == "__main__":
    main()
