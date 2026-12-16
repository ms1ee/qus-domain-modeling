"""Re-run the fixed unit tests of each generation run under coverage.

For every run directory this records, per pytest node, which src functions
actually executed (any body line hit while that test ran) and which
module-level constants those functions read. The run's own result.json stays
the source of pass/fail; this file only replaces the static call guess.

One pytest process per run with per-test coverage contexts (pytest-cov
``--cov-context=test``), so tests share a process here while the official
evaluator (eval/evaluate.py) runs each testcase separately. The pass/fail seen
here is stored next to the official status so any disagreement is visible.

No model is called. Idempotent: runs with an existing coverage file are skipped.

Usage:  python -m provenance.coverage_run [--only-defects] [--jobs 2]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor, as_completed

from .code_index import index_src
from .localize import find_runs

TIMEOUT = 600


def _nodes(run_dir):
    res = json.load(open(os.path.join(run_dir, "result.json"), encoding="utf-8"))
    nodes, official = [], {}
    for mid, v in res["items"].items():
        for c in v.get("cases", []):
            nodes.append(c["node"])
            official[c["node"]] = c["status"]
    return nodes, official


def _junit(path):
    out = {}
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return out
    for tc in root.iter("testcase"):
        cls, name, f = tc.get("classname", ""), tc.get("name", ""), tc.get("file")
        st = "pass"
        if tc.find("error") is not None:
            st = "error"
        elif tc.find("failure") is not None:
            st = "fail"
        elif tc.find("skipped") is not None:
            st = "skip"
        out[(cls, name)] = st
    return out


def _node_key(node):
    # "evaluation/tests/test_fare.py::TestFare::test_x" -> ("evaluation.tests.test_fare.TestFare", "test_x")
    parts = node.split("::")
    mod = parts[0][:-3].replace("/", ".")
    return (".".join([mod] + parts[1:-1]), parts[-1])


def cover_run(run_dir, bench_dir, out_path, task=None, timeout=None):
    """task: PRDBench id; derived from the run folder name when omitted (rounds/NN folders need it)."""
    nodes, official = _nodes(run_dir)
    if not nodes:
        return {"run": run_dir, "status": "no-tests"}
    task = task or os.path.basename(run_dir).split("-")[0]
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="prov-cov-") as ws:
        shutil.copytree(os.path.join(run_dir, "src"), os.path.join(ws, "src"))
        shutil.copytree(os.path.join(bench_dir, task, "evaluation"), os.path.join(ws, "evaluation"))
        cmd = [sys.executable, "-m", "pytest", *sorted(set(nodes)), "-q", "-p", "no:cacheprovider",
               "--cov=src", "--cov-context=test", "--cov-report=", "--junitxml", "junit.xml"]
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", COVERAGE_FILE=os.path.join(ws, ".coverage"))
        try:
            p = subprocess.run(cmd, cwd=ws, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                               text=True, timeout=timeout or TIMEOUT)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
        cov_json = os.path.join(ws, "cov.json")
        subprocess.run([sys.executable, "-m", "coverage", "json", "--show-contexts", "-o", cov_json],
                       cwd=ws, env=env, capture_output=True, text=True)
        statuses = _junit(os.path.join(ws, "junit.xml"))
        cov = json.load(open(cov_json)) if os.path.exists(cov_json) else {"files": {}}

    # executed lines per (file, node)
    hit = {}   # node -> {relfile: set(lines)}
    key_to_node = {_node_key(n): n for n in nodes}
    for fpath, fdata in cov.get("files", {}).items():
        rel = os.path.relpath(fpath, "src") if not os.path.isabs(fpath) else fpath.split("/src/", 1)[-1]
        for line, ctxs in fdata.get("contexts", {}).items():
            for ctx in ctxs:
                if not ctx:
                    continue
                base = ctx.rsplit("|", 1)[0]
                node = base if base in official else None
                if node is None:
                    # pytest-cov context is the nodeid; normalise leading paths if needed
                    for n in nodes:
                        if base.endswith(n.split("evaluation/", 1)[-1]):
                            node = n
                            break
                if node:
                    hit.setdefault(node, {}).setdefault(rel, set()).add(int(line))

    symbols, _ = index_src(os.path.join(run_dir, "src"))
    consts = {}
    for sid, s in symbols.items():
        if s.kind == "const":
            consts.setdefault((s.file, s.name), sid)
    per_node = {}
    for node in nodes:
        files = hit.get(node, {})
        executed = []
        for sid, s in symbols.items():
            if s.kind == "function" and s.lines and s.file in files:
                lo, hi = s.lines
                if any(lo <= ln <= hi for ln in files[s.file]):
                    executed.append(sid)
        read_consts = set()
        for sid in executed:
            s = symbols[sid]
            for nm in s.loads:
                c = consts.get((s.file, nm))
                if c:
                    read_consts.add(c)
        classes = {sid.rsplit(".", 1)[0] for sid in executed if "." in sid.split("::", 1)[1]}
        classes = {c for c in classes if c in symbols and symbols[c].kind == "class"}
        st = statuses.get(_node_key(node), "missing")
        per_node[node] = {"functions": sorted(executed), "classes": sorted(classes), "consts": sorted(read_consts),
                          "lines": {f: sorted(ls) for f, ls in files.items()},
                          "status_here": st, "status_official": official[node]}
    rec = {"run": run_dir, "seconds": round(time.time() - t0, 1), "timed_out": timed_out, "nodes": per_node}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    json.dump(rec, open(out_path, "w"), indent=1)
    agree = sum(v["status_here"] == v["status_official"] for v in per_node.values())
    return {"run": run_dir, "status": "ok", "agree": agree, "n": len(per_node), "seconds": rec["seconds"]}


def cov_path(out_root, run_dir):
    parts = run_dir.rstrip("/").split(os.sep)
    return os.path.join(out_root, parts[-3], parts[-2], parts[-1] + ".json")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-root", default="output")
    ap.add_argument("--bench", default="benchmark")
    ap.add_argument("--out", default="analysis/provenance/coverage")
    ap.add_argument("--only-defects", action="store_true")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true", help="re-run runs that already have a coverage file")
    a = ap.parse_args(argv)
    todo = []
    for (task, prd, model, pipe), rlist in sorted(find_runs(a.output_root).items()):
        if a.only_defects and prd == "vanilla":
            continue
        for rd in rlist:
            op = cov_path(a.out, rd)
            if a.force or not os.path.exists(op):
                todo.append((rd, op))
    if a.limit:
        todo = todo[: a.limit]
    print(f"{len(todo)} runs to cover", file=sys.stderr)
    done = 0
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        futs = {ex.submit(cover_run, rd, os.path.abspath(a.bench), op): rd for rd, op in todo}
        for f in as_completed(futs):
            done += 1
            try:
                r = f.result()
                print(f"[{done}/{len(todo)}] {r.get('status')} {os.path.basename(r['run'])} "
                      f"agree={r.get('agree')}/{r.get('n')} {r.get('seconds')}s", file=sys.stderr)
            except Exception as e:   # keep going; failures are listed, not hidden
                print(f"[{done}/{len(todo)}] ERROR {futs[f]}: {e!r}", file=sys.stderr)


if __name__ == "__main__":
    main()
