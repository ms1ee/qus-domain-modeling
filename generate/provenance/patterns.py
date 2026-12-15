"""Compare public implementation observations on evaluated, active sources in this trial."""
import ast
from collections import defaultdict
import hashlib

from .relations import quantities, rate_quantity
from .implementation import _StripDocs


def _index(path):
    """Index numeric operations by source line and fall back to a definition digest."""
    try:
        tree = _StripDocs().visit(ast.parse(path.read_text(encoding='utf-8')))
    except (OSError, SyntaxError, ValueError, RecursionError):
        return {}, {}
    operations, definitions = defaultdict(list), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)):
            sign = {ast.Div: '/', ast.FloorDiv: '//', ast.Mod: '%'}[type(node.op)]
            operand = node.right
        elif (isinstance(node, ast.Compare) and len(node.ops) == 1
              and isinstance(node.left, ast.Name) and isinstance(node.comparators[0], ast.Constant)):
            sign = None
            operand = node.comparators[0]
        else:
            continue
        if isinstance(operand, ast.Constant) and type(operand.value) in (int, float):
            expr = f'{sign} {operand.value}' if sign else ast.unparse(node)
            operations[node.lineno].append((bool(sign), operand.value, expr))

    def collect(defs, prefix=''):
        for node in defs:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                try:
                    definitions[name] = hashlib.sha256(ast.dump(node).encode()).hexdigest()
                except RecursionError:
                    continue
                if isinstance(node, ast.ClassDef):
                    collect(node.body, name + '.')
    collect(tree.body)
    return operations, definitions


def _observations(block, root, indexes):
    """A numeric match is an association, not an inference about the intended units."""
    findings = {}
    for link in block['interface_links']:
        for f in link.get('findings', []):
            label = f"{link['file']} | {f['detail']}"
            findings[label + f.get('statement', '')] = label
    if findings:
        return findings
    links = block['linked_items'][:3]
    if not links:
        return {}
    rates, values = defaultdict(list), defaultdict(list)
    for item in links + block['supplements']:
        rate = rate_quantity(item['text'])
        if rate:
            rates[rate[1]].append(item['item'])
        for _, value in quantities(item['text']):
            values[value].append(item['item'])
    rate_matches, boundaries, fallback = {}, {}, {}
    for link in links:
        file, _, symbol = link['via'].partition('::')
        if file not in indexes:
            indexes[file] = _index(root / file)
        operations, defs = indexes[file]
        if not fallback and symbol in defs:
            fallback[link['via'] + '#' + defs[symbol]] = link['via'] + ' (same definition)'
        for line in link['lines']:
            for divides, value, expr in operations.get(line, ()):
                ids = (rates if divides else values).get(value)
                if ids:
                    key = f"{link['via']} {expr}"
                    matches = rate_matches if divides else boundaries
                    matches[key] = key + ' ↔ ' + ', '.join(f'b{i}' for i in sorted(set(ids))[:3])
    return rate_matches or boundaries or fallback


def attach_history(graph, root, earlier):
    """The cache only contains graphs built for active evaluations, never rejected edits."""
    prior = defaultdict(lambda: defaultdict(list))
    latest = {}
    for old in earlier:
        for block in old['failing']:
            for key in block['observations']:
                prior[block['metric']][(tuple(block['categories']), key)].append(old['validation_round'])
            latest[block['metric']] = old['validation_round'], block
    indexes = {}
    for block in graph['failing']:
        observations = _observations(block, root, indexes)
        block['observations'] = observations
        previous = prior.get(block['metric'], {})
        block['comparable'] = bool(previous and observations)
        history = []
        for key, label in observations.items():
            rounds = previous.get((tuple(block['categories']), key))
            if rounds:
                history.append({'observation': label, 'rounds': sorted(rounds)})
        block['history'] = history
        if block['comparable'] and not history:
            number, old = latest[block['metric']]
            # Only compare concrete operations from the same generated symbol.
            # Old bullet IDs need not still be among the displayed candidates.
            for label in observations.values():
                if ' ↔ ' not in label:
                    continue
                symbol = label.split(' ', 1)[0]
                before = next((v for v in old['observations'].values()
                               if v.startswith(symbol + ' ') and ' ↔ ' in v), None)
                if before and before != label:
                    block['alternative'] = {'round': number, 'previous': before.partition(' ↔ ')[0],
                                            'current': label}
                    break


def history_lines(blocks, offset=0):
    groups = defaultdict(list)
    alternatives = []
    for block in blocks:
        change = block.get('alternative')
        if change:
            alternatives.append(f"Metric {block['metric']} still failing | previous choice "
                                f"at request {change['round'] + offset}: {change['previous']} | current: {change['current']}")
        for entry in block.get('history', []):
            groups[entry['observation'], tuple(n + offset for n in entry['rounds'])].append(block['metric'])
    if not groups:
        return alternatives[:3]
    result = ['Prior failed evaluations with the same pattern (association only). '
              'Recheck alternatives before repeating the same choice.']
    for (label, rounds), metrics in sorted(groups.items(), key=lambda x: -len(x[1]))[:6]:
        result.append(f"Metric {', '.join(metrics)} | {label} | previous requests {', '.join(map(str, rounds))}")
    return result + alternatives[:3]
