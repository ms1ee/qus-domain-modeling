"""Use observed generator code only. Never project raw test diagnostics."""
import ast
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
    if has_rate(item.text) and values & numbers and any(line[3] for line in active):
        return 1
    # Distinct matches reward additional executed clauses of the same rule.
    return min(1, .4 * len(values & numbers) + .15 * len(words & lexical))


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
            re.search(r'(?:^|[/"])src/' + re.escape(file) + r'(?::|", line )',
                      case.get('message') or '', re.M) for case in cases)}
        for file in sorted(locations):
            module = file[:-3].replace('/', '.')
            try:
                tree = ast.parse(files[file].read_text(encoding='utf-8'))
            except (ValueError, SyntaxError, RecursionError):
                tree = None
            imports = set()
            for node in ast.walk(tree) if tree else ():
                if isinstance(node, ast.ImportFrom):
                    imports.add(node.module or '')
                if isinstance(node, ast.Import):
                    imports.update(a.name for a in node.names)
            modules = {module, *imports} - {''}
            declarations = [line.strip() for line in public if line.strip() in modules
                            or any(line.startswith(name + '.') for name in modules)]
            if declarations:
                declarations = [line.strip() for line in public if line.startswith('Top-level modules')] + declarations
                links.append({'file': file, 'declarations': declarations[:4]})
    if 'runtime_error' in categories or 'test_error' in categories:
        # Select a class from the source, never interpolate arbitrary error text.
        owner = {m.group(1) for c in cases for m in re.finditer(
            r"['\"](\w+)['\"] object has no attribute", c.get('message') or '')}
        for symbol in sorted(reached):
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
                    entry = {'file': file, 'declarations': [line.strip()]}
                    if entry not in links:
                        links.append(entry)
    return links[:3]
