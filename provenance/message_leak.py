"""How much do failure messages reveal the expected answer?

Feedback level 3 shows the assertion/error message of each failing test case.
Many PRDBench tests embed the expected value in the message ("should be 4 yuan,
actually calculated as 3 yuan") or pytest prints the comparison ("assert 3 == 4").
This script measures how often that happens, so L2 (ids only) and L3 (with
messages) can be compared knowing how much answer information L3 carries.

Categories per failing case (first match wins):
  expected_value   message states the expected value in words (expected / should be / 应 / 应该)
  assert_compare   pytest comparison with two literal operands ("assert 3 == 4")
  error_only       an exception type/message without an expected value (ImportError, TypeError, ...)
  other            anything else (empty, truncated, opaque)

Usage:  python -m provenance.message_leak [--out analysis/provenance/message_leak.csv]
"""
import argparse
import collections
import csv
import json
import os
import re

from .localize import find_runs

EXPECTED = re.compile(r"\b(expected|should be|should equal|should return|must be|应|应该)\b", re.I)
COMPARE = re.compile(r"assert\s+[-\w.'\"\[\]() ]{1,60}\s*(==|!=|<=|>=|<|>|in|not in)\s*[-\w.'\"\[\]() ]{1,60}")
ERROR = re.compile(r"\b\w*(Error|Exception)\b")


def classify(msg):
    if not msg:
        return "other"
    if EXPECTED.search(msg):
        return "expected_value"
    if COMPARE.search(msg):
        return "assert_compare"
    if ERROR.search(msg):
        return "error_only"
    return "other"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-root", default="output")
    ap.add_argument("--out", default="analysis/provenance/message_leak.csv")
    a = ap.parse_args(argv)
    counts = collections.defaultdict(collections.Counter)
    for (task, prd, model, pipe), rlist in sorted(find_runs(a.output_root).items()):
        for rd in rlist:
            res = json.load(open(os.path.join(rd, "result.json"), encoding="utf-8"))
            for mid, v in res["items"].items():
                for c in v.get("cases", []):
                    if c.get("status") == "pass":
                        continue
                    k = classify(c.get("message") or "")
                    counts[(task, "vanilla" if prd == "vanilla" else "defect")][k] += 1
    rows = []
    for (task, kind), c in sorted(counts.items()):
        n = sum(c.values())
        rows.append({"task": task, "prd": kind, "failing_cases": n,
                     **{k: c[k] for k in ("expected_value", "assert_compare", "error_only", "other")},
                     "reveals_answer_share": round((c["expected_value"] + c["assert_compare"]) / n, 3) if n else 0})
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
