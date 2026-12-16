"""Test coverage spectra and local data dependencies. Only public paths leave this module."""
import ast
from collections import Counter
from math import sqrt

from telemetry import BLOCKED, failure_category


def spectra(items, graph):
    """Observe each identical pytest command/outcome/trace once, even if scored twice."""
    seen = set()
    passing, failing = Counter(), Counter()
    total_fail = total_pass = 0
    for metric, item in items.items():
        for i, case in enumerate(item['cases']):
            trace = case.get('pg_lines')
            if not trace or case['status'] not in ('pass', 'fail') or failure_category(case) in BLOCKED:
                continue
            node = (metric, i)
            graph.use_coverage(node, trace)
            if node not in graph.observed:
                continue
            lines = {(sid, line) for sid in graph.observed[node] for line in graph.executed.get((node, sid), ())}
            key = (case.get('node') or case.get('command') or node, case['status'], frozenset(lines))
            if key in seen:
                continue
            seen.add(key)
            failed = case['status'] != 'pass'
            total_fail += int(failed)
            total_pass += int(not failed)
            counts = failing if failed else passing
            counts.update(lines)
            counts.update({(sid, 0) for sid, _ in lines})
    def stats(key):
        f, p = failing[key], passing[key]
        return {'failed': f, 'passed': p, 'ochiai': round(f / sqrt(total_fail * (f+p)), 5) if f else 0.0}
    functions = {}
    for sid, line in sorted(failing.keys() | passing.keys()):
        if not line:
            functions[sid] = {**stats((sid, 0)), 'lines': {}}
        else:
            functions[sid]['lines'][line] = stats((sid, line))
    return {'failed': total_fail, 'passed': total_pass, 'functions': functions}


def dependencies(function):
    """Candidate def/use edges for straight-line local names, without crossing scope."""
    rows = []
    def walk(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            return
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Return, ast.If, ast.While)):
            expr = node.test if isinstance(node, (ast.If, ast.While)) else node.value
            if expr is not None:
                uses = {n.id for n in ast.walk(expr) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
                targets = node.targets if isinstance(node, ast.Assign) else [getattr(node, 'target', None)]
                defs = {n.id for n in targets if isinstance(n, ast.Name)}
                if isinstance(node, ast.AugAssign):
                    uses |= defs
                rows.append((node.lineno, defs, uses, isinstance(node, (ast.If, ast.While, ast.Return))))
        for child in ast.iter_child_nodes(node):
            walk(child)
    for statement in function.body:
        walk(statement)
    return rows


def slices(rows, hits):
    """Restrict to covered definitions feeding a covered return or predicate.

    Coverage is a set of lines, not a temporal trace. With competing definitions
    the value source is uncertain, so omit that edge.
    """
    definitions, ambiguous, result = {}, set(), []
    for line, defs, uses, sink in rows:
        if line not in hits:
            continue
        ancestors = set()
        for name in sorted(uses - ambiguous):
            if name in definitions:
                ancestors.update(definitions[name])
        if sink and ancestors:
            result.append(sorted(ancestors | {line}))
        for name in defs:
            if name in definitions and name not in uses:
                ambiguous.add(name)
            definitions[name] = ancestors | {line}
    return result
