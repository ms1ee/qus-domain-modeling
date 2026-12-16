"""Shared graph builder and historical v7 diagnostic views. Online v8 uses retrieval.py."""
import json
from pathlib import Path
import time

from .code_index import index_tests
from .graph import RunGraph
from .spectrum import spectra
from .gaps import candidates
from .prd import idf, parse_items
from telemetry import BLOCKED, failure_category
from .locations import interface_links
from .neighbors import static_helpers
from .loadability import Loadability, public_callables
from .patterns import attach_history, history_lines
from .relations import expand
from .implementation import SourceIndex
from .review import TOP_ITEMS, displayed, grouped, inspect, review_lines, set_streaks, repair_focus


def build_evidence(run_dir, benchmark, fixed, validation, validation_round, *, paths_only=False):
    """Build the team PG for a single active evaluation, including non-pass errors."""
    all_items = parse_items(fixed['prd'], secondary=True)
    items = [it for it in all_items if it.section.split('.')[0] == '2']
    by_idx = {it.idx: it for it in all_items}
    weights = idf(items)
    tests = {}
    for prefix in ('evaluation/tests', 'evaluation'):
        directory = Path(benchmark) / prefix
        if directory.is_dir():
            tests.update(index_tests(directory, prefix))
    domain = None
    if fixed.get('domain_model'):
        try:
            domain = json.loads(fixed['domain_model'])
        except (TypeError, ValueError):
            pass  # The frozen text is still part of the regular modeling prompt.
    # A pytest node can occur in several commands. Observation identity is
    # (metric, case index), while static resolution still uses the pytest node.
    calls = {}
    g = RunGraph(run_dir, items, weights, calls, domain=domain)
    public = public_callables(fixed.get('interface'))
    entries = set()
    for sid, symbol in g.symbols.items():
        if symbol.kind == 'function':
            module = symbol.file.removesuffix('.py').removesuffix('/__init__').replace('/', '.')
            if (module, sid.partition('::')[2]) in public:
                entries.add(sid)
    spectrum = spectra(validation['items'], g)
    g.spectrum = spectrum['functions']
    index = SourceIndex(Path(run_dir) / 'src', fixed.get('interface'), hashes_only=paths_only)
    loader = None
    blocks = []
    review_items = {}
    passing = {}
    for mid, metric in validation['items'].items():
        if metric['status'] == 'pass':
            # Only observed bodies. Inferring from test names would overstate coverage.
            executed = set()
            for case_number, case in enumerate(metric['cases']):
                node = (mid, case_number)
                if node not in g.observed:
                    g.use_coverage(node, case.get('pg_lines', {}))
                executed.update(sid for sid in g.observed.get(node, ())
                                if g.symbols[sid].kind == 'function')
            for sid in sorted(executed):
                passing.setdefault(sid, []).append(mid)
            continue
        nodes, failures, categories = [], [], set()
        for case_number, case in enumerate(metric['cases']):
            if case['status'] == 'pass':
                continue
            category = failure_category(case)
            failures.append(case)
            categories.add(category)
            if category in BLOCKED:
                continue
            node = (mid, case_number)
            calls[node] = tests.get(case['node'], ())
            nodes.append(node)
            if node not in g.observed:
                g.use_coverage(node, case.get('pg_lines', {}))
        strengths = g.reach(nodes)
        linked = []
        unique = set()
        for idx in sorted(strengths, key=lambda i: (-strengths[i], i)):
            fingerprint = (by_idx[idx].section, by_idx[idx].parent, ' '.join(by_idx[idx].text.lower().split()))
            if fingerprint in unique:
                continue
            unique.add(fingerprint)
            if len(unique) > 5:
                break
            best = g.explain(nodes, idx, top=1)[0]
            _, node, via, _, shared = best
            linked.append({'item': idx, 'section': by_idx[idx].section, 'text': by_idx[idx].text,
                           'strength': round(strengths[idx], 3), 'via': via, 'shared_terms': shared,
                           'ochiai': g.spectrum.get(via, {}).get('ochiai'),
                           'flow_candidates': g.flows.get((node, via), [])[:3],
                           'lines': g.executed.get((node, via), []),
                           'basis': 'coverage' if node in g.observed else 'static'})
        paths = {'coverage': set(), 'static': set()}
        for node in nodes:
            path = paths['coverage' if node in g.observed else 'static']
            path.update(sid for sid in g.reached(node) if g.symbols[sid].kind == 'function')
        primary = [link['item'] for link in linked[:TOP_ITEMS]]
        owners = {sid.partition('::')[2].split('.')[0] for sid in paths['coverage']
                  if '.' in sid.partition('::')[2] and not sid.endswith('.__init__')}
        pairs, supplements = expand(primary, all_items, by_idx, owners=() if paths_only else owners,
                                    compare=not paths_only)
        coverage = sorted(paths['coverage'], key=lambda sid: (
            sid not in entries, sid.endswith('.__init__'), -g.spectrum.get(sid, {}).get('ochiai', 0), sid))
        blocks.append({'metric': mid, 'coverage': coverage,
                       'static': sorted(paths['static'] - paths['coverage']),
                       'linked_items': linked, 'supplements': supplements,
                       'conflict_pairs': [p for p in pairs if p['relation'] not in ('related rule', 'parent rule')],
                       'related_pairs': [p for p in pairs if p['relation'] in ('related rule', 'parent rule')]})
        hits = {sid: {line for node in nodes for line in g.executed.get((node, sid), ())}
                for sid in paths['coverage']}
        block = blocks[-1]
        block['entrypoints'] = {sid: sorted(hits[sid]) for sid in coverage if sid in entries}
        if paths_only:
            block['static_helpers'] = static_helpers(block, g.symbols, items)
            for hint in block['static_helpers']:
                it = by_idx[hint['refs'][0]]
                if it.idx not in primary and not any(x['item'] == it.idx for x in supplements):
                    supplements.append({'item': it.idx, 'section': it.section, 'text': it.text})
            continue
        symbols = {sid for n in nodes for sid in g.reached(n)}
        root = Path(run_dir) / 'src'
        if loader is None and categories & BLOCKED and fixed.get('interface'):
            files = {p.relative_to(root).as_posix(): p for p in root.rglob('*.py') if p.is_file()
                     and 'src/' + p.relative_to(root).as_posix() not in fixed.get('provided_files', {})}
            loader = Loadability(files, fixed['interface'].splitlines())
        block['categories'] = sorted(categories)
        block['interface_links'] = interface_links(root, fixed.get('interface'), categories, failures, symbols, loader=loader)
        block['possible_gaps'] = candidates(g, nodes, linked, all_items, fixed.get('interface'))
        for suggestion in block['possible_gaps']:
            for idx in suggestion['refs']:
                it = by_idx[idx]
                review_items[idx] = {'item': idx, 'section': it.section, 'text': it.text}
        block['reviews'] = inspect(block, index, hits, by_idx, fixed.get('interface'))
        for check in block['reviews']:
            for idx in check['refs']:
                it = by_idx[idx]
                review_items[idx] = {'item': idx, 'section': it.section, 'text': it.text}
    return {'source_hash': validation['source_hash'], 'validation_round': validation_round,
            'passing_functions': passing, 'coverage_spectrum': spectrum,
            'function_hashes': index.hashes, 'review_items': list(review_items.values()),
            'domain_vocabulary': bool(g.domain), 'failing': blocks}


def _locations(lines):
    if not lines:
        return ''
    # Keep the input bounded even for long generated functions.
    return ' ' + ','.join(f'L{n}' for n in lines[:12]) + ('…' if len(lines) > 12 else '')


def _priority(block):
    if BLOCKED.intersection(block['categories']):
        return 1
    if any(c.get('findings') for c in block['interface_links']):
        return 2
    if 'runtime_error' in block['categories']:
        return 3
    return 4 if block['conflict_pairs'] else 5


def exposure(evidence, limit):
    """Count what fits in the actual prompt, including interface-only cases."""
    count, files = 0, set()
    if limit:
        for block in evidence['failing']:
            links, others = displayed(block, limit)
            if links or others or block['interface_links'] or limit > 1 and block.get('possible_gaps'):
                count += 1
            files.update(c['file'] for c in block['interface_links'])
            files.update(path for c in block['interface_links'] for f in c.get('findings', [])
                         for path in f.get('affected_files', []))
            files.update(link['via'].partition('::')[0] for link in links)
            files.update(f.partition('::')[0] for group in others.values() for f in group)
            if limit > 1:
                files.update(c['via'].partition('::')[0] for c in block.get('possible_gaps', []))
                files.update(c['via'].partition('::')[0] for c in block.get('reviews', []))
    return count, sorted('src/' + name for name in files)


def _issue_guidance(findings, blocked, first):
    """Escalate only a repeated, independently observed public contract issue."""
    streak = max(f.get('streak', 1) for f in findings)
    if streak < 2:
        return ''
    text = f' Still present across {streak} consecutive evaluations.'
    if streak >= 3 and blocked:
        text += f' Associated with {blocked} blocked metrics. Check loadability before business logic.'
    if streak >= 4:
        action = {'relative_import': 'Check imports against the declared module roots and parent packages.',
                  'module_collision': 'Check for a package shadowing a sibling module before changing callers.',
                  'syntax': 'Check the statement and its preceding delimiters and indentation.',
                  'attribute': 'Compare constructor assignments and reads with the public attribute names.'}
        text += (' Resolve this first. ' if first else ' ') + action.get(findings[0]['kind'], 'Recheck module initialization and public exports.')
    return text


def _preserve(evidence, records):
    lines = ['Keep passing behavior. Limit edits to the identified cause and necessary callers.']
    failing = {b['metric'] for b in evidence['failing']}
    lost = {mid for r in records for mid in r.get('kg_effect', {}).get('regressed', [])}
    if lost & failing:
        lines.append('These failing metrics previously passed. Check for regressions in '
                     + ', '.join(sorted(lost & failing)) + '.')
    if lost - failing:
        lines.append('Protect restored passes that regressed in earlier candidates: '
                     + ', '.join(sorted(lost - failing)) + '.')
    passing = evidence.get('passing_functions', {})
    if passing:
        shared = {sym for b in evidence['failing'] for sym in b['coverage']}
        names = sorted(passing, key=lambda sym: (sym not in shared, -len(passing[sym]), sym))
        lines.append('Observed passing paths (function → metrics). Preserve shared cases when editing.')
        lines.extend(f"{sym} → {', '.join(passing[sym])}" for sym in names[:5])
    return lines


def _persistent_effects(records, metric):
    """Consecutive measured failures in this arm. Rejected responses supply no evidence."""
    seen = []
    for record in reversed(records):
        if not record.get('counts_as_repair'):
            continue
        effect = record.get('kg_effect', {})
        if metric not in effect.get('persistent', ()):
            break
        seen.append(effect)
    return seen


def render(evidence, limit, *, records=(), offset=0, max_repairs=None):
    """Expose only previously supplied inputs and paths into the generated source."""
    groups, bullets, pairs = {}, {}, set()
    checks = {}
    blocked = set()
    for block in evidence['failing']:
        rows = []
        priority = _priority(block)
        if priority == 1:
            blocked.add(block['metric'])
        for contract in block['interface_links']:
            rows.append('Interface ↔ ' + contract['file'] + ' | ' + ' | '.join(contract['declarations']))
            for finding in contract.get('findings', []):
                check = f"{contract['file']} L{finding['line']} — {finding['detail']}"
                checks.setdefault((priority, check), {})[block['metric']] = finding
        links, others = displayed(block, limit)
        effects = _persistent_effects(records, block['metric'])
        last = effects[0] if effects else {}
        unchanged = set(last.get('functions', [])) - set(last.get('changed_functions', []))
        entries = block.get('entrypoints', {})
        visible = {link['via'] for link in links} | set(others.get('coverage', ()))
        for sid, hits in entries.items():
            if sid not in visible:
                continue
            label = 'unchanged interface path' if sid in unchanged else 'interface path'
            rows.append(f"Executed {label} | {sid}{_locations(hits)}")
            if limit > 1 and sid in unchanged:
                rows.append('Trace the returned value or side effect here. Verify that any changed helper '
                            'actually affects this path before editing other code.')
        by_path = {}
        for link in links:
            idx = link['item']
            bullets[idx] = link
            path = link['basis'] + ' ' + link['via']
            if link['via'] not in entries:
                path += _locations(link['lines'])
            if limit > 1 and link.get('ochiai') is not None:
                path += f" (Ochiai {link['ochiai']:.2f})"
                if link.get('flow_candidates'):
                    path += ' | possible dependency ' + ' → '.join(f'L{n}' for n in link['flow_candidates'][0][:8])
            by_path.setdefault(path, []).append(f"b{idx}")
        for path, ids in by_path.items():
            rows.append(f"{path} ↔ {', '.join(ids)}")
        for basis, extra in others.items():
            rest = [sid for sid in extra if sid not in entries]
            if rest:
                rows.append(f"Other {basis} functions " + ', '.join(rest))
        if limit > 1:
            if len(effects) >= 2:
                # Keep the primary ranking fixed. Offer one more PRD clause after each repeat.
                already = {b['item'] for b in links + block['supplements']}
                options = [b for b in block['linked_items'][TOP_ITEMS:] if b['item'] not in already]
                for link in options[:len(effects) - 1]:
                    idx = link['item']
                    bullets[idx] = link
                    rows.append(f"Still failing | Also check lower-ranked PRD clause b{idx} if relevant.")
            for gap in block.get('possible_gaps', []):
                refs = ', '.join(f'b{i}' for i in gap['refs'])
                rows.append(f"Possible specification gap | {gap['via']} | {refs} | {gap['detail']}")
        if not rows:
            continue
        if limit > 1:
            for link in block['supplements']:
                bullets[link['item']] = link
            for pair in block['conflict_pairs'] + block['related_pairs']:
                a, b = sorted((pair['a'], pair['b']))
                kind = pair['relation']
                label = ('Related rule' if kind in ('related rule', 'parent rule') else
                         'Possible conflict' if kind == 'opposing terms' else 'Possible numeric conflict')
                pairs.add(f'{label} between b{a} and b{b} ({kind})')
                for clue in pair.get('context', []):
                    pairs.add(f"Context from {clue['reason']} in b{clue['source']} supports b{clue['supports']} "
                              f"against b{clue['against']}'s stated rule (check consistency)")
        groups.setdefault((priority, tuple(rows)), []).append(block['metric'])
    if not groups:
        return ''
    lines = ['Check these candidate links against the fixed PRD and Interface. '
             'Static paths are estimates. Conflicting statements are alternatives to check, not corrections.']
    def order(entry):
        return entry[0][0], -len(entry[1])

    lines.extend(repair_focus(evidence, records, offset, max_repairs))
    if any(b.get('entrypoints') for b in evidence['failing']):
        lines.append('Follow executed interface paths to the actual output. Change only supported causes '
                     'and preserve passing behavior.')
    if checks:
        lines.append('Check shared implementation issues first. Preserve passing behavior. '
                     'The associations below are candidates, not proven causes.')
    for i, ((priority, check), findings) in enumerate(sorted(checks.items(), key=order)):
        ids = list(findings)
        prefix = 'Review first | ' if not i and limit > 1 else ''
        guidance = _issue_guidance(list(findings.values()), len(blocked.intersection(ids)), i == 0) if limit > 1 else ''
        lines.append(f"{prefix}Priority {priority} | {len(ids)} metric{'s' if len(ids) > 1 else ''} "
                     f"({', '.join(ids)}) | {check}{guidance}")
    if limit > 1 and any(b.get('possible_gaps') for b in evidence['failing']):
        lines.append('Gaps are hypotheses. Do not invent missing values. Use only the supplied requirements '
                     'and public interface as evidence.')
    implementation = []
    if limit > 1:
        for row in evidence.get('review_items', []):
            bullets.setdefault(row['item'], row)
        implementation = review_lines(evidence, focus=not checks, records=records, offset=offset)
        lines.extend(implementation)
    for i, ((priority, rows), ids) in enumerate(sorted(groups.items(), key=order)):
        prefix = 'Review first | ' if limit > 1 and not (i or checks or implementation) else ''
        lines.append(f'{prefix}Priority {priority} | Metric ' + ', '.join(ids))
        lines.extend(rows)
    if limit > 1:
        lines.extend(_preserve(evidence, records))
    lines.extend(f"§{b['section']} b{i} {b['text']}" for i, b in bullets.items())
    prior = history_lines(evidence['failing'], offset) if limit > 1 else []
    return '\n'.join([*lines, *sorted(pairs), *prior])



def feedback_views(evidence, *, records=(), offset=0, max_repairs=None):
    """Fit at whole link boundaries, with at most one text copy of each PRD bullet."""
    views = {}
    for limit in (TOP_ITEMS, 1):
        text = render(evidence, limit, records=records, offset=offset, max_repairs=max_repairs)
        if text and text not in views.values():
            views[limit] = text
    return views


def request_evidence(cache, run_dir, benchmark, fixed, validation, validation_round, *, records=(), offset=0, max_repairs=None):
    """The cache belongs to run_trial. A retried response can reuse the active revision."""
    key = (validation_round, validation['source_hash'])
    built = key not in cache
    elapsed = 0.0
    if built:
        start = time.monotonic()
        evidence = build_evidence(run_dir, benchmark, fixed, validation, validation_round)
        set_streaks(evidence, next(reversed(cache.values())) if cache else None)
        attach_history(evidence, Path(run_dir) / 'src', cache.values())
        cache[key] = evidence
    elif key != next(reversed(cache)):
        # A rollback reactivates an older graph. Only that graph should extend
        # the next consecutive streak. Reuse it without counting a new event.
        cache[key] = cache.pop(key)
    evidence = cache[key]
    # Rollback reuses the active source but can change which alternatives were already tried.
    views = feedback_views(evidence, records=records, offset=offset, max_repairs=max_repairs)
    if built:
        elapsed = time.monotonic() - start
    blocks = evidence['failing']
    mismatches = {(c['file'], f['line'], f['detail']) for block in blocks
                  for c in block['interface_links'] for f in c.get('findings', []) if f['kind'] != 'syntax'}
    metrics = {'built': built, 'seconds': elapsed, 'validation_round': validation_round,
               'source_hash': key[1], 'failed_items': len(blocks),
               'interface_mismatches': len(mismatches),
               'gap_candidates': sum(len(b.get('possible_gaps', [])) for b in blocks),
               'behavior_candidates': len(grouped(evidence)),
               'comparable_items': sum(b['comparable'] for b in blocks),
               'repeated_items': sum(bool(b['history']) for b in blocks),
               'interface_items': sum(bool(b['interface_links']) for b in blocks),
               'linked_items': sum(bool(b['linked_items']) for b in blocks),
               'coverage_items': sum(bool(b['coverage']) for b in blocks),
               'static_items': sum(bool(b['static']) for b in blocks)}
    return evidence, views, metrics
