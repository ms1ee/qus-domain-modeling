from copy import deepcopy
import pytest
from kg.graph import build_graph
from kg.ranking import diagnose
from kg.schema import Structure
from kg.sources import index_prd


def scenario():
    d = index_prd('First rule.\n\nSame rule.\n\nOther rule.', revision_id=0)
    ids = list(d.items)
    s = Structure({name: {'id': name, 'kind': 'function', 'text': 'return 1', 'module': 'a'}
                   for name in ('a.foo', 'a.other')}, [], {
        m: {'targets': ['a.foo'] if m != '4' else ['a.other'], 'test_ids': ['test:' + m],
            'resolved': True, 'reasons': []} for m in ('1','2','3','4')}, [], 'code-hash')
    links = [{'kind': 'implements', 'requirement_id': rid, 'symbol_id': 'a.foo',
              'prd_quote': d.items[rid]['text'], 'code_quote': 'return 1', 'concept': 'rule'} for rid in ids[:2]]
    links.append({'kind': 'conflict', 'requirement_id': ids[0], 'other_requirement_id': ids[2],
                  'prd_quote': 'First rule.', 'other_quote': 'Other rule.'})
    g = build_graph(d, s, '', links)
    v = {'source_hash': 'code-hash', 'prd_hash': d.sha256, 'items': {
         m: {'status': 'pass' if m == '3' else 'fail', 'cases': [
             {'status': 'pass' if m == '3' else 'fail', 'message': 'AssertionError'}]}
         for m in ('1','2','3','4')}}
    return d, g, v


def test_ochiai_counts():
    d,g,v = scenario()
    row = diagnose(g,v).rows[next(iter(d.items))]
    assert (row['ef'],row['ep'],row['nf']) == (2,1,1)
    assert row['score'] == pytest.approx(2/3)


def test_scored_item_union_and_unknowns():
    d,g,v = scenario()
    rid = next(iter(d.items))
    v['items']['1']['cases'] *= 3
    assert diagnose(g,v).rows[rid]['ef'] == 2
    v['items']['2']['cases'][0]['message'] = 'ImportError: no module'
    diag = diagnose(g,v)
    assert diag.rows[rid]['ef'] == 1
    assert not diag.observations['2']['usable']


def test_tied_requirements_share_score():
    d,g,v = scenario()
    diag = diagnose(g,v,top_k=1)
    a,b,_ = d.items
    assert diag.rows[a]['score'] == diag.rows[b]['score']
    assert diag.rows[a]['rank'] == diag.rows[b]['rank']
    assert diag.selected == [a, b]
    assert diag.included_ties == [b]
    assert diag.cutoff_ties == []


def test_conflict_partner_of_a_boundary_tie_is_available_for_prd_editing():
    from kg.editing import build_edit_context
    from kg.schema import SourceRegistry
    d,g,v = scenario()
    a,b,c = d.items
    for source,target,key in list(g.graph.edges(keys=True)):
        if g.graph[source][target][key]['relation'] == 'conflicts_with':
            g.graph.remove_edge(source,target,key)
    g.graph.add_edge(b,c,relation='conflicts_with',method='llm_inferred')
    diag = diagnose(g,v,top_k=1)
    context = build_edit_context(document=d,registry=SourceRegistry({}),diagnostic=diag,
                                 validation=v,history=[],artifacts={})
    assert set(context['selected_items']) == {a,b,c}
    assert diag.conflict_partners == [c]
    assert context['included_ties'] == [b]


def test_zero_denominator_and_no_failed_items():
    d,g,v = scenario()
    for item in v['items'].values():
        item['status'] = item['cases'][0]['status'] = 'pass'
    diag = diagnose(g,v)
    assert not diag.selected
    assert all(row['score'] is None for row in diag.rows.values())


def test_unlinked_requirement_is_unranked():
    d,g,v = scenario()
    assert diagnose(g,v).rows[list(d.items)[2]]['score'] is None


def test_cross_revision_observations_rejected():
    d,g,v = scenario()
    for changed in ({'source_hash': 'other'}, {'prd_hash': 'other'}):
        with pytest.raises(ValueError):
            diagnose(g,{**v,**changed})


def test_conflict_partner_is_context_not_extra_coverage():
    d,g,v = scenario()
    diag = diagnose(g,v,top_k=1)
    assert diag.conflict_partners == [list(d.items)[2]]
    assert diag.rows[list(d.items)[2]]['score'] is None


def test_unresolved_pair_blocks_both_endpoints_but_does_not_hide_independent_tie():
    d, g, v = scenario()
    a, b, c = d.items
    g.review = {'unresolved_candidates':[{'candidate_id':'C0001','requirement_id':a,
                                           'other_requirement_id':b}]}
    diag = diagnose(g,v,top_k=1)
    assert not diag.selected and not diag.conflict_partners
    assert diag.withheld_targets == {a:['C0001'], b:['C0001']}
    assert diag.rows[a]['rank'] == diag.rows[b]['rank'] == 1
    g.review = {'unresolved_candidates':[{'candidate_id':'M0001','requirement_id':a,
                                           'symbol_id':'a.other'}]}
    diag = diagnose(g,v,top_k=1)
    assert diag.selected == [b] and diag.included_ties == [b]
    assert not diag.conflict_partners and not diag.conflict_evidence
    assert {m['requirement_id'] for m in diag.mapping_evidence} == {b}


def test_unresolved_partner_cannot_return_through_a_confirmed_conflict():
    d,g,v = scenario()
    a,b,c = d.items
    g.review = {'unresolved_candidates':[{'candidate_id':'M0002','requirement_id':c,
                                           'symbol_id':'a.foo'}]}
    diag = diagnose(g,v)
    assert diag.selected == [a,b] and not diag.conflict_partners
    assert diag.withheld_targets == {c:['M0002']}
    assert diag.conflict_evidence == []
