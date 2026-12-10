#!/usr/bin/env python3
import os, re, sys, csv, json, time, shlex, shutil, argparse, tempfile, subprocess
import xml.etree.ElementTree as ET
from collections import defaultdict

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
BENCHMARK_DIR = os.path.join(ROOT_DIR, "benchmark")
OUTDIR_BASE = os.path.join(ROOT_DIR, "output")

## Plan items not scored as unit tests: task -> {metric id: reason}
EXCLUDED = {
    "37": {"2.3.2": "interactive control (stdin), shell stage",
           "2.3.3": "interactive control (stdin), shell stage"},
    "7": {"2.5.4": "\"Opening\" heatmap is not defined in the PRD (first move vs all moves); original test was assert True"},
    "4": {"0.3.1": "runs the whole evaluation/tests/ directory; duplicates the other items",
          "2.2.1": "placeholder test (body is `pass`)",
          "2.2.2": "placeholder test (body is `pass`)"},
    "25": {"3.1a": "test module imports psutil (not in the env); also calls many methods the PRD does not define",
           "3.1b": "needs psutil (process memory measurement), not in the env",
           "3.2a": "checks for a fixed list of source files not named in the PRD",
           "3.2b": "static code inspection (comment coverage ratio), not PRD behavior",
           "3.3a": "counts the test files in evaluation/tests (always passes; not about the generated code)"},
    "43": {"2.4.3": "depends on the wall clock (time.time() deadlines); WSL2 clock jumps make even the reference implementation fail 1-2 of 10 runs"},
}
TIMEOUT = 60  # seconds per testcase (pytest call)

# feedback level 0 runs have no -fb suffix
RUN_DIR = re.compile(r"^(\d+)-(.+)-(direct|modeling)(?:-fb(\d))?-iter-(\d+)$")
RESULT_NAME = "result.json"


def unit_test_items(task):
    with open(os.path.join(BENCHMARK_DIR, task, "evaluation", "detailed_test_plan.json")) as f:
        plan = json.load(f)
    items = []
    for t in plan:
        # "2.1.4b List Validation - Format Error" -> id "2.1.4b", title "List Validation - Format Error"
        metric, title = t["metric"].split(" ", 1)
        if t["type"] != "unit_test" or metric in EXCLUDED.get(task, {}):
            continue
        items.append((metric, title.strip(), [c["test_command"] for c in t["testcases"]]))
    return items


def other_types(task):
    with open(os.path.join(BENCHMARK_DIR, task, "evaluation", "detailed_test_plan.json")) as f:
        plan = json.load(f)
    counts = defaultdict(int)
    for t in plan:
        if t["type"] != "unit_test":
            counts[t["type"]] += 1
    return dict(counts)


def short_message(output):
    lines = [l for l in output.splitlines() if l.startswith(("E ", "SKIPPED"))]
    return "\n".join((lines or output.splitlines()[-15:])[:10])


def junit_status(path):
    # skipped tests exit with 0, so read the per-test outcome from the JUnit report
    try:
        cases = ET.parse(path).getroot().iter("testcase")
    except (OSError, ET.ParseError):
        return "error"
    status = None
    for tc in cases:
        if tc.find("error") is not None:
            return "error"
        if tc.find("failure") is not None:
            status = "fail"
        elif tc.find("skipped") is not None and status is None:
            status = "skip"
        elif status is None:
            status = "pass"
    return status or "error"  # no test collected


def run_item(workspace, test_command):
    args = shlex.split(test_command)
    assert args[0] == "pytest", test_command
    junit = os.path.join(workspace, "junit.xml")
    if os.path.exists(junit):
        os.remove(junit)
    cmd = [sys.executable, "-m", "pytest"] + args[1:] + ["-q", "-rs", "-p", "no:cacheprovider", "--junitxml", junit]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    start = time.time()
    try:
        p = subprocess.run(cmd, cwd=workspace, env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return "timeout", TIMEOUT, "timeout after %ds" % TIMEOUT
    duration = round(time.time() - start, 2)
    # pass / fail (assertion) / error (import, collection, no test) / skip; only pass scores
    status = junit_status(junit)
    message = "" if status == "pass" else short_message(p.stdout + p.stderr)
    return status, duration, message


def score_src(src, task):
    """Run the scored unit tests on a src/ directory. Returns items, passed, total."""
    items = unit_test_items(task)
    result = {"items": {}}
    with tempfile.TemporaryDirectory(prefix="prdbench-eval-") as workspace:
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(workspace, "src"))
        shutil.copytree(os.path.join(BENCHMARK_DIR, task, "evaluation"),
                        os.path.join(workspace, "evaluation"))
        for metric, title, commands in items:
            cases = []
            for test_command in commands:
                status, duration, message = run_item(workspace, test_command)
                case = {"node": test_command.split("pytest ", 1)[1], "status": status, "duration": duration}
                if message:
                    case["message"] = message
                cases.append(case)
            # an item passes only if all of its testcases pass
            failed = [c["status"] for c in cases if c["status"] != "pass"]
            result["items"][metric] = {"title": title, "status": failed[0] if failed else "pass",
                                       "cases": cases}
    result["passed"] = sum(v["status"] == "pass" for v in result["items"].values())
    result["total"] = len(items)
    return result


def round_dirs(run_dir):
    rounds = os.path.join(run_dir, "rounds")
    if not os.path.isdir(rounds):
        return []
    return [os.path.join(rounds, d) for d in sorted(os.listdir(rounds))]


def finalize_run(run_dir, meta, scores):
    """result.json of a run: the final round's result, plus the score of every round."""
    result = dict(meta, excluded=EXCLUDED.get(meta["task"], {}), not_evaluated=other_types(meta["task"]))
    result.update(scores[-1])
    if len(scores) > 1 or meta["feedback"] > 0:
        passed = [s["passed"] for s in scores]
        result["rounds"] = passed
        result["initial_passed"], result["final_passed"] = passed[0], passed[-1]
        result["gain"] = passed[-1] - passed[0]
        result["best_passed"] = max(passed)
        result["first_all_pass_round"] = next(
            (i for i, s in enumerate(scores) if s["passed"] == s["total"]), None)
    with open(os.path.join(run_dir, RESULT_NAME), "w") as f:
        json.dump(result, f, indent=2)
    return result


def evaluate_run(run_dir, meta):
    rounds = round_dirs(run_dir)
    if not rounds:
        return finalize_run(run_dir, meta, [score_src(os.path.join(run_dir, "src"), meta["task"])])
    # feedback run: re-score every round (the feedback that was sent stays as recorded)
    scores = []
    for d in rounds:
        score = score_src(os.path.join(d, "src"), meta["task"])
        with open(os.path.join(d, RESULT_NAME), "w") as f:
            json.dump(score, f, indent=2)
        scores.append(score)
    return finalize_run(run_dir, meta, scores)


def summarize(outdir, results):
    for r in results:
        r.setdefault("feedback", 0)  # results written before feedback levels existed
    key = lambda r: (r["task"], r["prd"], r["pipeline"], r["feedback"])
    metrics = sorted({m for r in results for m in r["items"]})
    with open(os.path.join(outdir, "summary.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["task", "prd", "pipeline", "feedback", "iter", "initial_passed", "passed", "total",
                    "rounds"] + metrics)
        for r in sorted(results, key=lambda r: key(r) + (r["iter"],)):
            rounds = r.get("rounds", [r["passed"]])
            w.writerow([r["task"], r["prd"], r["pipeline"], r["feedback"], r["iter"], rounds[0],
                        r["passed"], r["total"], " ".join(map(str, rounds))] +
                       [int(r["items"][m]["status"] == "pass") if m in r["items"] else "" for m in metrics])

    groups = defaultdict(list)
    for r in results:
        groups[key(r)].append(r)
    rate = {k: sum(r["passed"] / r["total"] for r in v) / len(v) for k, v in groups.items()}
    for k in sorted(groups):
        task, prd, pipeline, feedback = k
        runs = groups[k]
        line = "%s %s %s fb%d: %.1f%% (%d iters)" % (task, prd, pipeline, feedback, rate[k] * 100, len(runs))
        if feedback > 0:
            initial = sum(r["rounds"][0] / r["total"] for r in runs) / len(runs)
            repairs = sum(len(r["rounds"]) - 1 for r in runs) / len(runs)
            line += "  initial %.1f%% -> final %+.1f%%p, %.1f repairs" % (
                initial * 100, (rate[k] - initial) * 100, repairs)
        base = (task, "vanilla", pipeline, feedback)
        if prd != "vanilla" and base in rate:
            line += "  delta vs vanilla: %+.1f%%p" % ((rate[k] - rate[base]) * 100)
        print(line)
        for m in sorted(runs[0]["items"]):
            ok = sum(r["items"][m]["status"] == "pass" for r in runs)
            if ok < len(runs):
                statuses = sorted({r["items"][m]["status"] for r in runs} - {"pass"})
                print("  %-7s %d/%d [%s]" % (m, ok, len(runs), ",".join(statuses)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("outdir", help="output/<model>/<outdir>")
    parser.add_argument("--force", action="store_true", help="re-evaluate runs that have result.json")
    args = parser.parse_args()

    outdir = os.path.join(OUTDIR_BASE, args.model, args.outdir)
    if not os.path.isdir(outdir):
        print("Output directory not found: %s" % outdir)
        exit(1)

    results = []
    for name in sorted(os.listdir(outdir)):
        m = RUN_DIR.match(name)
        run_dir = os.path.join(outdir, name)
        if not m or not os.path.isfile(os.path.join(run_dir, "usage.json")):
            continue
        result_path = os.path.join(run_dir, RESULT_NAME)
        if os.path.isfile(result_path) and not args.force:
            with open(result_path) as f:
                results.append(json.load(f))
            continue
        print("[*] Evaluating %s" % name)
        meta = {"task": m.group(1), "prd": m.group(2), "pipeline": m.group(3),
                "feedback": int(m.group(4) or 0), "iter": int(m.group(5))}
        r = evaluate_run(run_dir, meta)
        print("  passed %d/%d" % (r["passed"], r["total"]))
        results.append(r)

    if not results:
        print("No generated runs in %s" % outdir)
        exit(1)
    print()
    summarize(outdir, results)


if __name__ == "__main__":
    main()
