import json
import sqlite3
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from security_rag.api import app
from security_rag.config import Settings
from security_rag import api,library


@pytest.fixture
def local_library(tmp_path,monkeypatch):
    schema=(Path(__file__).resolve().parents[2]/'database/sqlite/library_schema.sql').read_text()
    path=tmp_path/'library.sqlite3'
    pdf=tmp_path/'data/raw/pdfs/run/manual.pdf';pdf.parent.mkdir(parents=True);pdf.write_bytes(b'%PDF-1.4 test fixture')
    with sqlite3.connect(path) as db:
        db.executescript(schema)
        db.execute('INSERT INTO runs VALUES(?,?,?)',('run','manifest.json','manifest-hash'))
        db.execute('INSERT INTO devices VALUES(?,?,?,?,?,?)',('run','dev','AXIS','Test-CAM','视频监控','https://example.com/source'))
        meta=json.dumps({'source_url':'https://example.com/manual.pdf','discovered_on':'https://example.com/source','extraction_status':'completed_unreviewed'})
        db.execute('INSERT INTO assets VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',('run','A1','dev','datasheet','Camera manual','downloaded','data/raw/pdfs/run/manual.pdf','h1',22,1,'https://example.com/manual.pdf',meta))
        db.execute('INSERT INTO assets VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',('run','A2','dev','manual','Outside path','downloaded','secret.pdf','h2',1,1,'https://example.com/other.pdf',meta))
        db.execute('INSERT INTO pages VALUES(?,?,?,?,?)',('run','A1',1,'This camera supports PoE and ONVIF.','h1'))
    cfg=Settings(library_database=path,api_key='test-access')
    monkeypatch.setattr(library,'settings',lambda:cfg)
    monkeypatch.setattr(library,'PROJECT_ROOT',tmp_path)
    monkeypatch.setattr(api,'settings',lambda:cfg)
    with TestClient(app) as client:
        client.headers['X-API-Key']='test-access'
        yield client


def test_library_filters_pagination_and_scope(local_library):
    client=local_library
    assert client.get('/api/library/summary').json()['extracted_pages']==1
    data=client.get('/api/library/documents?extraction=ready&page_size=1').json()
    assert data['total']==1 and data['items'][0]['asset_id']=='A1'
    assert client.get('/api/library/documents?category=门禁').json()['total']==0
    assert client.get('/api/library/documents?q=%25').json()['total']==0
    assert client.get('/api/library/documents?page=0').status_code==422
    assert client.get('/api/library/documents.csv').headers['content-type'].startswith('text/csv')


def test_library_citation_original_file_and_path_boundary(local_library):
    client=local_library
    result=client.post('/api/library/search',json={'question':'PoE'}).json()
    assert result['answer'] is None and result['indexed_pages']==1
    assert result['evidence'][0]['page']==1 and result['evidence'][0]['citation']=='S1'
    assert 'PoE' in result['evidence'][0]['content']
    assert client.get(result['evidence'][0]['file_url']).content.startswith(b'%PDF-')
    assert client.get('/api/library/documents/run/A2/file').status_code==403
    assert client.get('/api/library/documents/run/missing').status_code==404
    assert client.post('/api/library/search',json={'question':'   '}).status_code==422
    client.headers.pop('X-API-Key')
    assert client.get('/api/library/documents/run/A1/file').status_code==401


def test_connections_do_not_disclose_secrets(local_library):
    data=local_library.get('/api/library/connections').json()
    assert data['chat_configured'] is False
    assert 'test-access' not in json.dumps(data)
    assert local_library.get('/api/health').json()['status']=='ok'


def test_cleaned_layer_and_processing_quality_are_separate(local_library):
    from security_rag.library import settings as library_settings
    cfg=library_settings()
    with sqlite3.connect(cfg.library_database) as db:
        db.execute('INSERT INTO processing_runs VALUES(?,?,?,?,?,?,?,?)',('clean-test','test-rule','start','end','manifest','hash',json.dumps({'pages':1}),json.dumps({'version':'test-rule'})))
        db.execute('INSERT INTO cleaned_pages VALUES(?,?,?,?,?,?,?,?,?)',('run','A1',1,'规范化后 PoE','h1','raw-hash','clean-hash','clean-test','["possible_fused_words"]'))
    result=local_library.post('/api/library/search',json={'question':'PoE','text_source':'cleaned'}).json()
    assert result['text_source']=='cleaned' and result['evidence'][0]['content']=='规范化后 PoE'
    assert result['evidence'][0]['quality_flags']==['possible_fused_words']
    raw=local_library.post('/api/library/search',json={'question':'PoE','text_source':'raw'}).json()
    assert raw['evidence'][0]['content']=='This camera supports PoE and ONVIF.'
    summary=local_library.get('/api/library/summary').json()
    assert summary['clean_documents']==1 and summary['quality_flagged_pages']==1
    processing=local_library.get('/api/library/processing').json()
    assert processing['latest']['processing_run_id']=='clean-test'
    assert processing['examples'][0]['page']==1
    assert 'possible_fused_words' in local_library.get('/api/library/processing/quality.csv').text


def test_exact_model_ranks_above_long_generic_page(local_library):
    from security_rag.library import settings
    with sqlite3.connect(settings().library_database) as db:
        db.execute('INSERT INTO devices VALUES(?,?,?,?,?,?)',('run','other','AXIS','Test-CAM-B','视频监控','https://example.com/other'))
        db.execute("UPDATE assets SET device_id='other' WHERE asset_id='A2'")
        db.execute('INSERT INTO pages VALUES(?,?,?,?,?)',('run','A2',1,'Other device PoE. '*300,'h2'))
    result=local_library.post('/api/library/search',json={'question':'Does Test-CAM support PoE?'}).json()
    assert result['evidence'][0]['asset_id']=='A1'
    assert result['evidence'][0]['retrieval_score']>result['evidence'][1]['retrieval_score']


@pytest.fixture
def indexed_catalog(local_library):
    import hashlib
    from pipelines.retrieval import build

    path = library.settings().library_database
    pages = {
        'A1': 'Test\nX1234\nLE\n' + '无关段落\n' * 400 + 'Horizontal field of view: 71°. ONVIF Profile S.',
        'A2': 'Horizontal field of view: 127°. SIP. ONVIF Profile S.',
    }
    with sqlite3.connect(path) as db:
        db.execute("UPDATE devices SET model='X1234-LE'")
        db.execute("INSERT INTO devices VALUES ('run','dev2','Other','X1234-LE-B','门禁','https://example.com')")
        db.execute("UPDATE assets SET device_id='dev2' WHERE asset_id='A2'")
        db.execute("INSERT INTO processing_runs VALUES ('clean-test','v1','a','b','manifest','hash','{}','{}')")
        for key, text in pages.items():
            pdf = 'h' + key[-1]
            db.execute("INSERT OR REPLACE INTO pages VALUES (?,?,?,?,?)", ('run', key, 1, text, pdf))
            db.execute("INSERT INTO cleaned_pages VALUES (?,?,?,?,?,?,?,?,?)",
                       ('run', key, 1, text, pdf, 'raw', hashlib.sha256(text.encode()).hexdigest(), 'clean-test', '[]'))
        db.execute("INSERT INTO pages VALUES ('run','A1',2,'','h1')")
        db.execute("INSERT INTO cleaned_pages VALUES (?,?,?,?,?,?,?,?,?)",
                   ('run','A1',2,'','h1','raw',hashlib.sha256(b'').hexdigest(),'clean-test','["empty_or_image_page"]'))
    build(path)
    return local_library, path, pages


def test_sparse_search_model_scope_excerpt_and_trace(indexed_catalog):
    client, _, pages = indexed_catalog
    summary = client.get('/api/library/summary').json()
    assert summary['search_index']['pages'] == 2 and summary['clean_pages'] == 3
    assert client.get('/api/library/processing').json()['excluded_pages'][0]['page'] == 2
    body = dict(question='X1234-LE 的视场角', mode='hybrid', text_source='cleaned')
    data = client.post('/api/library/search', json=body).json()
    assert len(data['evidence']) == 1
    hit = data['evidence'][0]
    assert hit['asset_id'] == 'A1' and '71°' in hit['content']
    assert hit['start'] > 0 and pages['A1'][hit['start']:hit['end']] == hit['content']
    assert 0 < hit['cosine'] <= 1 and hit['processing_run_id'] == 'clean-test'
    assert data['retrieval']['translations']['视场角'] == 'field view'
    assert client.post('/api/library/search', json={**body,'text_source':'raw'}).status_code == 422
    for override in ({'brand':'Other'}, {'category':'门禁'}, {'device_model':'X1234-LE-B'},
                     {'kind':'manual'}, {'protocol':'SIP'}, {'question':'X9999 ONVIF'}):
        assert not client.post('/api/library/search', json={**body, **override}).json()['evidence']
    for mode in ('keyword','hybrid'):
        scoped = {**body, 'mode':mode, 'question':'ONVIF', 'protocol':'SIP', 'device_model':'X1234-LE-B'}
        data = client.post('/api/library/search', json=scoped).json()
        assert data['indexed_documents'] == data['indexed_pages'] == 1
        assert [e['asset_id'] for e in data['evidence']] == ['A2']


def test_stale_index_cannot_be_used_and_rebuild_checks_page_hash(indexed_catalog):
    from pipelines.retrieval import build
    client, path, _ = indexed_catalog
    with sqlite3.connect(path) as db:
        db.execute("UPDATE cleaned_pages SET text='replacement ONVIF' WHERE asset_id='A1' AND page=1")
    assert client.get('/api/library/summary').json()['search_index'] is None
    body = dict(question='ONVIF', text_source='cleaned')
    assert client.post('/api/library/search', json={**body, 'mode':'hybrid'}).status_code == 409
    assert client.post('/api/library/search', json=body).json()['evidence']
    with pytest.raises(ValueError, match='来源校验失败'):
        build(path)


@pytest.mark.parametrize('question', ['X1234-LE 的市场价和 ONVIF 版本？','能保证 X1234-LE 与所有 ONVIF 平台兼容吗？'])
def test_unsupported_claims_keep_sources_and_skip_generation(indexed_catalog, question, monkeypatch):
    from security_rag import deepseek
    client, _, _ = indexed_catalog
    monkeypatch.setattr(deepseek, 'call_official', lambda *a: pytest.fail('unexpected external call'))
    response = client.post('/api/library/ask', headers={'X-DeepSeek-Key':'fictional-local-test-key'},
                           json={'question':question, 'mode':'hybrid','text_source':'cleaned','model':'deepseek-flash'})
    data = response.json()
    assert data['evidence'] and data['answer'] is None and data['warnings']
    assert data['generation']['status'] == 'insufficient_evidence'


@pytest.mark.parametrize('mode,source', [('hybrid','cleaned'), ('keyword','raw'), ('keyword','cleaned')])
def test_unknown_model_does_not_fall_back_to_protocol(indexed_catalog, monkeypatch, mode, source):
    from security_rag import deepseek
    client, _, _ = indexed_catalog
    monkeypatch.setattr(deepseek, 'call_official', lambda *a: pytest.fail('unexpected model call'))
    for code in ['ZZ-999X', 'ZZ9999-X', 'ZZ‑999X', 'ZZ-999X-B']:
        body = dict(question=f'{code} 支持 ONVIF 吗？', mode=mode, text_source=source)
        data = client.post('/api/library/ask', json=body, headers={'X-DeepSeek-Key':'fictional-local-test-key'}).json()
        assert not data['evidence'] and data['generation_blocked']
        assert data['generation']['status'] == 'insufficient_evidence'
        assert data['retrieval']['unknown_models'] == [code.lower().replace('‑','-')]
    body['question'] = 'RS-485 IEEE8023 IP66 H.264 ONVIF'
    data = client.post('/api/library/search', json=body).json()
    assert data['evidence'] and not data['generation_blocked']


@pytest.mark.parametrize('question', [
    'What is the price of X1234-LE?', 'What is the PRICE of the X1234-LE ONVIF camera?',
    'X1234-LE pricing', 'How much does X1234-LE cost?', 'X1234-LE 的市场价是多少？',
])
def test_price_guard_both_generation_paths(indexed_catalog, monkeypatch, question):
    from security_rag import deepseek
    client, _, _ = indexed_catalog
    monkeypatch.setattr(deepseek, 'call_official', lambda *a: pytest.fail('unexpected model call'))
    monkeypatch.setattr(library.Providers, 'answer', lambda *a: pytest.fail('unexpected model call'))
    body = dict(question=question, mode='hybrid', text_source='cleaned')
    for route in ('search','ask'):
        data = client.post('/api/library/'+route, json={**body,'generate':route=='search'},
                           headers={'X-DeepSeek-Key':'fictional-local-test-key'}).json()
        assert data['generation_blocked'] and data['answer'] is None
        assert '报价' in data['warnings'][0]


def test_document_export_applies_filters_across_pages(local_library):
    import csv
    import io
    client = local_library
    for filters in ({}, {'q':'Test','category':'视频监控','brand':'AXIS','kind':'datasheet','extraction':'ready'},
                    {'extraction':'pending'}, {'category':'门禁'}, {'q':'%'}):
        result = client.get('/api/library/documents', params={**filters,'page_size':1}).json()
        export = client.get('/api/library/documents.csv', params=filters)
        rows = list(csv.reader(io.StringIO(export.content.decode('utf-8-sig'))))[1:]
        assert len(rows) == result['total']
        assert [r[1] for r in rows[:1]] == [r['asset_id'] for r in result['items']]


def test_unresolved_degree_blocks_raw_generation(local_library):
    with sqlite3.connect(library.settings().library_database) as db:
        db.execute("UPDATE pages SET text=? WHERE asset_id='A1'", ('Field of view:\n1\n15°',))
    result = local_library.post('/api/library/search', json={'question':'view','generate':True}).json()
    assert 'split_degree_review' in result['evidence'][0]['quality_flags']
    assert result['generation_blocked'] and result['answer'] is None
