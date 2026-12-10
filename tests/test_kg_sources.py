import json
import pytest

from kg.sources import build_registry, index_prd, validate_citation
from kg.schema import EvidenceError


def test_registry_excludes_sibling_prds_and_tests(tmp_path):
    selected = tmp_path / 'selected.md'
    selected.write_text('# Rules\n\nUse supported values.\n')
    (tmp_path / 'vanilla_PRD.md').write_text('HIDDEN_ORIGINAL')
    (tmp_path / 'test_secret.py').write_text('HIDDEN_TEST')
    data = tmp_path / 'src'
    data.mkdir()
    (data / 'data.json').write_text('{"fare": 3}')
    registry = build_registry(selected, 'API signature', data)
    projection = json.dumps(registry.to_dict())
    assert 'HIDDEN_' not in projection
    assert set(registry.sources) == {'prd:initial', 'interface', 'data:data.json'}


def test_source_offsets_and_lineage():
    text = '# Rules\n\n- First.\n- Second.\n\n| A | B |\n|---|---|\n| 1 | 2 |\n'
    before = index_prd(text, revision_id=0)
    second = next(x for x in before.items.values() if x['text'] == '- Second.')
    first = next(x for x in before.items.values() if x['text'] == '- First.')
    after = index_prd(text.replace('- First.', '- First.\n\n- Added.').replace('- Second.', '- Replaced.'), revision_id=1,
                      previous=before, edits=[{'op': 'replace_item', 'target_id': second['id'],
                                               'new_text': '- Replaced.', 'citations': []},
                                              {'op':'insert_item','target_id':first['id'],
                                               'new_text':'- Added.','citations':[]}])
    assert after.items[second['id']]['text'] == '- Replaced.'
    added = next(x for x in after.items.values() if x['text'] == '- Added.')
    assert added['id'] not in before.items
    for item in after.items.values():
        assert after.text[item['start']:item['end']] == item['text']
    unchanged = next(x for x in before.items.values() if x['text'] == '- First.')
    assert after.items[unchanged['id']]['text'] == '- First.'


def test_no_provided_directory(tmp_path):
    prd = tmp_path / 'selected.md'
    prd.write_text('Only this PRD.')
    assert len(build_registry(prd, 'interface', tmp_path / 'missing').sources) == 2


def test_invalid_quote_hash_or_path_rejected(tmp_path):
    prd = tmp_path / 'selected.md'
    prd.write_text('Limit is 3.')
    registry = build_registry(prd, 'API', None)
    source = registry.sources['prd:initial']
    citation = {'source_id': 'prd:initial', 'sha256': source['sha256'],
                'start': 0, 'end': 11, 'quote': 'Limit is 3.'}
    assert validate_citation(registry, citation)['source_id'] == 'prd:initial'
    for change in ({'sha256': 'stale'}, {'quote': 'Limit is 4.'}, {'source_id': '../test.py'},
                   {'source_id': 'code:fare.py'}, {'start': -1}):
        with pytest.raises(EvidenceError):
            validate_citation(registry, {**citation, **change})


def test_symlinks_not_allowed_as_authorities(tmp_path):
    prd = tmp_path / 'selected.md'
    prd.write_text('Rule')
    provided = tmp_path / 'src'
    provided.mkdir()
    (provided / 'leak').symlink_to(prd)
    with pytest.raises(EvidenceError):
        build_registry(prd, 'API', provided)
