"""Statement-level units of generated code, for line-granular PRD linking.

A unit is the smallest piece of code a PRD item is compared with:
  - a simple statement (assignment, return, call, ...) with the comments on or right above its lines
  - the header of a compound statement (``if``/``for``/``while``/``with``/``try`` condition part)
  - one element of a module-level collection constant, e.g. one row ``(6000, True, 3)`` of
    ``FARE_TABLE``, so a table row can be told apart from its siblings

Units are reached by a test when coverage saw one of their lines executed during that test
inside a function body, or when an executed function read the constant they belong to.
Module-level lines executed at import time are not counted (every test would reach them).
"""
import ast
import io
import os
import tokenize
from collections import Counter

from .code_index import _Visitor
from .text import terms

COMPOUND = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try)


def _comment_lines(source):
    out = {}
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT:
                out[tok.start[0]] = tok.string
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return out


def _vocab(node_or_nodes):
    v = _Visitor()
    for n in node_or_nodes if isinstance(node_or_nodes, list) else [node_or_nodes]:
        if n is not None:
            v.visit(n)
    return v.vocab


class FileUnits:
    def __init__(self, rel, source):
        self.rel = rel
        self.units = {}          # uid -> Counter
        self.line_unit = {}      # line -> uid (function-body statements only)
        self.const_units = {}    # const name -> [uid]
        self.comments = _comment_lines(source)
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return
        self._module(tree)

    def _add(self, lo, hi, vocab, in_function):
        uid = f"{self.rel}:{lo}-{hi}"
        v = Counter(vocab)
        for ln in range(lo, hi + 1):
            if ln in self.comments:
                v.update(terms(self.comments[ln]))
        k = lo - 1                              # comment block directly above
        while k in self.comments:
            v.update(terms(self.comments[k]))
            k -= 1
        self.units[uid] = v
        if in_function:
            for ln in range(lo, hi + 1):
                self.line_unit.setdefault(ln, uid)
        return uid

    def _stmts(self, body, in_function):
        for st in body:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._stmts(st.body, True)
            elif isinstance(st, ast.ClassDef):
                self._stmts(st.body, in_function)
            elif isinstance(st, COMPOUND):
                first_body = st.body[0].lineno if st.body else st.end_lineno
                head = []
                for fld in ("test", "iter", "target"):
                    if hasattr(st, fld):
                        head.append(getattr(st, fld))
                if isinstance(st, (ast.With, ast.AsyncWith)):
                    head.extend(i.context_expr for i in st.items)
                self._add(st.lineno, max(st.lineno, first_body - 1), _vocab(head), in_function)
                self._stmts(st.body, in_function)
                for extra in ("orelse", "finalbody"):
                    self._stmts(getattr(st, extra, []) or [], in_function)
                for h in getattr(st, "handlers", []) or []:
                    self._add(h.lineno, h.lineno, _vocab(h.type), in_function)
                    self._stmts(h.body, in_function)
            else:
                self._add(st.lineno, st.end_lineno, _vocab(st), in_function)

    def _module(self, tree):
        for st in tree.body:
            if isinstance(st, (ast.Assign, ast.AnnAssign)) and getattr(st, "value", None) is not None:
                targets = st.targets if isinstance(st, ast.Assign) else [st.target]
                names = [t.id for t in targets if isinstance(t, ast.Name)]
                if not names:
                    continue
                val = st.value
                name_vocab = Counter()
                for nm in names:
                    name_vocab.update(terms(nm))
                uids = []
                if isinstance(val, (ast.List, ast.Tuple, ast.Set)) and len(val.elts) > 1:
                    for e in val.elts:
                        uids.append(self._add(e.lineno, e.end_lineno, name_vocab + _vocab(e), False))
                elif isinstance(val, ast.Dict) and len(val.keys) > 1:
                    for k, e in zip(val.keys, val.values):
                        lo = (k or e).lineno
                        uids.append(self._add(lo, e.end_lineno, name_vocab + _vocab([k, e]), False))
                else:
                    uids.append(self._add(st.lineno, st.end_lineno, name_vocab + _vocab(val), False))
                for nm in names:
                    self.const_units[nm] = uids
        self._stmts(tree.body, False)


def index_units(src_dir):
    """{relfile: FileUnits} for a run's src tree."""
    out = {}
    for root, _, files in os.walk(src_dir):
        for f in sorted(files):
            if f.endswith(".py"):
                path = os.path.join(root, f)
                rel = os.path.relpath(path, src_dir)
                out[rel] = FileUnits(rel, open(path, encoding="utf-8", errors="replace").read())
    return out
