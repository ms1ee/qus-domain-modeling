"""Keep secondary rules and list ownership visible without rewriting authority."""
from kg.candidates import requirement_view
from kg.sources import index_prd


def view(text, rid='R0001'):
    return requirement_view(index_prd(text, revision_id=0), rid)


def test_attribute_list_retains_each_property_and_coordinate_tuple():
    text='- Vehicle attributes: ID (unique), location (7, 9), speed (12 m/s), state (0=idle).'
    result=view(text)
    assert 'fragments' in result
    assert [f['text'] for f in result['fragments']]==[
        'ID (unique)', 'location (7, 9)', 'speed (12 m/s)', 'state (0=idle).']
    for fragment in result['fragments']:
        assert text[fragment['start']:fragment['end']]==fragment['text']
    assert result['text']==text
    assert result['fragment_context']['text']=='- Vehicle attributes:'


def test_semicolon_rule_is_not_hidden_by_first_configuration_clause():
    result=view('- Eligibility settings: configure excluded teams; their members remain eligible.')
    assert 'fragments' in result
    assert [f['text'] for f in result['fragments']]==[
        'configure excluded teams', 'their members remain eligible.']


def test_conditional_commas_are_not_detached_from_their_condition():
    result=view('- When the batch is full, stop accepting work, unless an override is active.')
    assert 'fragments' in result
    assert len(result['fragments'])==1
    assert 'When the batch is full' in result['fragments'][0]['text']
    assert 'unless an override' in result['fragments'][0]['text']


def test_enumeration_keeps_its_owner_without_importing_sibling_values():
    text='# Device\n- Mode enumeration:\n    - 0: idle.\n    - 1: busy.\n- Unrelated value: 99.\n'
    result=view(text,'R0003')
    assert 'list_context' in result
    assert [v['id'] for v in result['list_context']]==['R0002']
    assert result['list_context'][0]['text']=='- Mode enumeration:'
    assert 'busy' not in str(result) and '99' not in str(result)
    assert result['fragments'][0]['text']=='0: idle.'


def test_offsets_cover_unicode_and_quoted_delimiters():
    text='## 규칙\n- Labels: title ("x, y"), label (`a;b`); display both.\n'
    result=view(text,'R0002')
    assert 'fragments' in result
    assert any('`a;b`' in f['text'] for f in result['fragments'])
    for f in result['fragments']:
        assert text[f['start']:f['end']]==f['text']


def test_quoted_label_and_url_are_not_treated_as_attribute_headers():
    result=view('- Visit https://example.org/a,b and preserve "label: value".')
    assert 'fragments' in result
    assert len(result['fragments'])==1
    assert 'https://' in result['fragments'][0]['text']
