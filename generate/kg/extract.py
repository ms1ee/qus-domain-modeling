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
    for node in tree.body:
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
    parts = raw.split('.')
    for size in range(len(parts), 0, -1):
        prefix = '.'.join(parts[:size])
        if prefix in env:
            base = env[prefix]
            return '.'.join([base] + parts[size:]) if base else None
        base = aliases.get(prefix)
        if base:
            candidate = '.'.join([base] + parts[size:])
            return candidate
    if raw.startswith('self.') and owner:
        candidate = owner + raw[4:]
        if candidate in symbols:
            return candidate
    candidate = module + '.' + raw if module else raw
    return candidate if candidate in symbols else raw


def _scan(nodes, aliases, module, owner, symbols, extra_env=None):
    targets, unknown = set(), []
    local_modules = {x['module'].split('.')[0] for x in symbols.values()}
    shared = dict(extra_env or {})

    class Scan(ast.NodeVisitor):
        """One lexical scope; bindings take effect at their statement, never retroactively."""
        def __init__(self, root):
            self.env = dict(shared)
            self.aliases = dict(aliases)
            self.returns = []
            for arg in [*root.args.posonlyargs,*root.args.args,*root.args.kwonlyargs]:
                if arg.arg != 'self' or not owner:
                    self.env.setdefault(arg.arg,None)

        def resolve(self, node):
            raw = _name(node)
            if isinstance(node, ast.Call):
                value = self.resolve(node.func)
                return value if value in symbols and symbols[value]['kind']=='class' else None
            if isinstance(node, ast.Attribute) and not raw:
                base = self.resolve(node.value)
                return base+'.'+node.attr if base else None
            return _resolve(raw,self.aliases,self.env,module,owner,symbols)

        def visit_Call(self,node):
            raw, target = _name(node.func),self.resolve(node.func)
            if target in symbols:
                targets.add(target)
            elif not raw or target is None:
                unknown.append('dynamic_or_unbound_call')
            elif raw=='getattr' and node.args:
                base=self.resolve(node.args[0])
                if base and base.split('.')[0] in local_modules:
                    unknown.append('dynamic_production_attribute')
            elif target.split('.')[0] in local_modules:
                unknown.append('unresolved_production_symbol:'+target)
            elif isinstance(node.func,ast.Attribute):
                base=raw.split('.')[0]
                if base not in self.aliases and base not in vars(builtins):
                    unknown.append('unresolved_receiver')
            self.generic_visit(node)

        def bind(self, target, value):
            if _name(target):
                self.env[_name(target)]=value
                self.aliases.pop(_name(target),None)
            elif isinstance(target,(ast.Tuple,ast.List)):
                for item in target.elts:
                    self.bind(item,None)

        def visit_Assign(self,node):
            self.visit(node.value)
            value=self.resolve(node.value)
            if value not in symbols:
                value=None
            for target in node.targets:
                self.bind(target,value)

        def visit_AnnAssign(self,node):
            if node.value:
                self.visit(node.value)
            value=self.resolve(node.value) if node.value else None
            self.bind(node.target,value if value in symbols else None)

        def visit_AugAssign(self,node):
            self.visit(node.value);self.bind(node.target,None)

        def visit_Import(self,node):
            new=_aliases(ast.Module(body=[node],type_ignores=[]),module)
            self.aliases.update(new)
            for name in new:
                self.env.pop(name,None)
        visit_ImportFrom=visit_Import

        def visit_FunctionDef(self,node):
            self.bind(ast.Name(id=node.name),None)
        visit_AsyncFunctionDef=visit_FunctionDef
        visit_ClassDef=visit_FunctionDef

        def visit_Lambda(self,node):
            pass  # Creating a function does not execute its body.

        def fork(self, branches):
            before_env,before_aliases=dict(self.env),dict(self.aliases)
            states=[]
            for body in branches:
                self.env,self.aliases=dict(before_env),dict(before_aliases)
                for statement in body:
                    self.visit(statement)
                states.append((self.env,self.aliases))
            keys=set().union(*(set(e)|set(a) for e,a in states))
            self.env={key:values[0] if all(x==values[0] for x in values) else None
                      for key in keys
                      for values in [[e.get(key,a.get(key)) for e,a in states]]}
            self.aliases={key:value for key,value in before_aliases.items()
                          if self.env.get(key)==value}

        def visit_If(self,node):
            self.visit(node.test);self.fork([node.body,node.orelse])

        def visit_For(self,node):
            self.visit(node.iter);self.bind(node.target,None)
            self.fork([[],node.body])
            for item in node.orelse:
                self.visit(item)
        visit_AsyncFor=visit_For

        def visit_While(self,node):
            self.visit(node.test);self.fork([[],node.body])
            for item in node.orelse:
                self.visit(item)

        def visit_Try(self,node):
            self.fork([node.body+node.orelse,*[h.body for h in node.handlers],[]])
            for item in node.finalbody:
                self.visit(item)

        def visit_Return(self,node):
            if node.value:
                self.visit(node.value)
                self.returns.append(self.resolve(node.value))
        visit_Yield=visit_Return

    for root in nodes:
        scanner=Scan(root)
        for node in root.body:
            scanner.visit(node)
        if root.name in ('setup_method','setUp') or _fixture(root,aliases)[0]:
            shared.update({k:v for k,v in scanner.env.items() if k.startswith('self.')})
        if _fixture(root,aliases)[0] and scanner.returns and len(set(scanner.returns))==1:
            shared[root.name]=scanner.returns[0]
    return targets, sorted(set(unknown)), shared


def _scoped_calls(root):
    """Calls in this function's scope, excluding bodies of uncalled nested definitions."""
    pending=list(root.body)
    while pending:
        node=pending.pop()
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
            continue
        if isinstance(node,ast.Call):
            yield node
        pending.extend(ast.iter_child_nodes(node))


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
                        pending.extend(fixtures[n.func.id] for n in _scoped_calls(node)
                            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in fixtures)
                    nodes.sort(key=lambda n: n is fun)
                    targets, unknown, _ = _scan(nodes, aliases, '', None, symbols)
                    all_targets.update(targets)
                    test_targets[test_id].update(targets)
                    problems.extend(unknown)
                    if not targets:
                        problems.append('test_has_no_production_target')
            if not test_targets[test_id]:
                problems.append('command_has_no_production_target')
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
