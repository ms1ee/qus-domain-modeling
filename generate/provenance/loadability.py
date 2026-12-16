"""Project public import contracts onto generated code without importing any module."""
import ast
from collections import defaultdict, deque
import hashlib
import re
import warnings


def _syntax(source, error):
    number = error.lineno or 1
    lines = source.splitlines()
    line = lines[number-1].strip() if 0 < number <= len(lines) else ''
    detail = 'generated module cannot be parsed at this location'
    marker = None
    for pattern, label in [(r'<!\[CDATA\[|\]\]>', 'CDATA'), (r'<!--|-->', 'HTML comment'),
                           (r'</?content\b', 'content tag'), (r'</?source\b', 'source tag'),
                           (r'```', 'Markdown fence'), (r'</?[A-Za-z][^>]*>', 'markup tag')]:
        if re.match(pattern, line, re.I):
            marker = label
            detail += f'. Remove the {label} wrapper and its closing marker inside file blocks. Return plain Python.'
            break
    if 'from __future__ imports must occur' in error.msg:
        detail += '. Move future imports just after the module docstring, before executable statements.'
    elif isinstance(error, IndentationError):
        detail += '. Check block indentation and mixed tabs/spaces.'
    elif 'never closed' in error.msg or 'unterminated' in error.msg:
        detail += '. Check for an unterminated string or delimiter.'
    return dict(kind='syntax', line=number, marker=marker,
                statement=hashlib.sha256(line.encode()).hexdigest(), detail=detail)


def _defined(tree):
    # Suppress absence claims in dynamic, conditional or re-exporting modules.
    names = set()
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if stmt.name == '__getattr__':
                return None
            names.add(stmt.name)
        elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
            if any(a.name == '*' for a in stmt.names):
                return None
            names.update(a.asname or a.name.split('.')[0] for a in stmt.names)
        elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            names.update(x.id for x in ast.walk(stmt) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store))
        elif not (isinstance(stmt, ast.Pass) or isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)):
            return None
    return names


def _cycle(edges, start):
    queue = deque([(start, [start])])
    seen = {start}
    while queue:
        node, chain = queue.popleft()
        for child in sorted(edges.get(node, {})):
            if child == start and len(chain) > 1:
                return chain + [child]
            if child not in seen:
                seen.add(child)
                queue.append((child, chain + [child]))


def _package_declarations(public):
    """Resolve indented package contracts for lookup, leaving prompt text unchanged."""
    if not public or public[0] != 'Packages under src/:':
        return public
    rows, package = [], None
    for line in public:
        if line and not line[0].isspace():
            package = line if line.isidentifier() else None
        if package and re.match(r'^  \w', line):
            # Both "module.function(...)" and "module" followed by indented functions.
            line = package + '.' + line.strip()
        elif package and line.startswith('    '):
            line = line[2:]
        rows.append(line)
    return rows


def _public_modules(public):
    modules = defaultdict(set)
    current = None
    for line in public:
        if line and not line[0].isspace():
            match = re.match(r'([\w.]+)(?:\(|$)', line)
            current = match[1] if match else None
            if current and '(' in line and '.' in current:
                current, name = current.rsplit('.', 1)
                modules[current].add(name)
            elif current:
                modules.setdefault(current, set())
        elif current and re.match(r'^  \w', line):
            modules[current].update(re.findall(r'(?:^  |, )([A-Za-z_]\w*)\(', line.split('#')[0]))
    return modules


def public_callables(interface):
    """Qualified callable names in the public module / indented method declarations."""
    declared = set()
    module = outer = owner = ''
    for raw in _package_declarations((interface or '').splitlines()):
        line = raw.partition('#')[0].rstrip()
        if not line:
            continue
        if not line[0].isspace():
            outer = owner = ''
            name, paren, _ = line.partition('(')
            module = name if re.fullmatch(r'\w+(?:\.\w+)*', name) else ''
            if module and paren:
                module, _, member = module.rpartition('.')
                if module:
                    declared.add((module, member))
                    outer = owner = member
        elif module:
            if not line.startswith('    '):
                owner = outer
            for name in re.findall(r'(?:^\s+|,\s+)([A-Za-z_]\w*)\(', line):
                declared.add((module, f'{owner}.{name}' if owner else name))
            if not outer and (match := re.match(r'^  ([A-Z]\w*)\(', line)):
                owner = match[1]
    return declared


def public_module_paths(interface):
    """Return src-relative module stems, excluding package namespaces with children."""
    modules = _public_modules(_package_declarations(interface.splitlines()))
    return sorted('src/' + name.replace('.', '/') for name in modules
                  if not any(other.startswith(name + '.') for other in modules))


class Loadability:
    """Compile once per revision. Only report findings selected by observed public locations."""
    def __init__(self, files, public):
        self.public = _package_declarations(public)
        self.top_level = [s.strip() for s in public if s.startswith('Top-level module')]
        self.records = {}
        self.modules = modules = _public_modules(self.public)
        self.callables = public_callables('\n'.join(public))
        trees, names, repeated = {}, {}, defaultdict(list)
        self.trees = trees
        edges = defaultdict(dict)
        for file, path in sorted(files.items()):
            package = file.endswith('/__init__.py')
            module = file.removesuffix('/__init__.py' if package else '.py').replace('/', '.')
            source = path.read_text(encoding='utf-8', errors='replace')
            row = self.records[file] = dict(module=module, imports=set(), findings=[])
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore', SyntaxWarning)
                    compile(source, file, 'exec', dont_inherit=True)
                    tree = ast.parse(source)
            except SyntaxError as error:
                finding = _syntax(source, error)
                row['findings'].append(finding)
                if finding['marker']:
                    repeated[finding['marker']].append(file)
                continue
            except (ValueError, RecursionError, OverflowError):
                continue
            trees[file] = tree
            if package or module not in names:
                names[module] = file
        for file, tree in trees.items():
            row = self.records[file]
            mod = row['module']
            findings = row['findings']
            package = file.endswith('/__init__.py')
            parent = mod.split('.') if package else mod.split('.')[:-1]
            sibling = file.removesuffix('/__init__.py') + '.py'
            if package and sibling in files and mod in modules:
                findings.append(dict(kind='module_collision', line=1, detail=
                    f'{sibling} and this package share the same import name {mod}. '
                    'Check which public symbols the package exports.'))
            if mod in modules and (exports := _defined(tree)) is not None:
                missing = sorted(modules[mod] - exports)
                if missing:
                    findings.append(dict(kind='public_export', line=1, detail=
                        f'No direct declaration or import of {", ".join(missing[:5])} in {mod}. '
                        'Check public exports against Interface.'))
            for stmt in tree.body:
                if isinstance(stmt, ast.Import):
                    targets = [a.name for a in stmt.names]
                elif isinstance(stmt, ast.ImportFrom):
                    target = stmt.module or ''
                    if stmt.level:
                        if stmt.level > len(parent):
                            if mod in modules and self.top_level:
                                findings.append(dict(kind='relative_import', line=stmt.lineno, detail=
                                    f'{ast.unparse(stmt)[:160]} is a relative import beyond the declared top-level '
                                    'package. Use the matching top-level module name from Interface.'))
                            continue
                        base = parent[:len(parent) + 1 - stmt.level]
                        target = '.'.join([*base, target]) if target else '.'.join(base)
                        if stmt.module in modules and target not in names and self.top_level:
                            findings.append(dict(kind='sibling_import', line=stmt.lineno, detail=
                                f'The relative import searches {target}. Check the top-level module '
                                f'{stmt.module} in Interface.'))
                    targets = [target]
                    targets.extend(f'{target}.{a.name}' for a in stmt.names if f'{target}.{a.name}' in names)
                    if stmt.level and target == mod and package:
                        peers = sorted(a.name for a in stmt.names if a.name in modules
                                       and f'{mod}.{a.name}' not in names)
                        if peers and self.top_level:
                            findings.append(dict(kind='sibling_import', line=stmt.lineno, detail=
                                f'Check whether {", ".join(peers)} should use a declared top-level import. '
                                f'The relative path searches inside {mod}.'))
                else:
                    continue
                row['imports'].update(targets)
                for name in targets:
                    if name in names and mod != name and names.get(mod) == file:
                        edges[mod][name] = stmt.lineno
        for mod in edges:
            if cycle := _cycle(edges, mod):
                self.records[names[mod]]['findings'].append(dict(
                    kind='cycle', line=edges[mod][cycle[1]], detail='Possible load-time import cycle '
                    + ' → '.join(cycle) + '. Check access before initialization and move shared definitions if needed.'))
        for group in repeated.values():
            if len(group) > 1:
                for file in group:
                    finding = self.records[file]['findings'][0]
                    finding['affected_files'] = group[:12]
                    finding['detail'] += (f" Same wrapper in {len(group)} generated files. Check together: "
                                          + ', '.join(group[:12]) + '.')

    def links(self, cases, categories):
        links = []
        for file, row in self.records.items():
            if not any(re.search(r'(?:^|[/"])src/' + re.escape(file) + r'(?::|", line |\))',
                                 case.get('message') or '', re.M) for case in cases):
                continue
            modules = {row['module'], *row['imports']} - {''}
            declarations = [s.strip() for s in self.public if s.strip() in modules
                            or any(s.startswith(name + '.') for name in modules)]
            if not declarations:
                continue
            declarations = self.top_level + declarations
            findings = [dict(f) for f in row['findings'] if f['kind'] == 'syntax' or 'import_error' in categories]
            links.append(dict(file=file, declarations=declarations[:4], findings=findings))
        return sorted(links, key=lambda link: not link['findings'])
