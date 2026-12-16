"""Trial-local code observations shared by L1–L3. No graph traversal or test excerpts."""
import ast
import hashlib
import re
import warnings

from provenance.loadability import Loadability, _defined
from provenance.locations import interface_links
from telemetry import BLOCKED, failure_category


def _bindings(tree, file, messages, modules):
    """Require a generated frame and a matching name load. Discard the selector text."""
    exports = _defined(tree)
    if exports is None:
        return
    frame = re.compile(r'(?:^|[/"])src/' + re.escape(file) + r'(?::|", line )(\d+)\b', re.M)
    targets = {(line, name) for msg in messages for line in frame.findall(msg)
               for name in re.findall(r"\bNameError: name ['\"](\w+)['\"] is not defined", msg)}
    if not targets:
        return
    deferred = set()
    if any(isinstance(n, ast.ImportFrom) and n.module == '__future__'
           and any(a.name == 'annotations' for a in n.names) for n in tree.body):
        for node in ast.walk(tree):
            for field in ('annotation', 'returns'):
                annotation = getattr(node, field, None)
                if annotation is not None:
                    deferred.update(ast.walk(annotation))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Name) or not isinstance(node.ctx, ast.Load) or node in deferred:
            continue
        if (str(node.lineno), node.id) not in targets or node.id in exports:
            continue
        providers = sorted(m for m, names in modules.items() if node.id in names)
        hint = f' Interface lists it under {providers[0]}.' if len(providers) == 1 else ''
        yield file, node.lineno, 'missing_binding', (
            f'Check the binding for {node.id} before use. No top-level definition or import found.' + hint)


def _public_issues(loader, messages):
    for file, tree in loader.trees.items():
        yield from _bindings(tree, file, messages, loader.modules)
        module = loader.records[file]['module']
        if module not in loader.modules:
            continue
        exports = _defined(tree)
        if exports is not None and file.endswith('/__init__.py'):
            for name in sorted(loader.modules[module] - exports):
                child = file.removesuffix('__init__.py') + name + '.py'
                if child not in loader.trees or not any(
                        isinstance(n, ast.ClassDef) and n.name == name for n in loader.trees[child].body):
                    continue
                use = re.compile(r'\b' + re.escape(name) + r'\s*\(|\bisinstance\([^\n]*,\s*'
                                 + re.escape(name) + r'\s*\)')
                if any(use.search(msg) and ("'module' object is not callable" in msg
                       or 'isinstance() arg 2 must be a type' in msg) for msg in messages):
                    yield file, 1, 'callable_export', (
                        f'{child} defines class {name}, but {module} does not directly export it. '
                        'Check whether the package exposes a module instead of the callable class.')
        for cls in tree.body:
            if not isinstance(cls, ast.ClassDef) or cls.bases or cls.keywords or cls.decorator_list:
                continue
            members = _defined(cls)
            if members is None or '__getattribute__' in members:
                continue
            for mod, qualified in sorted(loader.callables):
                owner, _, method = qualified.partition('.')
                if mod != module or owner != cls.name or not method or method in members:
                    continue
                pattern = rf"['\"]{re.escape(owner)}['\"] object has no attribute ['\"]{re.escape(method)}['\"]"
                if any(re.search(pattern, msg) for msg in messages):
                    yield file, cls.lineno, 'missing_method', (
                        f'Interface requires {qualified}. No direct method declaration found. '
                        'Check spelling and the public signature.')


def code_issues(root, fixed, validation):
    """Use errors only to select facts corroborated by generated source or public declarations."""
    loader = None
    interface = fixed.get('interface') or ''
    grouped = {}
    for mid, item in validation['items'].items():
        cases = [case for case in item['cases'] if case.get('status') != 'pass']
        categories = {failure_category(case) for case in cases}
        messages = [case.get('message') or '' for case in cases]
        if any(re.search(r'^E\s+(?:TypeError|NameError|AttributeError):', m, re.M) for m in messages):
            categories.add('runtime_error')
        if not categories.intersection(BLOCKED | {'runtime_error', 'test_error'}):
            continue
        if loader is None:
            files = {p.relative_to(root).as_posix(): p for p in root.rglob('*.py') if p.is_file()
                     and 'src/' + p.relative_to(root).as_posix() not in fixed.get('provided_files', {})}
            loader = Loadability(files, interface.splitlines())
        findings = list(_public_issues(loader, messages))
        for link in interface_links(root, interface, categories, cases, (), loader=loader):
            if link['file'] in loader.records:
                findings.extend((link['file'], f['line'], f['kind'], f['detail']) for f in link['findings'])
        # A broken generated module can fail before a public declaration is resolvable.
        for file, row in loader.records.items():
            if any(re.search(r'(?:^|[/"])src/' + re.escape(file) + r'(?::|", line |\))', m, re.M)
                   for m in messages):
                findings.extend((file, f['line'], f['kind'], f['detail']) for f in row['findings']
                                if f['kind'] == 'syntax')
        for key in dict.fromkeys(findings):
            grouped.setdefault(key, []).append(mid)
    return [dict(file=file, line=line, kind=kind, detail=detail, metrics=ids)
            for (file, line, kind, detail), ids in sorted(grouped.items())]


def issue_text(issues, level):
    if not issues or level not in (1, 2, 3):
        return ''
    lines = ['Possible implementation issues in the active source:']
    for finding in issues[:5]:
        refs = ' | metrics ' + ', '.join(finding['metrics']) if level >= 2 else ''
        lines.append(f"{finding['file']} L{finding['line']} | {finding['detail']}{refs}")
    return '\n'.join(lines)


def _snapshot(root):
    """Preserve paths and module statements. A parse failure is never a match."""
    modules, functions = {}, {}
    try:
        for path in sorted(root.rglob('*.py')):
            file = path.relative_to(root).as_posix()
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', SyntaxWarning)
                tree = ast.parse(path.read_text(encoding='utf-8'))
            modules[file] = hashlib.sha256(ast.dump(tree).encode()).hexdigest()
            for node in tree.body:
                members = node.body if isinstance(node, ast.ClassDef) else (node,)
                for fn in members:
                    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        owner = node.name + '.' if fn is not node else ''
                        key = f'{file}::{owner}{fn.name}'
                        functions[key] = None if key in functions else ast.unparse(fn)
    except (SyntaxError, ValueError, OSError, OverflowError, RecursionError):
        return None, {}
    return modules or None, {k: fn for k, fn in functions.items() if fn is not None}


def _first_edit(before, after):
    a, b = before.splitlines(), after.splitlines()
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    line = (a if start < len(a) else b)[start]
    indent = len(line) - len(line.lstrip())
    parent = next((s.strip() for s in reversed(a[:start]) if s.strip() and
                   len(s) - len(s.lstrip()) < indent), '')
    context = parent if parent.startswith(('if ', 'elif ', 'for ', 'while ')) else ''
    def clip(line):
        return re.sub(r'<(?=/?[A-Za-z])', '&lt;', line.strip())[:160]
    return dict(context=clip(context), before=clip(a[start]) if start < len(a) else '',
                after=clip(b[start]) if start < len(b) else '')


class Edits:
    """Retain evaluated snapshots only within one independent run."""
    def __init__(self):
        self.snapshots = {}

    def observe(self, number, root, parent):
        modules, current = _snapshot(root)
        history = list(reversed(self.snapshots.items()))
        previous = self.snapshots.get(parent, (None, {}))[1]
        self.snapshots[number] = modules, current
        match = next((i for i, (prior, _) in history if modules and modules == prior), None)
        changed = sorted(s for s in current if current[s] != previous.get(s))
        repeated = {}
        for via in changed:
            for i, (_, functions) in history:
                if functions.get(via) == current[via]:
                    repeated[via] = i
                    break
        examples = [dict(via=s, **_first_edit(previous[s], current[s]))
                    for s in [k for k in changed if k in previous][:3]]
        return dict(parent=parent, ast_comparable=modules is not None, ast_repeat_of_round=match,
                    repeated_functions=repeated, examples=examples)


def edit_text(records, level, offset=0):
    """A decline for L1 is a net decrease. Only L2/L3 may reveal individual losses."""
    attempts = [r for r in records if r.get('response_status') == 'complete' and r.get('counts_as_repair')]
    if not attempts or level not in (1, 2, 3):
        return ''
    rows = []
    last = attempts[-1]
    edit = last.get('edit_effect', {})
    repeat = edit.get('ast_repeat_of_round')
    if repeat is not None:
        rows.append(f"Request {last['round'] + offset} has the same Python AST as request {repeat + offset}. "
                    'Review the actual operation rather than formatting.')
    elif not edit and last.get('repeat_of_round') is not None:
        rows.append(f"Request {last['round'] + offset} left the active code unchanged.")
    for via, previous in list(edit.get('repeated_functions', {}).items())[:2]:
        rows.append(f'{via} repeats the implementation from request {previous + offset}.')
    for r in reversed(attempts):
        effect = r.get('edit_effect', {})
        before = effect.get('before_passed')
        if before is None or r.get('passed') is None:
            continue
        lost = r.get('item_changes', {}).get('regressed', []) if level >= 2 else []
        if before <= r['passed'] and not lost:
            continue
        total = r['total']
        text = f"Request {r['round'] + offset} | {before}/{total} → {r['passed']}/{total}."
        if lost:
            text += ' Newly failing metrics: ' + ', '.join(lost) + '.'
        if r.get('rollback_to_round') is not None:
            text += f" Restored request {r['rollback_to_round'] + offset}."
        rows.append(text)
        if effect['examples']:
            rows.append('Changes in that candidate (causality unknown):')
            for change in effect['examples'][:2]:
                context = ' | ' + change['context'] if change['context'] else ''
                rows.append(f"{change['via']}{context} | {change['before']} → {change['after']}")
        break
    return '\n'.join(rows)
