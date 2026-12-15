"""Typed provenance graphs. Inferred links remain labeled as hypotheses."""
import networkx as nx
from artifacts import write_json
from .schema import EvidenceError, GraphSnapshot, SCHEMA_VERSION, digest


def validate_links(links, document, structure, domain_model=''):
    if not isinstance(links, list):
        raise EvidenceError('links must be a list')
    for link in links:
        if not isinstance(link, dict):
            raise EvidenceError('link must be an object')
        item = document.items.get(link.get('requirement_id'))
        if not item or not link.get('prd_quote') or link['prd_quote'] not in item['text']:
            raise EvidenceError('Requirement link anchor is missing')
        if link.get('kind') == 'conflict':
            other = document.items.get(link.get('other_requirement_id'))
            if (not other or other['id'] == item['id'] or not link.get('other_quote')
                    or link['other_quote'] not in other['text']):
                raise EvidenceError('Conflict partner anchor is missing')
        elif link.get('kind') == 'implements':
            symbol = structure.symbols.get(link.get('symbol_id'))
            if (not symbol or not link.get('code_quote') or link['code_quote'] not in symbol['text']
                    or not isinstance(link.get('concept'), str) or not link['concept'].strip()):
                raise EvidenceError('Code/concept link anchor is missing')
            if 'domain_quote' in link and (not isinstance(link['domain_quote'], str)
                    or not link['domain_quote'] or link['domain_quote'] not in domain_model):
                raise EvidenceError('Domain link anchor is missing')
        else:
            raise EvidenceError('Unknown relation kind')
    return links


def build_graph(document, structure, domain_model, links, *, review=None):
    if review is not None and review.get('status') not in ('complete', 'partial'):
        raise EvidenceError('Graph requires a finished candidate review')
    validate_links(links, document, structure, domain_model)
    graph = nx.MultiDiGraph()
    graph.add_node('source:prd', kind='source', sha256=document.sha256)
    for rid, item in document.items.items():
        graph.add_node(rid, **item, version=document.revision_id)
    for sid, symbol in structure.symbols.items():
        graph.add_node(sid, **symbol)
    def edge(a, b, relation, method, anchors):
        graph.add_edge(a, b, relation=relation, method=method, anchors=anchors)
    for a, b in structure.calls:
        edge(a, b, 'calls', 'ast', [a, b])
    for metric, info in structure.metrics.items():
        mid = 'metric:' + metric
        graph.add_node(mid, kind='metric', **info)
        for tid in info['test_ids']:
            graph.add_node(tid, kind='test')
            edge(mid, tid, 'contains_test', 'ast', [tid])
            for target in info.get('test_targets',{}).get(tid,info['targets'] if len(info['test_ids'])==1 else []):
                edge(tid, target, 'invokes', 'ast', [tid,target])
            for target, lines in info.get('runtime_tests',{}).get(tid,{}).items():
                edge(tid, target, 'invokes', 'runtime', [{'symbol_id':target,'lines':lines}])
    if domain_model:
        graph.add_node('domain', kind='domain', sha256=digest(domain_model), diagnostic_only=True)
    for link in links:
        rid = link['requirement_id']
        if link['kind'] == 'conflict':
            edge(rid, link['other_requirement_id'], 'conflicts_with', 'llm_inferred', [link])
        else:
            concept = 'concept:' + rid + ':' + digest(link['concept'])[:16]
            graph.add_node(concept, kind='concept', label=link['concept'])
            edge(rid, concept, 'mentions', 'llm_inferred', [link])
            edge(concept, link['symbol_id'], 'implemented_by', 'llm_inferred', [link])
            if link.get('domain_quote'):
                element='domain:' + digest(link['domain_quote'])[:16]
                graph.add_node(element, kind='domain_element', quote=link['domain_quote'], diagnostic_only=True)
                edge(rid, element, 'modeled_by', 'llm_inferred', [link])
                edge(element, link['symbol_id'], 'implemented_by', 'llm_inferred', [link])
    return GraphSnapshot(graph, document.sha256, structure.source_hash, document.revision_id,
                         structure.unresolved, review or {})


def graph_record(snapshot):
    return {'kg_schema_version': SCHEMA_VERSION, 'prd_hash': snapshot.prd_hash,
        'source_hash': snapshot.source_hash, 'revision_id': snapshot.revision_id,
        'unresolved': snapshot.unresolved, 'review': snapshot.review,
        'nodes': [{'id': key, **attrs} for key, attrs in snapshot.graph.nodes(data=True)],
        'edges': [{'source': a, 'target': b, 'key': key, **attrs}
                  for a, b, key, attrs in snapshot.graph.edges(data=True, keys=True)]}


def write_graph(snapshot, path):
    write_json(path, graph_record(snapshot))
