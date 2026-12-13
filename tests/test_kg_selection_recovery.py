import json
import pytest

from kg.link_protocol import LinkSelection, SelectionError
from test_kg_link_protocol import inputs, implementation


def pending_selection(tmp_path):
    data=inputs(tmp_path)
    selector=LinkSelection(kind='links',document=data['document'],symbols=data['structure'].symbols,
                           spans={},source_hash=data['structure'].source_hash,output_dir=tmp_path/'selection')
    with pytest.raises(SelectionError):
        selector.validate({'links':[implementation(),implementation('R9999')]})
    return selector


def test_whole_resubmission_can_fix_pending_slot_without_replacing_valid_anchor(tmp_path):
    selection=pending_selection(tmp_path)
    before=selection.accepted[0]
    links=selection.validate({'links':[implementation(),implementation('R0002')]})
    assert links[0]==before
    assert links[1]['prd_quote']=='- Return the total.'


def test_whole_resubmission_cannot_rewrite_already_accepted_link(tmp_path):
    selection=pending_selection(tmp_path)
    with pytest.raises(SelectionError):
        selection.validate({'links':[implementation('R0003'),implementation('R0002')]})
    assert selection.accepted[0]['requirement_id']=='R0001'
    assert 1 in selection.pending


def test_explicit_abstention_preserves_valid_links_and_records_unresolved_proposal(tmp_path):
    selection=pending_selection(tmp_path)
    links=selection.validate({'repairs':[{'index':1,'entry':None,'reason':'No supplied source supports this reference.'}]})
    assert len(links)==1 and links[0]['requirement_id']=='R0001'
    saved=json.loads((tmp_path/'selection/selection.json').read_text())
    assert saved['withdrawn']['1']['entry']['requirement_id']=='R9999'
    assert saved['withdrawn']['1']['reason']=='No supplied source supports this reference.'
    assert saved['pending']=={}


@pytest.mark.parametrize('correction',[
    {'index':1,'entry':None,'reason':''},
    {'index':0,'entry':None,'reason':'Discard accepted link'},
])
def test_abstention_is_explicit_and_cannot_discard_valid_slots(tmp_path,correction):
    selection=pending_selection(tmp_path)
    with pytest.raises(SelectionError): selection.validate({'repairs':[correction]})
    assert selection.accepted[0]['requirement_id']=='R0001'
    assert 1 in selection.pending
