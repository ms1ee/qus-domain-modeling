#!/usr/bin/env python3
"""Measure or run the PRD edit for a saved initial KG, outside the benchmark results."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import uuid

import generate
from config import MODELS
from kg.replay import load_diagnosis, replay_edit
from kg.schema import NORMAL_STOPS
from llm import make_llm
from lmstudio_runtime import Runtime, connection, load_profile
from run_batch import LOCAL_MODELS, experiment_lock, defer_lifecycle_interrupts


@contextmanager
def replay_model(model, seed):
    profile = load_profile(MODELS[model][1])
    identifier = 'qus-kg-replay-' + uuid.uuid4().hex[:16]
    env = profile['identifier_env']
    previous = os.environ.get(env)
    runtime = Runtime(profile, connection(profile)[0], identifier)
    loaded = None
    try:
        os.environ[env] = identifier
        with defer_lifecycle_interrupts():
            loaded = runtime.prepare(exclusive=True)
        llm = make_llm(model)
        llm.set_trial_options(seed=seed, feedback_level=3)
        yield llm
    finally:
        if previous is None:
            os.environ.pop(env, None)
        else:
            os.environ[env] = previous
        if loaded is not None:
            with defer_lifecycle_interrupts():
                runtime.unload(loaded['instance_reference'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Existing Level 3 trial directory, v11 to v19')
    parser.add_argument('destination', type=Path, help='New directory outside the original trial')
    parser.add_argument('--regeneration-scope',choices=['full','affected'],default='full')
    parser.add_argument('--measure-only', action='store_true', help='Count tokens without sampling')
    args = parser.parse_args(argv)
    if args.destination.exists():
        raise FileExistsError(args.destination)
    identity = json.loads((args.source/'run.json').read_text(encoding='utf-8'))['identity']
    task, model = identity['task'], identity['model']
    if task not in generate.BENCHMARKS or model not in LOCAL_MODELS:
        parser.error('Expected a known PRDBench project and a local LM Studio model')
    with experiment_lock():
        source = load_diagnosis(args.source, benchmark=Path(generate.BENCHMARK_DIR)/task,
            interface=generate.BENCHMARKS[task]['interface'],
            scored_items=dict(generate.evaluation.unit_test_items(task)))
        print(f'Validated {model}/{task}, seed={identity["seed"]}, '
              f'targets={len(source.context["selected_items"])}', flush=True)
        with replay_model(model, identity['seed']) as llm:
            report = replay_edit(source, args.destination, llm, code_generator=generate.run_code_trial,
                                 measure_only=args.measure_only,regeneration_scope=args.regeneration_scope)
    print(json.dumps({k: report[k] for k in ('status','initial_passed','candidate_passed','final_passed',
                                              'total','source_unchanged')}, ensure_ascii=False))
    return 0 if report['status'] in (*NORMAL_STOPS,'measured') else 1


if __name__ == '__main__':
    def interrupt(signum, frame):
        raise KeyboardInterrupt
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, interrupt)
    raise SystemExit(main())
