"""生成 README 的中英文 SVG 流程图；仅使用 Python 标准库。"""
from pathlib import Path
from html import escape

OUT=Path(__file__).resolve().parent
BLUE='#3659d9'; INK='#17243d'; MUTED='#576881'; AMBER='#a76315'


def start(w,h):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img">',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#7386ac"/></marker></defs>',
        '<style>text{font-family:"Noto Sans CJK SC","PingFang SC","Microsoft YaHei",Arial,sans-serif} .title{font-weight:700;fill:#17243d} .body{fill:#576881}</style>',
        f'<rect width="{w}" height="{h}" rx="24" fill="#f5f7fc"/>']


def text(a,x,y,value,size=22,color=MUTED,bold=False):
    a.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{700 if bold else 400}">{escape(value)}</text>')


def box(a,x,y,w,h,title,lines,color=BLUE,planned=False):
    dash = 'stroke-dasharray="8 6"' if planned else ''
    a.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="{ "#fff8eb" if planned else "#fff"}" stroke="{ "#d8ad6d" if planned else "#d9e2f2"}" stroke-width="2" {dash}/>')
    a.append(f'<rect x="{x+20}" y="{y+23}" width="5" height="25" rx="2" fill="{color}"/>')
    text(a,x+38,y+44,title,23,color,True)
    for i,line in enumerate(lines):text(a,x+22,y+79+i*29,line,19)


def arrow(a,points,dashed=False):
    dash = 'stroke-dasharray="7 6"' if dashed else ''
    a.append(f'<path d="{points}" fill="none" stroke="#7386ac" stroke-width="3" marker-end="url(#arrow)" {dash}/>')


def save(name,a):
    (OUT/name).write_text('\n'.join([*a,'</svg>']), encoding='utf-8')


def architecture(en=False):
    a=start(1440,1030)
    text(a,44,57,'SENTINEL  /  FUNCTIONS & ARCHITECTURE' if en else 'SENTINEL  /  功能与技术架构',32,INK,True)
    text(a,44,91,'Official device documents → traceable evidence → cited answers' if en else '从官方设备文档，到可追溯证据，再到带引用的回答',21)
    data=[('Browse documents',['Category / brand / model','PDF preview & page navigation']),('Find evidence',['Raw or cleaned page text','Model-aware keyword ranking']),('Ask DeepSeek',['Bring your own API key','Citations & error handling']),('Trace & export',['Sources / hashes / page offsets','Catalog & Q&A record export'])] if en else [
        ('资料浏览',['按类别、品牌、型号筛选','PDF 预览与页码定位']),('证据检索',['查询原始文本或清洗文本','完整型号优先的关键词排序']),('DeepSeek 问答',['使用自己的会话 API Key','引用校验与失败提示']),('追溯与导出',['来源、哈希、页码与偏移','资料清单与问答记录导出'])]
    for i,(title,lines) in enumerate(data):box(a,44+i*350,123,326,135,title,lines)
    text(a,44,303,'01  ONLINE APPLICATION' if en else '01  在线应用如何协作',22,INK,True)
    box(a,44,334,380,182,'frontend/', ['React + TypeScript + Vite','PDF.js  ·  browser-side PDF rendering' if en else 'PDF.js  ·  浏览器内渲染原件','Session key stays in page memory' if en else '会话 Key 仅留在当前页面内存'])
    box(a,494,334,386,182,'backend/', ['Python + FastAPI + Uvicorn','Search / ask / PDF / export APIs' if en else '检索 / 问答 / 原件 / 导出 API','httpx  ·  official API requests' if en else 'httpx  ·  请求官方 API'])
    box(a,954,334,442,123,'SQLite  ·  CURRENT' if en else 'SQLite  ·  当前数据底座', ['Catalog + raw/cleaned page text' if en else '资料目录 + 原始 / 清洗页文本','Verified snapshot restored at build' if en else '构建时恢复可校验的只读快照'])
    box(a,954,487,442,123,'DeepSeek  ·  OFFICIAL API' if en else 'DeepSeek  ·  官方 API', ['Question + retrieved evidence + user key' if en else '问题 + 检索证据 + 用户自己的 Key','Validated citations → answer + trace ID' if en else '校验引用 → 回答 + 调用编号'])
    arrow(a,'M 424 410 L 494 410');arrow(a,'M 880 384 L 954 384');arrow(a,'M 880 474 L 920 474 L 920 548 L 954 548')
    text(a,442,389,'HTTP',15,BLUE)
    text(a,44,576,'Source folders stay separate; the Render demo uses one same-origin container.' if en else '源码、离线管线和数据库分目录管理；Render 演示使用一个同域容器。',20)
    text(a,44,655,'02  REPOSITORY & DELIVERY' if en else '02  仓库如何组织和交付',22,INK,True)
    box(a,44,686,420,144,'pipelines/ + data/', ['Collection → extraction → cleaning' if en else '采集 → 提取 → 保守清洗','pypdf / versioned rules / SHA-256'])
    box(a,510,686,420,144,'GitHub → Docker → Render', ['Node build + Python API image' if en else 'Node 构建前端 + Python API 镜像','Read-only demo + health checks' if en else '只读展示 + 健康检查'])
    box(a,976,686,420,144,'PostgreSQL + pgvector', ['Relational + vector prototype' if en else '关系表 + 向量检索原型','Production integration pending' if en else '正式入库与联合检索待完成'],AMBER,True)
    arrow(a,'M 464 760 L 510 760')
    a.append('<rect x="44" y="870" width="1352" height="113" rx="16" fill="#eaf0ff"/>')
    text(a,66,909,'IMPLEMENTED  ·  browse / keyword search / session-key DeepSeek / traceability' if en else '已实现  ·  资料浏览 / 关键词检索 / 会话 Key 问答 / 来源追溯',21,BLUE,True)
    text(a,66,948,'DASHED = IN DEVELOPMENT  ·  formal review / production chunk index / vector + relational retrieval' if en else '虚线 = 开发中  ·  正式人工核验 / 候选片段发布 / 向量与关系联合检索',20,AMBER)
    save('architecture-en.svg' if en else 'architecture-zh.svg',a)


def pipeline(en=False):
    a=start(1440,1070)
    text(a,44,57,'HOW DOCUMENTS BECOME ANSWERS' if en else '资料是怎样变成答案的',32,INK,True)
    text(a,44,91,'Versioned inputs, lossless candidates, separate evaluation and a guarded answer path' if en else '输入有版本，候选可回溯，评测独立运行，回答受证据约束',21)
    text(a,44,143,'01  OFFLINE DATA PIPELINE' if en else '01  离线构建资料库',22,INK,True)
    row=[('Official sources',['AXIS / OPTEX documents','Source URL + acquisition record']),('Preserve originals',['data/raw/pdfs/','Deduplicate with SHA-256']),('Extract & clean',['pypdf → page-level JSONL','Conservative rules + line maps']),('Build catalog',['database/sqlite/','110 PDFs · 1,888 pages'])] if en else [
        ('官方资料',['AXIS / OPTEX 设备文档','登记来源网址与采集记录']),('原件归档',['data/raw/pdfs/','SHA-256 去重与完整性检查']),('提取与清洗',['pypdf → 逐页 JSONL','保守规则 + 清洗前后行级映射']),('资料目录入库',['database/sqlite/','110 份 PDF · 1,888 页'])]
    for i,(title,lines) in enumerate(row):
        box(a,44+i*350,171,326,139,title,lines)
        if i<3:arrow(a,f'M {370+i*350} 240 L {394+i*350} 240')
    text(a,44,359,'02  DEVELOPMENT PILOT  ·  SEPARATE FROM THE LIVE INDEX' if en else '02  开发试验：独立于线上索引',22,INK,True)
    box(a,44,390,420,162,'Candidate chunking' if en else '候选切分', ['12 documents · 39 pages · 40 chunks' if en else '12 份资料 · 39 页 · 40 个候选','Page + offsets + hashes preserved' if en else '保留来源页码、字符偏移与哈希','Complex layouts kept for review' if en else '复杂表格和碎行保留整页待核验'])
    box(a,510,390,420,162,'Evaluation & inspection' if en else '评测与原件抽查', ['50 draft cases; 36 with evidence' if en else '50 道题草案，36 道带原文证据','Page Hit@5: 31/36; span hit: 29/36' if en else '页命中 31/36；证据覆盖 29/36','Provisional; human sign-off pending' if en else '开发基线；正式人工签核待完成'])
    box(a,976,390,420,162,'Review → production indexing' if en else '审核 → 正式入库', ['Recover layout & verify facts' if en else '恢复布局，核对参数与适用条件','Embeddings + PostgreSQL / pgvector' if en else '向量化 + PostgreSQL / pgvector','Combined retrieval: not live yet' if en else '向量与关系联合检索尚未上线'],AMBER,True)
    arrow(a,'M 464 470 L 510 470');arrow(a,'M 930 470 L 976 470',True)
    text(a,44,607,'03  CURRENT ONLINE Q&A PATH' if en else '03  当前在线问答路径',22,INK,True)
    stages=[('Question + user key',['Keep model and version explicit']),('Keyword retrieval',['Return source pages & snippets']),('Evidence gate',['No evidence → skip model call']),('DeepSeek answer',['Validate citations; export trace'])] if en else [
        ('问题 + 用户 Key',['保留型号、版本和问题条件']),('关键词召回',['返回文档、页码与证据片段']),('证据与调用检查',['没有证据 → 跳过模型调用']),('DeepSeek 生成',['引用校验，返回可导出记录'])]
    for i,(title,lines) in enumerate(stages):
        box(a,44+i*350,638,326,124,title,lines)
        if i<3:arrow(a,f'M {370+i*350} 702 L {394+i*350} 702')
    a.append('<rect x="44" y="809" width="1352" height="211" rx="16" fill="#eaf0ff"/>')
    text(a,66,849,'TRACEABILITY CONTRACT' if en else '每一步如何回到来源',23,BLUE,True)
    for i,line in enumerate((['Source URL + original PDF hash','Cleaning version + page-text hash → chunk page + character offsets','Question reference → retrieved evidence → citation IDs + request ID + export record','Candidate chunks stay unreviewed; a returned candidate does not prove an answer.'] if en else [
        '来源网址 + PDF 原件哈希','清洗规则版本 + 页文本哈希 → 片段页码 + 原文字符偏移','评测题引用 → 召回证据 → 回答引用编号 + 调用编号 + 导出记录','候选片段仍待审核；检索到资料不等于有足够证据回答。'])):
        text(a,66,889+i*31,line,20)
    save('pipeline-en.svg' if en else 'pipeline-zh.svg',a)


if __name__=='__main__':
    for en in (False,True):architecture(en);pipeline(en)
