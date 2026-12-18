"""Shared failure-type classifier for scored test cases (Runner M result.json).
semantic : assertion failure (AssertionError or a bare assert) -> the code ran and gave a wrong value
runtime  : other exception while the test ran (KeyError, ValueError, AttributeError, custom errors)
load     : the code could not be imported or collected (ImportError, ModuleNotFoundError, SyntaxError, ...)
timeout  : test timed out
The categories follow the evaluator statuses (fail / error / timeout) plus the exception name in the message."""
import re
LOAD = {"ImportError", "ModuleNotFoundError", "SyntaxError", "IndentationError", "TabError"}
def case_type(case):
    st, msg = case.get("status"), case.get("message", "") or ""
    if st == "timeout": return "timeout"
    names = re.findall(r"\b([A-Z][A-Za-z]*(?:Error|Exception))\b", msg)
    if any(n in LOAD for n in names) or "ERROR collecting" in msg or "no tests ran" in msg: return "load"
    if st == "fail" and (not names or names[0] == "AssertionError"): return "semantic"
    return "runtime"
def item_type(item):
    """Type of a non-passing item: the most severe type among its failing cases (load > timeout > runtime > semantic)."""
    order = ["load", "timeout", "runtime", "semantic"]
    ts = [case_type(c) for c in item.get("cases", []) if c.get("status") != "pass"]
    for t in order:
        if t in ts: return t
    return "runtime"
