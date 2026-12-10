"""Conservative static traceability; never import generated or test code."""
import ast
import builtins
from pathlib import Path
import shlex

from artifacts import snapshot_hashes, source_digest
from .schema import Structure, digest


def _name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _name(node.value)
        return base + '.' + node.attr if base else ''
    return ''


def _aliases(tree, module=''):
    result = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                result[alias.asname or alias.name.split('.')[0]] = alias.name if alias.asname else alias.name.split('.')[0]
        elif isinstance(node, ast.ImportFrom):
            prefix = node.module or ''
            if node.level:
                parts = module.split('.')[:-node.level]
                prefix = '.'.join(parts + ([prefix] if prefix else []))
            if prefix.startswith('src.'):
                prefix = prefix[4:]
            for alias in node.names:
                result[alias.asname or alias.name] = '.'.join(x for x in (prefix, alias.name) if x)
    return result


def _fixture(node, aliases):
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        raw = _name(target)
        parts = raw.split('.')
        name = '.'.join([aliases.get(parts[0],parts[0]),*parts[1:]])
        if name == 'pytest.fixture':
            autouse = isinstance(decorator,ast.Call) and any(
                k.arg=='autouse' and isinstance(k.value,ast.Constant) and k.value.value is True
                for k in decorator.keywords)
            return True,autouse
    return False,False


def _resolve(raw, aliases, env, module, owner, symbols):
    if not raw:
        return None
    if raw.startswith('self.') and owner:
        candidate = owner + raw[4:]
        if candidate in symbols:
            return candidate
    parts = raw.split('.')
    for size in range(len(parts), 0, -1):
        prefix = '.'.join(parts[:size])
        base = env.get(prefix) or aliases.get(prefix)
        if base:
            candidate = '.'.join([base] + parts[size:])
            return candidate
    candidate = module + '.' + raw if module else raw
    return candidate if candidate in symbols else raw


def _scan(nodes, aliases, module, owner, symbols, extra_env=None):
    env = dict(extra_env or {})
    # Repeat to resolve assignment aliases without guessing object types.
    for _ in range(3):
        for root in nodes:
            for node in ast.walk(root):
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    value = node.value
                    raw = _name(value.func) if isinstance(value, ast.Call) else _name(value)
                    target = _resolve(raw, aliases, env, module, owner, symbols)
                    if target in symbols and symbols[target]['kind'] == 'class':
                        for name in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                            if _name(name):
                                env[_name(name)] = target
    targets, unknown = set(), []
    local_modules = {x['module'].split('.')[0] for x in symbols.values()}
    for root in nodes:
        for node in ast.walk(root):
            if not isinstance(node, ast.Call):
                continue
            raw = _name(node.func)
            target = _resolve(raw, aliases, env, module, owner, symbols)
            if target in symbols:
                targets.add(target)
            elif not raw:
                unknown.append('dynamic_call')
            elif raw == 'getattr' and node.args:
                base = _resolve(_name(node.args[0]), aliases, env, module, owner, symbols)
                if base and (base.split('.')[0] in local_modules or base in symbols):
                    unknown.append('dynamic_production_attribute')
            elif target and target.split('.')[0] in local_modules:
                unknown.append('unresolved_production_symbol:' + target)
    return targets, sorted(set(unknown)), env


def extract_structure(code_dir: Path, test_dir: Path, scored_items: dict) -> Structure:
    code_dir, test_dir = Path(code_dir), Path(test_dir)
    hashes = snapshot_hashes(code_dir)
    symbols, trees, definitions, unresolved, calls = {}, {}, {}, [], []
    for relative in hashes:
        if not relative.endswith('.py'):
            continue
        path = code_dir / relative
        text = path.read_text(encoding='utf-8')
        module = relative[:-3].replace('/', '.').removesuffix('.__init__')
        try:
            tree = ast.parse(text)
        except SyntaxError:
            unresolved.append({'source': relative, 'reason': 'code_parse_error'})
            continue
        trees[module] = tree
        lines = text.splitlines(keepends=True)
        def visit(body, prefix='', owner=None):
            for node in body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    qualname = prefix + node.name
                    identifier = module + '.' + qualname
                    kind = 'class' if isinstance(node, ast.ClassDef) else ('method' if owner else 'function')
                    symbols[identifier] = {'id': identifier, 'module': module, 'kind': kind, 'path': relative,
                        'start_line': node.lineno, 'end_line': node.end_lineno,
                        'text': ''.join(lines[node.lineno - 1:node.end_lineno]), 'sha256': hashes[relative]}
                    definitions[identifier] = (node, module, owner)
                    if isinstance(node, ast.ClassDef):
                        visit(node.body, qualname + '.', identifier)
        visit(tree.body)
    for identifier, (node, module, owner) in definitions.items():
        if symbols[identifier]['kind'] == 'class':
            init = identifier + '.__init__'
            if init in symbols:
                calls.append((identifier, init))
            continue
        targets, unknown, _ = _scan([node], _aliases(trees[module], module), module, owner, symbols)
        calls.extend((identifier, target) for target in sorted(targets))
        unresolved.extend({'source': identifier, 'reason': x} for x in unknown)

    metrics = {}
    for metric, commands in dict(scored_items).items():
        all_targets, test_ids, problems, test_targets = set(), [], [], {}
        for command in commands:
            test_id = 'test:' + digest(command)[:20]
            test_ids.append(test_id)
            test_targets.setdefault(test_id,set())
            selected = [word for word in shlex.split(command) if '.py' in word and not word.startswith('-')]
            if not selected:
                problems.append('no_explicit_test_path')
            for selector in selected:
                filename, *parts = selector.split('::')
                rel = Path(filename)
                if rel.is_absolute() or '..' in rel.parts:
                    problems.append('invalid_test_path')
                    continue
                if rel.parts and rel.parts[0] == test_dir.name:
                    rel = Path(*rel.parts[1:])
                path = test_dir / rel
                if path.is_symlink() or not path.is_file():
                    problems.append('test_file_unavailable')
                    continue
                try:
                    tree = ast.parse(path.read_text(encoding='utf-8'))
                except (SyntaxError, UnicodeError):
                    problems.append('test_parse_error')
                    continue
                aliases = _aliases(tree)
                functions, fixtures = [], {}
                for node in tree.body:
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        fixtures[node.name] = node
                        if not parts or node.name == parts[0].split('[')[0]:
                            if node.name.startswith('test_'):
                                functions.append((node, []))
                    elif isinstance(node, ast.ClassDef) and (not parts or node.name == parts[0]):
                        for fun in node.body:
                            if isinstance(fun, ast.FunctionDef) and fun.name.startswith('test_'):
                                if len(parts) < 2 or fun.name == parts[1].split('[')[0]:
                                    arguments={a.arg for a in fun.args.args}
                                    setup=[n for n in node.body if isinstance(n,ast.FunctionDef) and
                                        (n.name in ('setup_method','setUp') or
                                         (_fixture(n,aliases)[0] and (n.name in arguments or _fixture(n,aliases)[1])))]
                                    functions.append((fun, setup))
                if not functions:
                    problems.append('test_function_unresolved')
                for fun, setup in functions:
                    dependencies = list(setup)
                    for arg in fun.args.args:
                        if arg.arg in fixtures and _fixture(fixtures[arg.arg],aliases)[0]:
                            dependencies.append(fixtures[arg.arg])
                    dependencies.extend(n for n in fixtures.values() if _fixture(n,aliases)[1])
                    # Include explicitly called local helpers, never unrelated tests.
                    seen = set()
                    pending = [fun, *dependencies]
                    nodes = []
                    while pending:
                        node = pending.pop()
                        if id(node) in seen:
                            continue
                        seen.add(id(node))
                        nodes.append(node)
                        pending.extend(fixtures[n.func.id] for n in ast.walk(node)
                            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in fixtures)
                    targets, unknown, _ = _scan(nodes, aliases, '', None, symbols)
                    all_targets.update(targets)
                    test_targets[test_id].update(targets)
                    problems.extend(unknown)
        if not all_targets:
            problems.append('no_production_target')
        # An unknown production call reachable from a target also makes the observation incomplete.
        reachable, pending = set(), list(all_targets)
        while pending:
            target = pending.pop()
            if target not in reachable:
                reachable.add(target)
                pending.extend(b for a, b in calls if a == target)
        if any(x['source'] in reachable for x in unresolved):
            problems.append('unresolved_reachable_call')
        metrics[str(metric)] = {'targets': sorted(all_targets), 'test_ids': sorted(set(test_ids)),
                                'test_targets':{key:sorted(value) for key,value in test_targets.items()},
                                'resolved': not problems, 'reasons': sorted(set(problems))}
        unresolved.extend({'source': 'metric:' + str(metric), 'reason': x} for x in sorted(set(problems)))
    return Structure(symbols, sorted(set(calls)), metrics, unresolved, source_digest(hashes))
