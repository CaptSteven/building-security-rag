"""建立十二份资料、候选片段和五十题评测包；与线上索引隔离。"""
import argparse
import csv
import hashlib
import html
import json
import os
import re
import shutil
import sqlite3
import time
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from pipelines.jsonl import read_jsonl
from pipelines.chunking.rules import split_page,digest,VERSION,CONFIG

ROOT=Path(__file__).resolve().parents[2]
SEED=ROOT/'data/metadata/evaluation/pilot-v1-seed.json'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
def jsonl(path,rows):path.write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows))


def locate(text,quote):
    # 只在匹配证据时忽略空白；偏移仍回指未经改写的清洗文本。
    positions=[i for i,c in enumerate(text) if not c.isspace()]
    compact=''.join(text[i] for i in positions);needle=''.join(quote.split())
    if not needle:raise ValueError('empty quote')
    at=compact.find(needle)
    if at<0:raise ValueError('quote not found: '+quote)
    return positions[at],positions[at+len(needle)-1]+1


def build(run_id):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',run_id):raise ValueError('invalid run id')
    paths={key:ROOT/parent/run_id for key,parent in [('metadata','data/metadata/evaluation'),('chunks','data/processed/chunks'),('report','reports/evaluation'),('logs','logs/evaluation'),('database','database/sqlite')]}
    for p in paths.values():p.mkdir(parents=True,exist_ok=False)
    seed=json.loads(SEED.read_text());docs=[];pages=[];chunks=[];cases=[]
    catalog=json.loads((ROOT/'reports/library/catalog.json').read_text())
    db=sqlite3.connect(paths['database']/'pilot.sqlite3');db.executescript((ROOT/'database/sqlite/pilot_schema.sql').read_text())
    for selection in seed['documents']:
        run,asset=selection['source_run_id'],selection['asset_id']
        source=json.loads((ROOT/'data/metadata/runs'/run/'manifest.json').read_text())
        a=next(a for a in source['assets'] if a['asset_id']==asset)
        c=next(c for c in catalog if c['run_id']==run and c['asset_id']==asset)
        if sha(ROOT/a['path'])!=a['sha256'] or sha(ROOT/a['cleaned_path'])!=a['cleaned_sha256']:raise ValueError('input hash mismatch')
        rows=list(read_jsonl(ROOT/a['cleaned_path']))
        if len(rows)!=a['page_count']:raise ValueError('page count mismatch')
        doc={**c,'source_run_id':run,'split':selection['split'],'group':selection['group'],
             'cleaned_path':a['cleaned_path'],'cleaned_sha256':a['cleaned_sha256'],
             'cleaned_map_path':a['cleaned_map_path'],'cleaned_map_sha256':a['cleaned_map_sha256'],
             'review_status':'unreviewed','formal_human_approval':False}
        if sha(ROOT/doc['cleaned_map_path'])!=doc['cleaned_map_sha256']:raise ValueError('map hash mismatch')
        docs.append(doc);db.execute('INSERT INTO documents VALUES(?,?,?)',(run,asset,json.dumps(doc,ensure_ascii=False)))
        for row in rows:
            text=row['text'];p=row['page']
            if row['raw_sha256']!=a['sha256'] or digest(text)!=row['text_sha256']:raise ValueError('page hash mismatch')
            page={'source_run_id':run,'asset_id':asset,'page':p,'text':text,'text_sha256':digest(text),'quality_flags':row['quality_flags']}
            pages.append(page);db.execute('INSERT INTO pages VALUES(?,?,?,?,?)',(run,asset,p,text,digest(text)))
            parts=split_page(text)
            if ''.join(part['text'] for part in parts)!=text:raise ValueError('chunk content loss')
            for part in parts:
                identity=f"{a['sha256']}:{digest(text)}:{p}:{part['start']}:{part['end']}:{VERSION}"
                chunk={**part,'chunk_id':digest(identity),'source_run_id':run,'asset_id':asset,'page':p,
                       'raw_pdf_sha256':a['sha256'],'cleaned_page_sha256':digest(text),'content_sha256':digest(part['text']),
                       'rules_version':VERSION,'review_status':'unreviewed','quality_flags':row['quality_flags']}
                chunks.append(chunk)
                db.execute('INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?,?,?,?)',(chunk['chunk_id'],run,asset,p,part['start'],part['end'],part['text'],chunk['content_sha256'],part['kind'],json.dumps(part['flags']),'unreviewed'))
    for number,case in enumerate(seed['cases'],1):
        doc=next(d for d in docs if d['asset_id']==case['asset_id'])
        references=[]
        if case['kind']=='supported':
            page=next(p for p in pages if p['asset_id']==case['asset_id'] and p['page']==case['page'])
            start,end=locate(page['text'],case['quote'])
            references=[{'source_run_id':doc['source_run_id'],'asset_id':doc['asset_id'],'page':case['page'],
                'start':start,'end':end,'quote':page['text'][start:end],'raw_pdf_sha256':doc['sha256'],
                'cleaned_page_sha256':page['text_sha256'],'source_page':doc['source_page'],
                'chunk_ids':[c['chunk_id'] for c in chunks if c['asset_id']==doc['asset_id'] and c['page']==case['page'] and c['start']<=start and c['end']>=end]}]
        cases.append({**case,'id':f'Q{number:03}','category':doc['category'],'split':doc['split'],'group':doc['group'],
            'annotation_status':'agent_draft_pending_human','references':references,
            'negative_scope':'expect insufficiency from selected document; not a claim about the entire market' if case['kind']!='supported' else None})
    if len(docs)!=12 or len(cases)!=50 or any(n!=3 for n in Counter(d['category'] for d in docs).values()):
        raise ValueError('unbalanced pilot')
    groups={}
    for doc in docs:
        if doc['group'] in groups and groups[doc['group']]!=doc['split']:raise ValueError('variant group split leakage')
        groups[doc['group']]=doc['split']
    if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or db.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('database invalid')
    db.commit();db.close()
    jsonl(paths['metadata']/'pages.jsonl',pages);jsonl(paths['metadata']/'cases.jsonl',cases)
    jsonl(paths['chunks']/'candidates.jsonl',chunks)
    write(paths['metadata']/'documents.json',docs);write(paths['metadata']/'rules.json',{'version':VERSION,**CONFIG})
    shutil.copyfile(SEED,paths['metadata']/'seed.json')
    code_hashes={}
    for name in ['pipelines/evaluation/pilot.py','pipelines/chunking/rules.py','database/sqlite/pilot_schema.sql','backend/src/security_rag/library.py','uv.lock']:
        dest=paths['logs']/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dest);code_hashes[name]=sha(ROOT/name)
    manifest={'run_id':run_id,'created_at':datetime.now(timezone.utc).isoformat(),'documents':len(docs),'pages':len(pages),'candidate_chunks':len(chunks),'cases':len(cases),
        'by_category':dict(Counter(d['category'] for d in docs)),'case_types':dict(Counter(c['kind'] for c in cases)),
        'case_splits':dict(Counter(c['split'] for c in cases)),'formal_human_approved_documents':0,'formal_index_published':False,
        'oversize_candidates':sum(any(f.startswith('oversize') for f in c['flags']) for c in chunks),'layout_review_candidates':sum('layout_review_required' in c['flags'] for c in chunks),'code_sha256':code_hashes,
        'files':{str(p.relative_to(ROOT)):sha(p) for key in ('metadata','chunks','database') for p in paths[key].iterdir() if p.is_file()}}
    write(paths['metadata']/'manifest.json',manifest)
    packet=['<!doctype html><meta charset="utf-8"><title>样本证据核验包</title><style>body{font:16px sans-serif;max-width:1100px;margin:40px auto;line-height:1.7}section{border-top:1px solid #ccc;padding:20px}pre{white-space:pre-wrap;background:#eee;padding:12px}a{color:#2457c5}</style><h1>十二份样本与五十题草案</h1><p>所有人工签核待完成；片段为候选，不进入线上正式索引。题目评测仅作开发诊断。</p>']
    for d in docs:
        link=os.path.relpath(ROOT/d['path'],paths['report'])
        packet.append(f'<section><h2>{html.escape(d["model"])}</h2><p>{d["category"]} · {d["asset_id"]} · {d["page_count"]}页 · {d["split"]} · unreviewed</p><a href="{html.escape(link)}">打开 PDF 原件</a> · <a href="{html.escape(d["source_page"])}">官方来源</a>')
        for c in [c for c in cases if c['asset_id']==d['asset_id']]:
            packet.append(f'<h3>{c["id"]} {html.escape(c["question"])}</h3><p>预期：{html.escape(c["expected_answer"])}</p>')
            for ref in c['references']:packet.append(f'<p>第{ref["page"]}页，字符[{ref["start"]},{ref["end"]})</p><pre>{html.escape(ref["quote"])}</pre>')
        packet.append('</section>')
    (paths['report']/'review.html').write_text('\n'.join(packet))
    baseline(run_id)
    return manifest


def baseline(run_id):
    from security_rag.library import SearchBody,search
    meta=ROOT/'data/metadata/evaluation'/run_id;out=ROOT/'reports/evaluation'/run_id
    manifest=json.loads((meta/'manifest.json').read_text())
    for file,expected in manifest['files'].items():
        if sha(ROOT/file)!=expected:raise ValueError('pilot inputs changed')
    if (out/'baseline-summary.json').exists():raise ValueError('已有基线报告；重新实验请创建新批次')
    cases=list(read_jsonl(meta/'cases.jsonl'));rows=[]
    for case in cases:
        started=time.perf_counter();result=search(SearchBody(question=case['question'],text_source='cleaned',top_k=5))
        matches=[];span_matches=[]
        for rank,e in enumerate(result['evidence'],1):
            for ref in case['references']:
                if (e['run_id'],e['asset_id'],e['page'])==(ref['source_run_id'],ref['asset_id'],ref['page']):
                    matches.append(rank)
                    if ''.join(ref['quote'].split()) in ''.join(e['content'].split()):span_matches.append(rank)
        rows.append({'id':case['id'],'kind':case['kind'],'split':case['split'],'category':case['category'],
            'page_hit_at_5':bool(matches) if case['references'] else None,'evidence_span_hit_at_5':bool(span_matches) if case['references'] else None,
            'reciprocal_rank_at_5':1/min(matches) if matches else 0,'latency_ms':round((time.perf_counter()-started)*1000,2),
            'retrieved':[{'source_run_id':e['run_id'],'asset_id':e['asset_id'],'page':e['page'],'sha256':e['sha256']} for e in result['evidence']]})
    positive=[r for r in rows if r['kind']=='supported'];negative=[r for r in rows if r['kind']!='supported']
    summary={'run_id':run_id,'corpus_scope':'current full library; 110 PDFs, not restricted to the 12-document sample',
        'annotation_status':'provisional agent draft; human sign-off pending','supported_cases':len(positive),
        'page_hit_at_5':sum(r['page_hit_at_5'] for r in positive)/len(positive),
        'evidence_span_hit_at_5':sum(r['evidence_span_hit_at_5'] for r in positive)/len(positive),
        'mrr_at_5':sum(r['reciprocal_rank_at_5'] for r in positive)/len(positive),
        'negative_cases_with_candidates':sum(bool(r['retrieved']) for r in negative),'negative_cases':len(negative),
        'abstention_accuracy':None,'answer_accuracy':None,'model_api_called':False,
        'negative_note':'retrieval candidates do not demonstrate an answer; refusal is not evaluated without a generator and reviewed evidence',
        'library_sha256':sha(ROOT/'database/sqlite/library.sqlite3'),'cases_sha256':sha(meta/'cases.jsonl'),
        'retriever_code_sha256':sha(ROOT/'backend/src/security_rag/library.py'),
        'by_split':{split:{'cases':len(a:=[r for r in positive if r['split']==split]),'page_hits':sum(r['page_hit_at_5'] for r in a),'span_hits':sum(r['evidence_span_hit_at_5'] for r in a)} for split in ('dev','heldout')}}
    jsonl(out/'baseline.jsonl',rows);write(out/'baseline-summary.json',summary)
    with (out/'review-checklist.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['case_id','question','kind','expected_answer','source_asset','page','reviewer','decision','notes'])
        for c in cases:w.writerow([c['id'],c['question'],c['kind'],c['expected_answer'],c['asset_id'],c.get('page',''),'','pending',''])
    (out/'README.md').write_text(f'''# 十二份资料开发闭环\n\n批次 `{run_id}`；50 题草案，人工签核待完成。\n\n[逐题核验包](review.html) · [核验清单](review-checklist.csv) · [基线明细](baseline.jsonl) · [统计](baseline-summary.json)\n\n36 道有引用的题目中，页级 Hit@5：{summary['page_hit_at_5']:.1%}，证据片段覆盖：{summary['evidence_span_hit_at_5']:.1%}。这是当前全库关键词检索的暂定开发结果，不是人工审核后的正式成绩。\n\n页命中不等于生成时收到答案证据。负例仅统计是否返回候选，未测拒答/回答准确率，未调用模型 API。dev/heldout 按型号家族分组；heldout 仅为预留题组，开发者已能查看，不声称为盲测。\n\n片段和试验 SQLite 与线上目录隔离，人工审核通过数仍为 0。未进行向量化或正式发布。复杂表格和碎行整页保留，可能超过长度软限制，需要后续布局恢复。\n''')
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['build','baseline']);parser.add_argument('--run-id',default='pilot_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));args=parser.parse_args()
    print(json.dumps(build(args.run_id) if args.command=='build' else baseline(args.run_id),ensure_ascii=False,indent=2))
