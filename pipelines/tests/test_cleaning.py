import re
from pipelines.cleaning.rules import clean_page,quality_flags


def test_cleaning_preserves_specs_model_numbers_units_and_negation():
    raw='\ufeff  DS-2CD\t  12.5 V\r\n不支持\u00a0ONVIF; -30°C ~ +60°C\r\n\n\n\n'
    text,mapping,rules=clean_page(raw)
    assert text.startswith('DS-2CD 12.5 V\n不支持 ONVIF; -30°C ~ +60°C\n')
    assert mapping[0]['raw_start']==0 and mapping[-1]['raw_end']==len(raw)
    assert mapping[-1]['clean_end']==len(text)
    assert mapping[-1]['operations']==['collapse_blank_lines']
    assert 'normalize_line_ending' in rules and 'normalize_space' in rules
    for before,after in zip(mapping,mapping[1:]):
        assert before['raw_end']==after['raw_start'] and before['clean_end']==after['clean_start']


def test_cleaning_does_not_guess_words_or_remove_repeated_lines():
    raw='PoweroverEthernet\nAXIS M1\n065-LW\nManufacturer header\nManufacturer header\n'
    text,_,_=clean_page(raw)
    assert text==raw
    assert 'empty_or_image_page' in quality_flags('','')
    assert 'fragmented_short_lines' in quality_flags('A\n'*30,'A\n'*30)
    assert 'possible_fused_words' in quality_flags('A'*50,'A'*50)
    assert 'replacement_character' in quality_flags('x\ufffdy','x\ufffdy')


def test_jsonl_reader_preserves_unicode_line_separators_inside_text(tmp_path):
    import json
    from pipelines.jsonl import read_jsonl
    rows=[{'text':'英文\u2028中文\u0085内容\u2029结束'},{'text':'第二页'}]
    path=tmp_path/'sample.jsonl'
    path.write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows))
    assert list(read_jsonl(path))==rows


def test_join_degrees_requires_contiguous_layout_number_and_matching_context():
    raw = 'Horizontal\nfield\nof\nview:\n1\n15°\nVertical\nfield\nof\nview:\n6\n1°\n'
    for layout in ('', 'Other 115° Another 61°', 'view: 1 15°\nview: 6 1°', 'view: 2115°'):
        text, _, changes = clean_page(raw, lambda: layout)
        assert text == raw
        assert 'split_degree_review' in quality_flags(raw, text, changes)
    layout = 'Horizontal field of view: 115°\nVertical field of view: 61°'
    text, mapping, changes = clean_page(raw, lambda: layout)
    assert text == raw.replace('1\n15°','115°').replace('6\n1°','61°')
    assert changes['join_split_degree'] == 2
    assert 'degree_layout_checked' in quality_flags(raw, text, changes)
    assert 'split_degree_review' not in quality_flags(raw, text, changes)
    assert mapping[-1]['clean_end'] == len(text)
    for line in mapping:
        original = raw[line['raw_start']:line['raw_end']]
        expected = original.rstrip('\n') if 'join_split_degree' in line['operations'] else original
        assert text[line['clean_start']:line['clean_end']] == expected


def test_multi_break_and_adjacent_table_numbers():
    raw = 'Angle:\n1\n1\n0°\nVoltage\n1\n15 V\n'
    text, _, changes = clean_page(raw, lambda: 'Angle: 110°')
    assert text == 'Angle:\n110°\nVoltage\n1\n15 V\n'
    assert changes['join_split_degree'] == 2
