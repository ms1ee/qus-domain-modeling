"""Use observed generator code only. Never project raw test diagnostics."""
import ast
import hashlib
import re

from .relations import quantities, has_rate
from .text import terms


def statement_terms(function):
    """Index executed predicates and calculations without adding unexecuted branches."""
    lines = {}
    for node in ast.walk(function):
        if isinstance(node, (ast.If, ast.While, ast.IfExp)):
            expr = node.test
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Return)):
            expr = node.value
        else:
            continue
        if expr is None:
            continue
        words, numbers = set(), set()
        for part in ast.walk(expr):
            if isinstance(part, (ast.Name, ast.Attribute)):
                words.update(terms(part.id if isinstance(part, ast.Name) else part.attr))
            elif isinstance(part, ast.Constant) and type(part.value) in (int, float):
                numbers.add(part.value)
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, ast.Name):
                    words.update(terms(target.id))
                elif isinstance(target, ast.Attribute):
                    words.update(terms(target.attr))
        branch = node.body[0].lineno if isinstance(node, (ast.If, ast.While)) else None
        divides = any(isinstance(n, (ast.Div, ast.FloorDiv, ast.Mod)) for n in ast.walk(expr))
        entry = lines.setdefault(node.lineno, (set(), set(), branch, divides))
        entry[0].update(words)
        entry[1].update(numbers)
    return lines


def local_strength(item, hits, statements):
    """A local signal supplements the function-level vocabulary, never a test oracle."""
    if not hits or not statements:
        return 0
    words = set(item.terms)
    values = {v for unit, v in quantities(item.text) if unit in ('m', 's')}
    values.update(float(w) for w in words if w[0].isdigit() and float(w) >= 10)
    # An evaluated predicate does not imply that the branch ran. Keep it in
    # the displayed trace but give preference to its observed body.
    active = [statements[line] for line in hits if line in statements
              and (statements[line][2] is None or statements[line][2] in hits)]
    if not active:
        return 0
    numbers = set().union(*(line[1] for line in active))
    lexical = set().union(*(line[0] for line in active))
    if 'state' in lexical and 'transition' in item.ctx_terms:
        transition = re.search(r'\((\d{1,9})\)\s*(?:→|->)\s*[^():]+\((\d{1,9})\)', item.text)
        if transition and int(transition[1]) in numbers:
            return .6
    if has_rate(item.text) and values & numbers and any(line[3] for line in active):
        return 1
    # Distinct matches reward additional executed clauses of the same rule.
    return min(1, .4 * len(values & numbers) + .15 * len(words & lexical))


def _public_attributes(statement):
    match = re.search(r'\battrs?\s*:\s*(.+)', statement, re.I)
    if not match:
        return set()
    return {m.group() for field in match.group(1).split(',')
            if (m := re.match(r'[A-Za-z_]\w*', field.strip()))}


def _attribute_finding(path, owner, name):
    """Allow a negative observation only for simple, statically visible classes."""
    try:
        tree = ast.parse(path.read_text(encoding='utf-8'))
    except (ValueError, SyntaxError, RecursionError):
        return None
    classes = [c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == owner]
    if len(classes) != 1:
        return None
    cls = classes[0]
    if cls.bases or cls.keywords:
        return None
    if cls.decorator_list:
        standard = {alias.asname or alias.name for n in tree.body
                    if isinstance(n, ast.ImportFrom) and not n.level and n.module == 'dataclasses'
                    for alias in n.names if alias.name == 'dataclass'}
        for decorator in cls.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            if not isinstance(target, ast.Name) or target.id not in standard:
                return None
    seen = set()
    for n in ast.walk(cls):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if n.name in (name, '__getattr__', '__getattribute__', '__setattr__'):
                return None
        if isinstance(n, ast.Name) and n.id in (name, 'setattr', 'vars', '__slots__'):
            return None
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            seen.add(n.target.id)
        if isinstance(n, ast.Attribute):
            if n.attr in ('__dict__', '__setattr__'):
                return None
            if isinstance(n.ctx, ast.Store):
                seen.add(n.attr)
    if name in seen:
        return None
    attrs = ', '.join(sorted(seen)[:8])
    return {'kind': 'attribute', 'line': cls.lineno,
            'detail': f'{owner}.{name} required by Interface, not found in static declarations'
                      + (f' (observed assignments: {attrs})' if attrs else '')}


def interface_links(root, interface, categories, cases, reached):
    """Select public declarations by generated identifiers. Never emit the selector message."""
    if not interface:
        return []
    public = interface.splitlines()
    files = {p.relative_to(root).as_posix(): p for p in root.rglob('*.py') if p.is_file()}
    links = []
    if categories & {'syntax_error', 'import_error', 'collection_error'}:
        # A collection failure has no observed application function. The call
        # graph inferred from the test would point at unrelated business logic.
        locations = {file for file in files if any(
            re.search(r'(?:^|[/"])src/' + re.escape(file) + r'(?::|", line |\))',
                      case.get('message') or '', re.M) for case in cases)}
        for file in sorted(locations):
            package = file.endswith('/__init__.py')
            stem = file.removesuffix('/__init__.py') if package else file[:-3]
            module = stem.replace('/', '.')
            findings = []
            try:
                tree = ast.parse(files[file].read_text(encoding='utf-8'))
            except SyntaxError as error:
                tree = None
                if error.lineno:
                    findings.append({'kind': 'syntax', 'line': error.lineno,
                                     'statement': hashlib.sha256((error.text or str(error.lineno)).strip().encode()).hexdigest(),
                                     'detail': 'generated module cannot be parsed at this location'})
            except (ValueError, RecursionError):
                tree = None
            if (package and 'import_error' in categories and stem + '.py' in files
                    and any(line == module or line.startswith(module + '.') for line in public)):
                findings.append({'kind': 'module_collision', 'line': 1,
                                 'detail': f'{stem}.py and this package share the same import name '
                                           f'{module}. Check which public symbols the package exports.'})
            imports = set()
            for node in ast.walk(tree) if tree else ():
                if isinstance(node, ast.ImportFrom):
                    imports.add(node.module or '')
                    if (node.level and not package and '.' not in module and module in public
                            and any(s.startswith('Top-level modules') for s in public)):
                        findings.append({'kind': 'relative_import', 'line': node.lineno,
                                         'detail': f'{ast.unparse(node)[:160]} is a relative import '
                                                   'inside a declared top-level module. '
                                                   'Relative imports require a parent package.'})
                if isinstance(node, ast.Import):
                    imports.update(a.name for a in node.names)
            modules = {module, *imports} - {''}
            declarations = [line.strip() for line in public if line.strip() in modules
                            or any(line.startswith(name + '.') for name in modules)]
            if declarations:
                declarations = [line.strip() for line in public if line.startswith('Top-level modules')] + declarations
                links.append({'file': file, 'declarations': declarations[:4], 'findings': findings})
    if 'runtime_error' in categories or 'test_error' in categories:
        # Select a class from the source, never interpolate arbitrary error text.
        missing = {(m[1], m[2]) for c in cases for m in re.finditer(
            r"['\"](\w+)['\"] object has no attribute ['\"](\w+)['\"]", c.get('message') or '')}
        owner = {name for name, _ in missing}
        # A generated dataclass constructor has no Python source lines to trace.
        # Only consider additional classes declared under a public module name.
        candidates = set(reached)
        module = None
        for line in public:
            if line and not line[0].isspace():
                module = line.strip().replace('.', '/') + '.py'
            elif module in files:
                for cls in owner:
                    if re.match(r'\s*' + re.escape(cls) + r'\s*\(', line):
                        candidates.add(f'{module}::{cls}')
        for symbol in sorted(candidates):
            file, _, name = symbol.partition('::')
            if file not in files:
                continue
            cls = name.split('.')[0]
            if not cls.isidentifier() or (owner and cls not in owner):
                continue
            for line in public:
                if not re.search(r'(?<!\w)' + re.escape(cls) + r'\s*\(', line):
                    continue
                if any(re.search(r'\b' + re.escape(cls) + r'\b', c.get('message') or '') for c in cases):
                    findings = []
                    for name in sorted(_public_attributes(line)):
                        if (cls, name) in missing:
                            finding = _attribute_finding(files[file], cls, name)
                            if finding:
                                findings.append(finding)
                    entry = {'file': file, 'declarations': [line.strip()], 'findings': findings}
                    if entry not in links:
                        links.append(entry)
    return links[:3]
