"""Small, syntactic observations on generated Python. Never execute generated code."""
import ast
from collections import defaultdict
import hashlib
import math
import re

from .locations import _public_attributes


class _StripDocs(ast.NodeTransformer):
    def generic_visit(self, node):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if ast.get_docstring(node, clean=False) is not None:
                del node.body[0]
        return super().generic_visit(node)


def _constant(expr):
    if isinstance(expr, ast.Constant) and type(expr.value) in (int, float):
        if abs(expr.value) <= 10**12 and math.isfinite(expr.value):
            return expr.value
    return None


def _label(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ''


def _insertion(node, assigned):
    """Recognize keyed adjacency writes. An unknown second write prevents a one-way inference."""
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return None
    if node.func.attr not in ('add', 'append') or len(node.args) != 1:
        return None
    base = node.func.value
    if isinstance(base, ast.Subscript):
        store, key = base.value, base.slice
    elif (isinstance(base, ast.Call) and isinstance(base.func, ast.Attribute)
          and base.func.attr == 'setdefault' and base.args):
        store, key = base.func.value, base.args[0]
    else:
        return None
    item = node.args[0]
    src = {'source', 'src', 'origin', 'start', 'from_node'}
    dst = {'dest', 'destination', 'dst', 'target', 'end', 'to_node'}
    a, b = _label(key), _label(item)
    sense = None
    if a in src:
        if (isinstance(key, ast.Attribute) and isinstance(key.value, ast.Name)
                and isinstance(item, ast.Name) and item.id == key.value.id):
            origin = assigned.get(item.id)
            if origin is None:
                sense = 'forward'
            elif (isinstance(origin, ast.Call) and len(origin.args) >= 2 and
                  _label(origin.args[0]) in dst and _label(origin.args[1]) in src):
                sense = 'reverse'
        elif b in dst:
            sense = 'forward'
    if a in dst:
        if b in src:
            sense = 'reverse'
        if (isinstance(item, ast.Call) and len(item.args) >= 2 and
                _label(item.args[0]) == a and _label(item.args[1]) in src and
                ast.dump(item.args[0]) == ast.dump(key)):
            sense = 'reverse'
    return ast.unparse(store), sense


def _steps(node, parents, assigned, parameters):
    """Compare the syntactic step width and the point where a step increments."""
    if not isinstance(node, ast.BinOp) or not isinstance(node.op, (ast.Div, ast.FloorDiv)):
        return
    divisor = _constant(assigned.get(node.right.id) if isinstance(node.right, ast.Name) else node.right)
    if not divisor or divisor <= 1:
        return
    parent = parents.get(node)
    rounding = None
    operand = node.left
    if isinstance(node.op, ast.FloorDiv):
        rounding = 'at'
        if isinstance(operand, ast.BinOp) and isinstance(operand.op, ast.Add):
            if _constant(operand.right) != divisor - 1 or not isinstance(divisor, int):
                return
            operand = operand.left
            rounding = 'after'
    elif (isinstance(parent, ast.Call) and len(parent.args) == 1 and
          ast.unparse(parent.func) in {'math.ceil', 'ceil', 'math.floor', 'floor'}):
        rounding = 'after' if _label(parent.func) == 'ceil' else 'at'
    if isinstance(operand, ast.Name) and operand.id in assigned:
        operand = assigned[operand.id]
    offset = None
    if isinstance(operand, ast.BinOp) and isinstance(operand.op, ast.Sub):
        offset = _constant(operand.right)
        operand = operand.left
    if not isinstance(operand, ast.Name) or operand.id not in parameters:
        return
    if offset is not None:
        yield 'offset', operand.id, offset
    yield 'rate', operand.id, divisor
    if rounding:
        yield 'rounding', operand.id, rounding


def _rank(node):
    """A tuple supplied to min is compared lexicographically."""
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id != 'min':
        return
    for arg in node.keywords:
        if arg.arg != 'key' or not isinstance(arg.value, ast.Lambda):
            continue
        body = arg.value.body
        parts = body.elts if isinstance(body, ast.Tuple) else [body]
        for i, term in enumerate(parts):
            if (isinstance(term, ast.Call) and _label(term.func) == 'len'
                    and len(term.args) == 1 and _label(term.args[0])):
                yield 'priority', _label(term.args[0]), i, term.lineno


def _transition(stmt, parent):
    if not isinstance(parent, ast.If) or stmt not in parent.body:
        return
    cond = parent.test
    if (isinstance(cond, ast.Compare) and len(cond.ops) == 1 and isinstance(cond.ops[0], ast.Eq)
            and ast.unparse(cond.left) == ast.unparse(stmt.targets[0])):
        start = _constant(cond.comparators[0])
        if isinstance(start, int):
            yield 'transition', f'{_label(cond.left)}:{start}', stmt.value.value, stmt.lineno


def _facts(fn):
    parents = {c: n for n in ast.walk(fn) for c in ast.iter_child_nodes(n)}
    # Nested definitions cannot be attributed to this function.
    if any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) for n in parents):
        return
    parameters = {a.arg for a in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs}
    stores = defaultdict(list)
    writes = defaultdict(list)
    for n in parents:
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            stmt = parents[n]
            stores[n.id].append(stmt.value if isinstance(stmt, (ast.Assign, ast.AnnAssign)) else None)
    assigned = {name: vals[0] for name, vals in stores.items() if len(vals) == 1}
    parameters.difference_update(stores)
    for n in parents:
        insert = _insertion(n, assigned)
        if insert:
            store, sense = insert
            writes[store].append((n.lineno, sense))
        yield from _rank(n)
        for kind, slot, value in _steps(n, parents, assigned, parameters):
            yield kind, slot, value, n.lineno
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            op, right = n.ops[0], n.comparators[0]
            if isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
                value = _constant(right)
                if value is not None and value > 0 and isinstance(n.left, ast.Name) and n.left.id in parameters:
                    closed = isinstance(op, (ast.LtE, ast.GtE))
                    lower = isinstance(op, (ast.Lt, ast.LtE))
                    yield 'boundary', f'{_label(n.left)}:{value:g}', ('lower' if closed == lower else 'upper'), n.lineno
            if isinstance(op, (ast.In, ast.NotIn)) and _label(right):
                parent = parents[n]
                comp = isinstance(parent, ast.comprehension) and n in parent.ifs
                adds = (isinstance(parent, ast.If) and parent.test == n and any(
                    isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)
                    and _label(s.value.func) == 'append' for s in parent.body))
                if comp or adds:
                    yield 'filter', _label(right), 'exclude' if isinstance(op, ast.NotIn) else 'include', n.lineno
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and _constant(n.value) is not None:
            attr = _label(n.targets[0])
            if attr in ('status', 'state'):
                yield 'state', attr, n.value.value, n.lineno
                yield from _transition(n, parents[n])
        if isinstance(n, ast.Call) and (isinstance(n.func, ast.Name) and n.func.id == 'sorted' or
                isinstance(n.func, ast.Attribute) and n.func.attr == 'sort'):
            if any(k.arg != 'reverse' for k in n.keywords):
                continue
            rev = n.keywords[0].value if n.keywords else ast.Constant(value=False)
            if isinstance(rev, ast.Constant) and type(rev.value) is bool:
                seq = n.args[0] if n.args else getattr(n.func, 'value', None)
                if _label(seq):
                    yield 'ordering', _label(seq), 'descending' if rev.value else 'ascending', n.lineno
    for store, rows in writes.items():
        directions = {v for _, v in rows}
        if directions in ({'forward'}, {'forward', 'reverse'}):
            yield 'direction', store, 'both' if 'reverse' in directions else 'forward', min(rows)[0]


def _settings(tree, interface):
    """Only report public configuration fields with simple declarations and no dynamic access."""
    loaded = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in {'getattr', 'vars', 'eval', 'exec', 'setattr'}:
            return
        if isinstance(node, ast.Attribute):
            if node.attr in {'__dict__', '__getattribute__', '__getattr__'}:
                return
            if isinstance(node.ctx, ast.Load):
                loaded.add(node.attr)
        if isinstance(node, ast.AugAssign):
            loaded.add(_label(node.target))
    for cls in tree.body:
        if not isinstance(cls, ast.ClassDef) or cls.bases or cls.keywords:
            continue
        if not re.search(r'(config|configuration|options|settings)$', cls.name, re.I):
            continue
        public = set()
        for line in interface.splitlines():
            if re.search(r'\b' + re.escape(cls.name) + r'\s*\(', line):
                public.update(_public_attributes(line))
        for stmt in cls.body:
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                if stmt.target.id in public:
                    yield cls.name, stmt.target.id, stmt.lineno, stmt.target.id in loaded
            if isinstance(stmt, ast.FunctionDef) and stmt.name == '__init__':
                for target in ast.walk(stmt):
                    if (isinstance(target, ast.Attribute) and isinstance(target.ctx, ast.Store)
                            and _label(target.value) == 'self' and target.attr in public):
                        yield cls.name, target.attr, target.lineno, target.attr in loaded


class SourceIndex:
    """Index unambiguous operations by symbol and slot across two snapshots."""
    def __init__(self, root, interface, *, hashes_only=False):
        self.hashes_only = hashes_only
        self.hashes, self.facts = {}, defaultdict(dict)
        for path in sorted(root.rglob('*.py')):
            try:
                self._index(path.relative_to(root).as_posix(), path.read_text(encoding='utf-8'), interface or '')
            except (OSError, SyntaxError, ValueError, RecursionError, OverflowError):
                continue

    def _index(self, file, text, interface):
        tree = ast.parse(text)
        observations = defaultdict(list)
        for cls, option, line, used in (() if self.hashes_only else _settings(tree, interface)):
            observations[(file+'::'+cls, 'option', option)].append((used, line))
        _StripDocs().visit(tree)

        def collect(body, prefix):
            for fn in body:
                if isinstance(fn, ast.ClassDef):
                    collect(fn.body, prefix + fn.name + '.')
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    name = prefix + fn.name
                    self.hashes[name] = hashlib.sha256(ast.dump(fn).encode()).hexdigest()
                    if self.hashes_only:
                        continue
                    for kind, slot, value, line in _facts(fn):
                        observations[(name, kind, slot)].append((value, line))
        collect(tree.body, file+'::')
        for (name, kind, slot), values in observations.items():
            if len(values) == 1:
                self.facts[name][kind, slot] = values[0]
