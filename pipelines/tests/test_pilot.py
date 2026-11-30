"""切分追溯约束；使用隔离的合成文本，不充当设备知识。"""
import pytest
from pipelines.chunking.rules import split_page
from pipelines.evaluation.pilot import locate


def test_lossless_offsets_unicode_crlf_and_oversize_lines():
    text='标题\n供电 12 V DC；不支持功能 X\n\n'+'α'*1500+'\r\n尾页\u2028保留\n'
    pieces=split_page(text,80)
    assert ''.join(p['text'] for p in pieces)==text
    assert pieces[0]['start']==0 and pieces[-1]['end']==len(text)
    for a,b in zip(pieces,pieces[1:]):assert a['end']==b['start']
    for p in pieces:assert text[p['start']:p['end']]==p['text']
    assert any('oversize_line' in p['flags'] for p in pieces)


def test_layout_is_kept_together_and_not_claimed_as_parsed_table():
    text='Specifications\nModel A Model B\nPower 12 V 24 V\n'+'other row\n'*300
    parts=split_page(text)
    assert len(parts)==1 and parts[0]['text']==text
    assert parts[0]['kind']=='layout_page' and 'oversize_page' in parts[0]['flags']


def test_quote_matching_maps_whitespace_back_to_source_without_guessing():
    text='前缀\n12\n V\tDC\n尾部'
    a,b=locate(text,'12 V DC')
    assert text[a:b]=='12\n V\tDC'
    with pytest.raises(ValueError):locate(text,'24 V DC')
    with pytest.raises(ValueError):locate(text,' ')
    assert split_page('')==[]
