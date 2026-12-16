"""Static same-class context for an observed public path, separate from coverage."""
from .text import terms


def static_helpers(block, symbols, items):
    """Find a direct or sibling helper with an independent lexical link to the PRD."""
    if not block['entrypoints']:
        return []
    sections = {link['section'] for link in block['linked_items'][:3]}
    observed = set(block['coverage'])
    candidates = []
    for entry in block['entrypoints']:
        owner, dot, name = entry.rpartition('.')
        if not dot or '::' not in owner or name == '__init__':
            continue
        members = {s.name: s for s in symbols.values()
                   if s.kind == 'function' and s.sid.rpartition('.')[0] == owner}
        callers = [s for s in members.values() if name in s.self_calls and s.sid != entry]
        for caller in [symbols[entry], *callers]:
            for target in sorted(caller.self_calls & members.keys()):
                helper = members[target]
                if helper.sid in observed or helper.sid == caller.sid:
                    continue
                keywords = set(terms(target)) - {'check', 'apply', 'handle', 'process', 'update'}
                for item in items:
                    shared = keywords.intersection(item.terms)
                    if len(shared) < 2 or not shared.difference(terms(name)):
                        continue
                    rank = (item.section not in sections, -len(shared), caller.sid != entry,
                            item.idx, entry, caller.sid, helper.sid)
                    candidates.append((rank, dict(entry=entry, caller=caller.sid, via=helper.sid,
                                                  refs=[item.idx], shared_terms=sorted(shared))))
    # One rule and one alternate path per metric. Never add these to reach or Ochiai.
    return [min(candidates, key=lambda pair: pair[0])[1]] if candidates else []
