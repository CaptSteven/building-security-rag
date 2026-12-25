"""本地资料目录的只读服务。与 PostgreSQL RAG 服务、原始资料分层隔离。"""
import csv
import hashlib
import io
import json
import re
import sqlite3
from typing import Literal
from collections import Counter
from contextlib import contextmanager
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from .config import PROJECT_ROOT, settings
from .providers import Providers
from .retrieval import attach_index, excerpt, query_features, ranked_pages

router = APIRouter(prefix='/api/library', tags=['本地资料库'])


@contextmanager
def database():
    path=settings().library_database.resolve()
    if not path.is_file():
        raise HTTPException(503,'资料目录数据库不存在，请先运行 build_library')
    conn=sqlite3.connect(f'{path.as_uri()}?mode=ro',uri=True)
    conn.row_factory=sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def present(row):
    value=dict(row)
    meta=json.loads(value.pop('metadata_json','{}'))
    value.update(source_url=meta.get('source_url',value.get('source_url')),source_page=meta.get('discovered_on',value.get('source_page')),
                 retrieved_at=meta.get('retrieved_at'),extraction_status=meta.get('extraction_status','not_started'),
                 review_status=meta.get('review_status','unreviewed'),cleaning_status=meta.get('cleaning_status','not_started'),
                 cleaning_rules_version=meta.get('cleaning_rules_version'),quality_flagged_pages=meta.get('quality_flagged_pages',0))
    value['file_url']=f"/api/library/documents/{value['run_id']}/{value['asset_id']}/file"
    return value


SELECT="""SELECT a.*,d.brand,d.model,d.category,d.source_page,
    (SELECT count(*) FROM pages p WHERE p.run_id=a.run_id AND p.asset_id=a.asset_id) AS extracted_pages
    FROM assets a JOIN devices d USING(run_id,device_id)"""


def where(q='',category='',brand='',kind='',extraction=''):
    clauses=["a.status='downloaded'", "lower(a.path) LIKE '%.pdf'"];args=[]
    if q.strip():
        # 子串查询保留字面语义，防止 % 和 _ 被用作隐式通配符。
        pattern='%'+q.strip().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        clauses.append("(a.title LIKE ? ESCAPE '\\' OR d.model LIKE ? ESCAPE '\\' OR d.brand LIKE ? ESCAPE '\\')")
        args.extend([pattern]*3)
    for field,value in [('d.category',category),('d.brand',brand),('a.kind',kind)]:
        if value:clauses.append(field+'=?');args.append(value)
    if extraction in ['ready','pending']:
        clauses.append(('' if extraction=='ready' else 'NOT ')+"EXISTS(SELECT 1 FROM pages p WHERE p.run_id=a.run_id AND p.asset_id=a.asset_id)")
    return ' AND '.join(clauses),args


@router.get('/summary')
def summary():
    with database() as db:
        index=attach_index(db,settings().library_database)
        rows=db.execute(SELECT+" WHERE a.status='downloaded' AND lower(a.path) LIKE '%.pdf'").fetchall()
        total_text=db.execute('SELECT count(*) FROM pages').fetchone()[0]
        runs=[dict(r) for r in db.execute('SELECT * FROM runs ORDER BY run_id DESC')]
        pending=db.execute("SELECT count(*) FROM assets WHERE status IN ('manual_required','failed')").fetchone()[0]
        has_cleaned=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cleaned_pages'").fetchone()
        clean_count=clean_pages=flagged_pages=flagged_docs=0
        if has_cleaned:
            clean_count=db.execute("SELECT count(*) FROM (SELECT DISTINCT run_id,asset_id FROM cleaned_pages)").fetchone()[0]
            clean_pages=db.execute('SELECT count(*) FROM cleaned_pages').fetchone()[0]
            flagged_pages=db.execute("SELECT count(*) FROM cleaned_pages WHERE flags_json!='[]'").fetchone()[0]
            flagged_docs=db.execute("SELECT count(*) FROM (SELECT DISTINCT run_id,asset_id FROM cleaned_pages WHERE flags_json!='[]')").fetchone()[0]

    unique={row['sha256']:row for row in rows}
    docs=list(unique.values())
    return dict(documents=len(docs),pdf_pages=sum(r['page_count'] or 0 for r in docs),bytes=sum(r['byte_size'] or 0 for r in docs),
                extracted_documents=sum(bool(r['extracted_pages']) for r in docs),extracted_pages=total_text,
                pending_documents=sum(not r['extracted_pages'] for r in docs),attention=pending,
                categories=dict(Counter(r['category'] for r in docs)),brands=dict(Counter(r['brand'] for r in docs)),
                kinds=dict(Counter(r['kind'] for r in docs)),groups=len({r['device_id'] for r in docs}),runs=runs,
                clean_documents=clean_count,clean_pages=clean_pages,quality_flagged_pages=flagged_pages,quality_flagged_documents=flagged_docs,
                reviewed_documents=sum(json.loads(r["metadata_json"]).get("review_status")=="verified" for r in docs),
                chunk_documents=0,vector_documents=index["documents"] if index else 0,
                search_index=index,search_facets=[dict(zip(("category","brand","model","kind"),item))
                    for item in sorted({tuple(r[k] or '' for k in ('category','brand','model','kind')) for r in rows})])


@router.get('/documents')
def documents(q:str=Query('',max_length=200),category:str='',brand:str='',kind:str='',extraction:str='',
              page:int=Query(1,ge=1),page_size:int=Query(12,ge=1,le=100)):
    clause,args=where(q,category,brand,kind,extraction)
    with database() as db:
        count=db.execute('SELECT count(*) FROM assets a JOIN devices d USING(run_id,device_id) WHERE '+clause,args).fetchone()[0]
        rows=db.execute(SELECT+' WHERE '+clause+' ORDER BY a.run_id DESC,d.category,d.model,a.asset_id LIMIT ? OFFSET ?',
                        [*args,page_size,(page-1)*page_size]).fetchall()
    return dict(items=[present(r) for r in rows],total=count,page=page,page_size=page_size)


@router.get('/documents.csv')
def export_csv(q:str=Query('',max_length=200),category:str='',brand:str='',kind:str='',extraction:str=''):
    clause,args=where(q,category,brand,kind,extraction)
    with database() as db:
        rows=db.execute(SELECT+' WHERE '+clause+' ORDER BY a.run_id DESC,d.category,d.model,a.asset_id',args).fetchall()
    stream=io.StringIO();writer=csv.writer(stream)
    writer.writerow(['批次','编号','品牌','产品/系列','设备类别','资料类型','页数','SHA-256','相对路径','官方来源'])
    for r in rows:
        values=[r[k] for k in ['run_id','asset_id','brand','model','category','kind','page_count','sha256','path','source_page']]
        # CSV 在表格软件中打开时避免被厂商文字当作公式。
        writer.writerow(["'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v for v in values])
    return Response('\ufeff'+stream.getvalue(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="security-library.csv"'})


def get_document(run_id,asset_id):
    with database() as db:
        row=db.execute(SELECT+" WHERE a.run_id=? AND a.asset_id=? AND a.status='downloaded' AND lower(a.path) LIKE '%.pdf'",(run_id,asset_id)).fetchone()
    if not row:raise HTTPException(404,'资料不存在')
    return row


@router.get('/documents/{run_id}/{asset_id}')
def detail(run_id:str,asset_id:str):
    row=get_document(run_id,asset_id)
    with database() as db:
        pages=[dict(p) for p in db.execute('SELECT page,substr(text,1,3000) AS text FROM pages WHERE run_id=? AND asset_id=? ORDER BY page LIMIT 3',(run_id,asset_id))]
    return dict(**present(row),text_preview=pages)


@router.get('/documents/{run_id}/{asset_id}/file')
def pdf_file(run_id:str,asset_id:str):
    row=get_document(run_id,asset_id)
    path=(PROJECT_ROOT/row['path']).resolve()
    if not path.is_relative_to((PROJECT_ROOT/'data/raw/pdfs').resolve()) or path.suffix.lower()!='.pdf':
        raise HTTPException(403,'文件路径不允许访问')
    if not path.is_file():
        if not settings().remote_pdf_enabled:
            raise HTTPException(404,'原件文件缺失')
        from .remote_pdf import fetch_pdf
        data=fetch_pdf(row['source_url'],row['sha256'])
        return Response(data,media_type='application/pdf',headers={
            'X-Content-Type-Options':'nosniff','Cache-Control':'public, max-age=3600'})
    return FileResponse(path,media_type='application/pdf',filename=path.name,content_disposition_type='inline',
                        headers={'X-Content-Type-Options':'nosniff','Cache-Control':'private, no-store'})


class SearchBody(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    category: str = Field(default="", max_length=80)
    brand: str = Field(default="", max_length=100)
    device_model: str = Field(default="", max_length=200)
    kind: str = Field(default="", max_length=80)
    protocol: Literal["", "ONVIF", "RTSP", "OSDP", "Wiegand", "SIP", "PoE"] = ""
    mode: Literal["keyword", "hybrid"] = "keyword"
    generate: bool = False
    top_k: int = Field(default=6, ge=1, le=12)
    text_source: Literal["raw", "cleaned"] = "raw"


def keyword_pages(db, question, select, scope, args, limit):
    # Retain the original keyword ranking as a reproducible baseline.
    stopwords = set("the and does this that with have has can for what which support supports how its are not".split())
    words = re.findall(r'[A-Za-z0-9][A-Za-z0-9_.-]{1,}', question)
    terms = list(dict.fromkeys([question, *[w for w in words if w.lower() not in stopwords]]))[:12]
    condition = ' OR '.join('instr(lower(p.text),lower(?))>0' for _ in terms)
    score = '+'.join("""(CASE WHEN instr(' '||lower(d.model)||' ',' '||lower(?)||' ')>0 THEN 100
        WHEN instr(lower(d.model),lower(?))>0 THEN 10 ELSE 0 END +
        CASE WHEN instr(lower(p.text),lower(?))>0 THEN 1 ELSE 0 END)""" for _ in terms)
    sql = f"""SELECT ({score}) AS retrieval_score, {select} WHERE {scope} AND ({condition})
        ORDER BY retrieval_score DESC,length(p.text) DESC,a.run_id,a.asset_id,p.page LIMIT ?"""
    rows = db.execute(sql, [*[word for word in terms for _ in range(3)], *args, *terms, limit])
    return [dict(r) for r in rows], terms


def evidence_record(row, query, terms, citation):
    meta = json.loads(row.pop('metadata_json'))
    text = row.pop('text')
    if query is None:
        lower = text.lower()
        positions = [lower.find(term.lower()) for term in terms if term.lower() in lower]
        start = max(0, min(positions, default=0)-160)
        content = text[start:start+1300]
    else:
        start, content = excerpt(text, query)
    flags = json.loads(row.pop('flags_json'))
    # Raw extraction and earlier snapshots may lack the new quality annotations.
    if re.search(r'(?m)^(?:[0-9]{1,2}\r?\n){1,2}[0-9]{1,2}°', text) and 'split_degree_review' not in flags:
        flags.append('split_degree_review')
    row.update(
        content=content, start=start, end=start+len(content),
        page_sha256=hashlib.sha256(text.encode()).hexdigest(),
        quality_flags=flags,
        source_url=meta.get('source_url') or row['source_url'],
        source_page=meta.get('discovered_on') or row['source_page'],
        file_url=f"/api/library/documents/{row['run_id']}/{row['asset_id']}/file",
        citation=citation,
    )
    return row


def generation_limit(question):
    """The catalog contains manufacturer documents, not transaction or interoperability records."""
    if re.search(r'成交价|报价|市场价|售价|多少钱|价格|价钱|单价|'
                 r'(?<![a-z0-9])(?:prices?|pricing|costs?(?!-effective)|quotation|how much (?:is|are))(?![a-z0-9])',
                 question, re.I):
        return '资料库未收录交易或报价记录，无法据此确认价格。'
    if (re.search(r'兼容|互通|互联|compatib|interoperab', question, re.I)
            and re.search(r'保证|任意|所有|无条件|一定|全部|guarantee|unconditional|all (?:versions|firmware|platforms)', question, re.I)):
        return '共同协议不能证明所有版本或平台均兼容，请核对具体型号、固件和厂商兼容性声明。'
    return None


@router.post('/search')
def search(body: SearchBody):
    question = body.question.strip()
    if not question:
        raise HTTPException(422, '请输入有效问题或关键词')
    cleaned = body.text_source == 'cleaned'
    hybrid = body.mode == 'hybrid'
    if hybrid and not cleaned:
        raise HTTPException(422, '混合检索需要选择清洗文本')
    table = 'cleaned_pages' if cleaned else 'pages'
    scope, args = where(category=body.category, brand=body.brand, kind=body.kind)
    if body.device_model:
        scope += ' AND d.model=?'
        args.append(body.device_model)
    join = f"""FROM {table} p JOIN assets a USING(run_id,asset_id)
               JOIN devices d ON d.run_id=a.run_id AND d.device_id=a.device_id"""
    details = 'p.flags_json, p.processing_run_id' if cleaned else "'[]' AS flags_json, NULL AS processing_run_id"
    select = f"""p.page,p.text,a.run_id,a.asset_id,a.title,a.sha256,a.kind,a.source_url,
                 a.metadata_json,d.brand,d.model,d.category,d.source_page,{details} {join}"""
    query = None
    terms = []
    with database() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            raise HTTPException(409, '该文本层尚未建立，请先使用原始提取文本')
        if body.protocol:
            pattern = re.compile(r"(?<![a-z0-9])" + re.escape(body.protocol) + r"(?![a-z0-9])", re.I)
            db.create_function('mentions', 1, lambda text: bool(pattern.search(text)), deterministic=True)
            scope += ' AND mentions(p.text)'
        models = [r[0] for r in db.execute("SELECT DISTINCT model FROM downloaded_pdfs WHERE model IS NOT NULL")]
        requested, hints, features, missing = query_features(question, models)
        # Family manuals may list variants absent from the catalog. Only allow
        # those on pages explicitly mentioning every unlisted code as a whole.
        if missing:
            codes = [re.compile(r'(?<![a-z0-9-])'+re.escape(code)+r'(?![a-z0-9-])', re.I) for code in missing]
            db.create_function('has_codes', 1, lambda text: all(c.search(text) for c in codes), deterministic=True)
            scope += ' AND has_codes(p.text)'
        trace = {'model_terms': sorted(requested), 'unknown_models': []}
        if hybrid:
            index = attach_index(db, settings().library_database)
            if not index:
                raise HTTPException(409, '清洗文本索引缺失或与资料库不匹配，请切换关键词检索或重建索引')
            scope += ' AND p.rowid IN (SELECT page_id FROM sparse.indexed_pages)'
            ranking, query = ranked_pages(db, question, scope, args, body.top_k, requested, hints, features)
            trace.update(index=index, query_terms=sorted(query), translations=hints)
            rows = []
            for pk, score, cosine in ranking:
                row = db.execute(f"SELECT {select} WHERE p.rowid=?", (pk,)).fetchone()
                rows.append(dict(row, retrieval_score=score, cosine=cosine))
        else:
            rows, terms = keyword_pages(db, question, select, scope, args, body.top_k)
            trace['query_terms'] = terms
        counts = db.execute(f"""SELECT count(*),coalesce(sum(n),0) FROM
            (SELECT count(*) AS n {join} WHERE {scope} GROUP BY a.run_id,a.asset_id)""", args).fetchone()
    results = [evidence_record(row, query, terms, f'S{i}') for i, row in enumerate(rows, 1)]
    answer = None
    warnings = []
    limit = generation_limit(question)
    if limit:
        warnings.append(limit)
    if missing and not results:
        trace['unknown_models'] = sorted(missing)
        warnings.append('当前范围未找到完整型号 ' + '、'.join(sorted(missing)).upper() + ' 的对应证据，请核对型号或筛选条件。')
    if any('split_degree_review' in r['quality_flags'] for r in results):
        warnings.append('检测到度数可能被断行拆分，已暂停生成，请对照 PDF 原件核验。')
    blocked = bool(warnings)
    if body.generate and not blocked:
        if not results:
            answer = '现有提取文本中没有找到对应证据，无法据此回答。'
        else:
            answer = Providers(settings()).answer(question, json.dumps(results, ensure_ascii=False))
            cited = set(re.findall(r'\[(S\d+)\]', answer))
            if not cited or not cited <= {r['citation'] for r in results}:
                answer = None
                warnings.append('模型引用缺失或包含无效编号，回答已隐藏。请检查原文证据。')
    trace['filters'] = body.model_dump(include={'category', 'brand', 'device_model', 'kind', 'protocol', 'top_k'})
    return dict(evidence=results, answer=answer, warnings=warnings, mode=body.mode, generation_blocked=blocked,
                indexed_documents=counts[0], indexed_pages=counts[1], retrieval=trace,
                text_source=body.text_source, note='页内偏移按 Unicode 字符计，左闭右开。内容与表格请对照原始 PDF 核验。')


@router.get('/connections')
def connections():
    cfg=settings()
    with database() as db:
        index=attach_index(db,cfg.library_database)
    return dict(library='connected',chat_configured=bool(cfg.chat_api_key),chat_model=cfg.chat_model,
                embedding_configured=cfg.embedding_model!='replace-with-your-embedding-model',
                vector_status='sparse_ready' if index else 'not_indexed',authentication_enabled=bool(cfg.api_key),deepseek_byok=True,
                note='本地 TF-IDF 索引独立于 /query 使用的 PostgreSQL 和嵌入模型。')


@router.get('/attention')
def attention():
    with database() as db:
        rows=db.execute(SELECT+" WHERE a.status IN ('manual_required','failed') ORDER BY a.run_id,a.asset_id").fetchall()
    result=[]
    for row in rows:
        r=present(row)
        meta=json.loads(row['metadata_json']);r['error']=meta.get('error')
        r.pop('file_url',None);result.append(r)
    return {'items':result}


@router.get('/processing')
def processing():
    with database() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='processing_runs'").fetchone():
            return dict(latest=None,examples=[])
        latest=db.execute('SELECT * FROM processing_runs ORDER BY completed_at DESC LIMIT 1').fetchone()
        if not latest:return dict(latest=None,examples=[])
        excluded = []
        if attach_index(db, settings().library_database):
            excluded = [dict(r) for r in db.execute("""
                SELECT p.run_id,p.asset_id,p.page,d.model,d.category FROM cleaned_pages p
                JOIN downloaded_pdfs d USING(run_id,asset_id)
                WHERE p.rowid NOT IN (SELECT page_id FROM sparse.indexed_pages)
                ORDER BY d.category,d.model,p.run_id,p.asset_id,p.page
            """)]
        rows=db.execute("""SELECT c.run_id,c.asset_id,c.page,c.flags_json,substr(c.text,1,200) AS snippet,
            d.model,d.category FROM cleaned_pages c JOIN assets a USING(run_id,asset_id)
            JOIN devices d ON a.run_id=d.run_id AND a.device_id=d.device_id
            WHERE c.flags_json!='[]' ORDER BY c.run_id,c.asset_id,c.page""").fetchall()
    examples=[];seen=set()
    for flag in ['split_degree_review','degree_layout_checked','empty_or_image_page','sparse_text_page','possible_fused_words','fragmented_short_lines','numeric_layout_review','replacement_character','extraction_error']:
        added=0
        for row in rows:
            key=(row['run_id'],row['asset_id'],row['page'])
            if key not in seen and flag in json.loads(row['flags_json']):
                item=dict(row);item['quality_flags']=json.loads(item.pop('flags_json'))
                examples.append(item);seen.add(key);added+=1
                if added>=3:break
    item=dict(latest);item['summary']=json.loads(item.pop('summary_json'));item['rules']=json.loads(item.pop('rules_json'))
    return dict(latest=item,examples=examples,excluded_pages=excluded)


@router.get('/processing/quality.csv')
def quality_csv():
    with database() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cleaned_pages'").fetchone():
            raise HTTPException(409,'尚无清洗核验清单')
        rows=db.execute("""SELECT c.run_id,c.asset_id,d.model,d.category,c.page,c.flags_json FROM cleaned_pages c
            JOIN assets a USING(run_id,asset_id) JOIN devices d ON a.run_id=d.run_id AND a.device_id=d.device_id
            WHERE c.flags_json!='[]' ORDER BY c.run_id,c.asset_id,c.page""").fetchall()
    stream=io.StringIO();writer=csv.writer(stream)
    writer.writerow(['source_run_id','asset_id','model','category','page','quality_flags'])
    for row in rows:
        values=list(row);values[-1]=';'.join(json.loads(values[-1]))
        writer.writerow(["'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v for v in values])
    return Response('\ufeff'+stream.getvalue(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="quality-review.csv"'})
