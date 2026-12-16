"""Static index of generated code and of the fixed unit tests.

Symbols are modules, classes and functions/methods of one run's ``src/``.
Each symbol carries a vocabulary (identifiers, string literals, docstrings and
comments) and the simple names it calls. Call resolution is by simple name
across the whole ``src/`` tree; this over-approximates dynamic dispatch and is
recorded as a limitation.
"""
import ast
import io
import os
import tokenize
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .text import terms
from .locations import statement_terms
from .spectrum import dependencies


@dataclass
class Symbol:
    sid: str            # "<relpath>::<qualname>"
    kind: str           # module | class | function
    name: str
    vocab: Counter = field(default_factory=Counter)
    calls: set = field(default_factory=set)
    file: str = ""
    lines: tuple = ()          # (first body line, last line) for functions; () otherwise
    assignments: dict = field(default_factory=dict)
    dependencies: list = field(default_factory=list)
    statements: dict = field(default_factory=dict)
    loads: set = field(default_factory=set)   # simple names read in the body
    self_calls: set = field(default_factory=set)  # direct self/cls calls, for static context only


def _comments(source):
    out = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT:
                out.append(tok.string)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return out


class _Visitor(ast.NodeVisitor):
    def __init__(self):
        self.vocab, self.calls, self.loads = Counter(), set(), set()
        self.self_calls = set()

    def visit_Name(self, n):
        self.vocab.update(terms(n.id))
        if isinstance(n.ctx, ast.Load):
            self.loads.add(n.id)

    def visit_Attribute(self, n):
        self.vocab.update(terms(n.attr))
        self.generic_visit(n)

    def visit_Constant(self, n):
        if isinstance(n.value, str):
            self.vocab.update(terms(n.value))
        elif isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            self.vocab.update(terms(str(n.value)))

    def visit_arg(self, n):
        self.vocab.update(terms(n.arg))

    def visit_Call(self, n):
        f = n.func
        if isinstance(f, ast.Name):
            self.calls.add(f.id)
        elif isinstance(f, ast.Attribute):
            self.calls.add(f.attr)
            if isinstance(f.value, ast.Name) and f.value.id in ('self', 'cls'):
                self.self_calls.add(f.attr)
        self.generic_visit(n)


def _scan(node):
    v = _Visitor()
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue   # nested definitions are their own symbols
        v.visit(child)
    return v


def index_src(src_dir):
    """Return {sid: Symbol} and {simple_name: [sid, ...]} for a run's src tree."""
    symbols, by_name = {}, {}

    def add(sym):
        symbols[sym.sid] = sym
        by_name.setdefault(sym.name, []).append(sym.sid)

    for root, directories, files in os.walk(src_dir):
        directories.sort()
        for f in sorted(files):
            if not f.endswith(".py"):
                continue
            path = os.path.join(root, f)
            rel = os.path.relpath(path, src_dir)
            source = Path(path).read_text(encoding="utf-8", errors="replace")
            try:
                tree = ast.parse(source)
            except (SyntaxError, ValueError, RecursionError):
                continue
            modname = rel[:-3].replace(os.sep, ".")
            mod = Symbol(f"{rel}::<module>", "module", modname.split(".")[-1])
            v = _scan(tree)
            mod.vocab.update(v.vocab)
            mod.vocab.update(terms(modname))
            for c in _comments(source):
                mod.vocab.update(terms(c))
            mod.calls |= v.calls
            mod.file = rel
            add(mod)

            # module-level constants: a symbol per assignment, with the comments right above it
            src_lines = source.splitlines()
            for stmt in tree.body:
                if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                    targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                    names = [t.id for t in targets if isinstance(t, ast.Name)]
                    if not names:
                        continue
                    c = Symbol(f"{rel}::{names[0]}", "const", names[0], file=rel)
                    for nm in names:
                        c.vocab.update(terms(nm))
                    cv = _Visitor()
                    cv.visit(stmt.value) if stmt.value is not None else None
                    c.vocab.update(cv.vocab)
                    k = stmt.lineno - 2
                    while k >= 0 and src_lines[k].strip().startswith("#"):
                        c.vocab.update(terms(src_lines[k]))
                        k -= 1
                    seg = "\n".join(src_lines[stmt.lineno - 1: stmt.end_lineno])
                    for cm in _comments(seg):
                        c.vocab.update(terms(cm))
                    add(c)

            def walk(node, prefix):
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        q = f"{prefix}.{child.name}" if prefix else child.name
                        kind = "class" if isinstance(child, ast.ClassDef) else "function"
                        s = Symbol(f"{rel}::{q}", kind, child.name)
                        s.vocab.update(terms(child.name))
                        doc = ast.get_docstring(child)
                        if doc:
                            s.vocab.update(terms(doc))
                        sv = _scan(child)
                        s.vocab.update(sv.vocab)
                        s.calls |= sv.calls
                        s.self_calls |= sv.self_calls
                        s.loads |= sv.loads
                        s.file = rel
                        if kind == "function" and child.body:
                            s.statements = statement_terms(child)
                            s.dependencies = dependencies(child)
                            if child.name == '__init__':
                                for target in ast.walk(child):
                                    if (isinstance(target, ast.Attribute) and isinstance(target.ctx, ast.Store)
                                            and isinstance(target.value, ast.Name) and target.value.id == 'self'):
                                        s.assignments.setdefault(target.lineno, []).append(target.attr)
                            s.lines = (child.body[0].lineno, child.end_lineno)
                        seg = ast.get_source_segment(source, child) or ""
                        for c in _comments(seg):
                            s.vocab.update(terms(c))
                        add(s)
                        walk(child, q)

            walk(tree, "")
    return symbols, by_name


def index_tests(test_dir, prefix="evaluation/tests"):
    """Map pytest node ids to the simple names each test may reach in src.

    Names are collected from the test body, from fixtures it requests that are
    defined in the same file or conftest.py, and from the test class's setup
    methods. Import aliases (``from m import A as B``) are resolved to ``A``.
    Module imports (``import m as gl``) let ``gl.f(...)`` resolve to ``f``.
    """
    nodes = {}
    conftest_fixtures = {}
    cpath = os.path.join(test_dir, "conftest.py")
    if os.path.exists(cpath):
        conftest_fixtures = _fixtures(ast.parse(Path(cpath).read_text(encoding="utf-8")), {})
    for f in sorted(os.listdir(test_dir)):
        if not (f.startswith("test_") and f.endswith(".py")):
            continue
        tree = ast.parse((Path(test_dir) / f).read_text(encoding="utf-8"))
        alias = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom):
                for a in n.names:
                    alias[a.asname or a.name] = a.name
        fixtures = dict(conftest_fixtures)
        fixtures.update(_fixtures(tree, alias))

        def names_in(fn):
            out = set()
            for n in ast.walk(fn):
                if isinstance(n, ast.Call):
                    if isinstance(n.func, ast.Name):
                        out.add(alias.get(n.func.id, n.func.id))
                    elif isinstance(n.func, ast.Attribute):
                        out.add(n.func.attr)
                elif isinstance(n, ast.Name) and n.id in alias:
                    out.add(alias[n.id])
            return out

        def add_test(fn, cls=None, cls_extra=()):
            if not fn.name.startswith("test"):
                return
            names = names_in(fn) | set(cls_extra)
            for a in fn.args.args:
                names |= fixtures.get(a.arg, set())
            node = f"{prefix}/{f}::{cls.name + '::' if cls else ''}{fn.name}"
            nodes[node] = names

        for top in tree.body:
            if isinstance(top, (ast.FunctionDef, ast.AsyncFunctionDef)):
                add_test(top)
            elif isinstance(top, ast.ClassDef):
                extra = set()
                for m in top.body:
                    if isinstance(m, ast.FunctionDef) and m.name in ("setup_method", "setUp", "setup_class", "setup"):
                        extra |= names_in(m)
                    if isinstance(m, ast.FunctionDef) and _is_fixture(m):
                        fixtures[m.name] = names_in(m)
                for m in top.body:
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        add_test(m, top, extra)
    return nodes


def _is_fixture(fn):
    for d in fn.decorator_list:
        src = ast.unparse(d) if hasattr(ast, "unparse") else ""
        if "fixture" in src:
            return True
    return False


def _fixtures(tree, alias):
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef) and _is_fixture(n):
            names = set()
            for c in ast.walk(n):
                if isinstance(c, ast.Call):
                    if isinstance(c.func, ast.Name):
                        names.add(alias.get(c.func.id, c.func.id))
                    elif isinstance(c.func, ast.Attribute):
                        names.add(c.func.attr)
            out[n.name] = names
    return out
