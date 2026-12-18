#!/usr/bin/env python3
import os, re, sys, json, time, shutil, argparse, subprocess
from dotenv import load_dotenv
from config import *
from prompt import *
from llm import make_llm

sys.path.insert(0, os.path.join(ROOT_DIR, "eval"))
sys.path.insert(0, ROOT_DIR)  # provenance/ (feedback level 3)
import evaluate

load_dotenv(os.path.join(ROOT_DIR, ".env"))

CLARIFY_EDITS = []  # defect log edits for the simulated product owner (--clarify)
ORACLE_EDITS = []   # defect log edits for the location oracle (--oracle-loc)
ORACLE_RULE_LOC = "oracle-loc-draft-v1"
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


def clean_tags(path, content):
    """Tag cleanup rules of eval/README.md. Returns (content, removed line count, replaced)."""
    # a file block reopened after an unclosed first attempt: keep only the content after the reopen
    reopen = '<file path="%s">' % path
    replaced = reopen in content
    if replaced:
        content = content[content.rindex(reopen) + len(reopen):].lstrip("\n")
    lines = content.split("\n")
    kept = [l for l in lines if l.strip() not in ("</parameter>", "</invoke>")]
    return "\n".join(kept), len(lines) - len(kept), replaced


def extract_files(response):
    files, rejected, cleanup = {}, [], []
    for path, content in FILE_BLOCK.findall(response):
        norm = os.path.normpath(path.strip())
        if os.path.isabs(norm) or norm.startswith("..") or not norm.startswith("src" + os.sep):
            rejected.append(path)
            continue
        content, removed, replaced = clean_tags(path, content)
        if removed or replaced:
            cleanup.append("%s: removed %d line(s)%s" % (norm, removed, ", replaced" if replaced else ""))
        m = FENCE.match(content.strip())
        files[norm] = m.group(1) + "\n" if m else content
    return files, rejected, cleanup


def write_src(src, files, rejected, cleanup, task, log_dir):
    os.makedirs(src, exist_ok=True)  # also when the response has no file block
    for path, content in files.items():
        write_file(os.path.join(os.path.dirname(src), path), content)
    # provided files (benchmark/<task>/src/, e.g. data) overwrite any generated copy
    provided = os.path.join(BENCHMARK_DIR, task, "src")
    if os.path.isdir(provided):
        shutil.copytree(provided, src, dirs_exist_ok=True)
    if cleanup:
        write_file(os.path.join(log_dir, "tag_cleanup.txt"), "\n".join(cleanup) + "\n")
    print("  [*] Wrote %d file(s) under src/%s%s"
          % (len(files), ", rejected %s" % rejected if rejected else "",
             ", tag cleanup in %d file(s)" % len(cleanup) if cleanup else ""))


def oracle_loc_text(score):
    """Location oracle: for failed items targeted by a defect edit, where the defect is (not what was intended)."""
    lines = []
    for mid, item in score["items"].items():
        if item["status"] == "pass":
            continue
        for e in ORACLE_EDITS:
            if mid not in e.get("target_metrics", []):
                continue
            if e["modified"]:
                text = " ".join(e["modified"].split()).lstrip("-*").strip()
                lines.append(ORACLE_LOC_ITEM % (item["title"], e["section"], text))
            else:
                lines.append(ORACLE_LOC_SECTION % (item["title"], e["section"]))
    lines = list(dict.fromkeys(lines))
    return (ORACLE_LOC_HEADER + "\n" + "\n".join(lines)) if lines else None


def feedback_text(score, level, kg_block=None):
    if level == 1:
        return FEEDBACK_L1 % (score["passed"], score["total"])
    failed = ["- " + item["title"] for item in score["items"].values() if item["status"] != "pass"]
    if level == 3:
        return FEEDBACK_L3 % (score["passed"], score["total"], "\n".join(failed),
                              (kg_block or KG_UNAVAILABLE).rstrip())
    return FEEDBACK_L2 % (score["passed"], score["total"], "\n".join(failed))


def generate_with_feedback(llm, meta, codegen_prompt, run_dir, max_repairs, usage):
    """Generate, score, and send the score back as a new user turn, up to max_repairs times."""
    messages = [{"role": "user", "content": codegen_prompt}]
    usage["repairs"], scores, src = [], [], None
    for n in range(max_repairs + 1):
        round_dir = os.path.join(run_dir, "rounds", "%02d" % n)
        if n > 0:
            write_file(os.path.join(round_dir, "feedback.txt"), messages[-1]["content"])
        print("  [*] %s (round %d)" % ("Code generation" if n == 0 else "Repair", n))
        # the conversation prefix repeats in the next round, so always cache
        response, u, assistant = llm.send(messages, cache=True)
        messages.append(assistant)
        write_file(os.path.join(round_dir, "response.txt"), response)
        if n == 0:
            write_file(os.path.join(run_dir, "codegen_response.txt"), response)

        files, rejected, cleanup = extract_files(response)
        prev, src = src, os.path.join(round_dir, "src")
        if prev:  # files not in the response are kept
            shutil.copytree(prev, src)
        write_src(src, files, rejected, cleanup, meta["task"], round_dir)

        score = evaluate.score_src(src, meta["task"])
        with open(os.path.join(round_dir, evaluate.RESULT_NAME), "w") as f:
            json.dump(score, f, indent=2)
        scores.append(score)
        u.update(files=sorted(files), rejected_paths=rejected, passed=score["passed"])
        if n == 0:
            usage["codegen"] = u
        else:
            usage["repairs"].append(u)
        print("  [*] Round %d: passed %d/%d" % (n, score["passed"], score["total"]))
        answers = None
        if meta.get("clarify") and n > 0:  # questions are allowed in repair turns only
            from clarify import clarify_round
            answers, rec = clarify_round(response, CLARIFY_EDITS, round_dir)
            u["clarify"] = {"oracle_rule": rec["oracle_rule"], "asked": rec["asked"],
                            "matched": [a["matched_edit"] for a in rec["answered"]]}
            if rec["asked"]:
                print("  [*] Clarification: %d asked, matched %s" % (rec["asked"], u["clarify"]["matched"]))
        if score["passed"] == score["total"] or n == max_repairs:
            break
        kg_block = None
        if meta["feedback"] == 3:
            from provenance.loop import kg_round  # level 3 only: needs pytest-cov
            print("  [*] KG evidence (round %d)" % n)
            kg_block, kg_meta = kg_round(round_dir, run_dir, meta["task"], meta["prd"], BENCHMARK_DIR)
            u["kg"] = {k: kg_meta.get(k) for k in ("kg_policy", "ok", "error", "seconds", "failing_items",
                                                  "block_chars", "block_sha256", "used_coverage")}
            if not kg_meta.get("ok"):
                print("  [Warning] KG evidence failed: %s" % kg_meta.get("error"))
        fb_text = feedback_text(score, meta["feedback"], kg_block)
        if meta.get("oracle_loc"):
            block = oracle_loc_text(score)
            u["oracle_loc"] = {"rule": ORACLE_RULE_LOC, "lines": 0 if block is None else block.count("\n")}
            if block:
                fb_text += "\n\n" + block
        if meta.get("clarify"):
            if answers:
                fb_text += "\n\n" + answers
            messages.append({"role": "user", "content": REPAIR_PROMPT_CLARIFY % fb_text})
        else:
            messages.append({"role": "user", "content": REPAIR_PROMPT % fb_text})

    shutil.copytree(src, os.path.join(run_dir, "src"))
    evaluate.finalize_run(run_dir, meta, scores)


def run_once(llm, meta, prd, use_modeling, run_dir, max_repairs):
    task = meta["task"]
    usage = {}
    modeling_section = ""
    if use_modeling:
        modeling_prompt = MODELING_PROMPT % prd
        print("  [*] Modeling")
        modeling, usage["modeling"] = llm.chat(modeling_prompt)
        write_file(os.path.join(run_dir, "modeling.txt"), modeling)
        model = parse_json(modeling)
        usage["modeling"]["json_ok"] = model is not None
        if model is None:
            # keep the run: pass the raw answer as is and flag it
            print("  [Warning] Domain model is not valid JSON; passing raw text")
            modeling_section = MODELING_SECTION % modeling.strip()
        else:
            write_file(os.path.join(run_dir, "modeling.json"), json.dumps(model, indent=2))
            modeling_section = MODELING_SECTION % json.dumps(model, indent=2)

    packages = BENCHMARKS[task].get("packages")
    codegen_prompt = CODEGEN_PROMPT % {
        "packages": STDLIB_PLUS % ", ".join(packages) if packages else STDLIB_ONLY,
        "prd": prd, "modeling": modeling_section, "interface": BENCHMARKS[task]["interface"]}
    if meta["feedback"] > 0:
        generate_with_feedback(llm, meta, codegen_prompt, run_dir, max_repairs, usage)
    else:
        print("  [*] Code generation")
        # modeling: the domain model differs per iteration, so the prompt never repeats
        response, usage["codegen"] = llm.chat(codegen_prompt, cache=not use_modeling)
        write_file(os.path.join(run_dir, "codegen_response.txt"), response)
        files, rejected, cleanup = extract_files(response)
        write_src(os.path.join(run_dir, "src"), files, rejected, cleanup, task, run_dir)
        usage["files"] = sorted(files)
        usage["rejected_paths"] = rejected
    # usage.json marks a finished run
    write_file(os.path.join(run_dir, "usage.json"), json.dumps(usage, indent=2))


def log_gen_info(outdir, args):
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT_DIR, check=True,
                                capture_output=True, text=True).stdout.strip()
    except subprocess.CalledProcessError:
        commit = "none"
    with open(os.path.join(outdir, "gen.config"), "a") as f:
        f.write("Model: %s %s\n" % (args.model, MODELS[args.model][1]))
        f.write("Effort: %s, Max tokens: %d\n" % (EFFORT, MAX_TOKENS))
        f.write("Task: %s, PRD: %s, Pipeline: %s, Iterations: %d\n"
                % (args.task, args.prd, "modeling" if args.modeling else "direct", args.iters))
        f.write("Feedback: %d, Max repairs: %d\n"
                % (args.feedback, args.max_repairs if args.feedback else 0))
        if args.feedback == 3:
            from provenance.loop import KG_POLICY, PARAMS, MAX_LINKED, MAX_CODE, MAX_CONSTS, SHOW_CONFLICTS
            f.write("KG policy: %s\n" % KG_POLICY)
            f.write("KG params: %s, render: linked %d, code %d, consts %d, conflicts %s\n"
                    % (json.dumps(PARAMS, sort_keys=True), MAX_LINKED, MAX_CODE, MAX_CONSTS, SHOW_CONFLICTS))
        if args.oracle_loc:
            f.write("Oracle location: %s\n" % ORACLE_RULE_LOC)
        if args.clarify:
            from clarify import ORACLE_RULE, MAX_QUESTIONS, MIN_SHARED, MIN_SHARED_NOSEC
            f.write("Clarify: %s, max questions %d, min shared %d/%d\n"
                    % (ORACLE_RULE, MAX_QUESTIONS, MIN_SHARED, MIN_SHARED_NOSEC))
        f.write("Start Time: %d\n" % int(time.time()))
        f.write("Commit Hash: %s\n\n" % commit)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=list(MODELS))
    parser.add_argument("task", choices=list(BENCHMARKS))
    parser.add_argument("prd", help="vanilla or <type>_defect (benchmark/<task>/<prd>_PRD.md)")
    parser.add_argument("iters", type=int)
    parser.add_argument("outdir", help="output/<model>/<outdir>")
    parser.add_argument("--modeling", action="store_true", help="PRD -> Modeling -> Code")
    parser.add_argument("--feedback", type=int, choices=[0, 1, 2, 3], default=0,
                        help="test feedback: 0 none, 1 passed count, 2 + failed item titles, "
                             "3 = 2 + KG evidence (provenance/loop.py)")
    parser.add_argument("--max-repairs", type=int, default=5, help="repair rounds (feedback 1, 2, 3)")
    parser.add_argument("--oracle-loc", action="store_true",
                        help="feedback 2 + location of the defect edits targeting each failed item (defect log)")
    parser.add_argument("--clarify", action="store_true",
                        help="repair turns may ask the product owner (generate/clarify.py); feedback 2 or 3")
    args = parser.parse_args()

    prd_path = os.path.join(BENCHMARK_DIR, args.task, "%s_PRD.md" % args.prd)
    if not os.path.isfile(prd_path):
        print("PRD not found: %s" % prd_path)
        exit(1)
    with open(prd_path, encoding="utf-8") as f:
        prd = f.read()

    llm = make_llm(args.model)
    outdir = os.path.join(OUTDIR_BASE, args.model, args.outdir)
    os.makedirs(outdir, exist_ok=True)
    log_gen_info(outdir, args)

    if args.clarify and args.feedback not in (2, 3):
        print("--clarify needs --feedback 2 or 3")
        exit(1)
    if args.oracle_loc and (args.feedback != 2 or args.clarify):
        print("--oracle-loc needs --feedback 2 and no --clarify")
        exit(1)
    global CLARIFY_EDITS, ORACLE_EDITS
    if args.oracle_loc:
        from clarify import load_edits
        ORACLE_EDITS = load_edits(BENCHMARK_DIR, args.task, args.prd)  # kept out of meta and result.json
    if args.clarify:
        from clarify import load_edits
        # the simulated product owner only; kept out of meta so it never reaches result.json or prompts
        CLARIFY_EDITS = load_edits(BENCHMARK_DIR, args.task, args.prd)
    pipeline = "modeling" if args.modeling else "direct"
    fb = "-fb%d%s" % (args.feedback, "c" if args.clarify else ("o" if args.oracle_loc else "")) if args.feedback else ""
    for i in range(args.iters):
        run_dir = os.path.join(outdir, "%s-%s-%s%s-iter-%d" % (args.task, args.prd, pipeline, fb, i))
        if os.path.isfile(os.path.join(run_dir, "usage.json")):
            print("[*] Skip %s (done)" % run_dir)
            continue
        if os.path.isdir(run_dir):
            # unfinished run: start over so that no file of it remains
            print("[*] Remove unfinished %s" % run_dir)
            shutil.rmtree(run_dir)
        print("[*] Generating %s" % run_dir)
        meta = {"task": args.task, "prd": args.prd, "pipeline": pipeline,
                "feedback": args.feedback, "iter": i, "clarify": args.clarify, "oracle_loc": args.oracle_loc}
        run_once(llm, meta, prd, args.modeling, run_dir, args.max_repairs)

    print("All generations done!")


if __name__ == "__main__":
    main()
