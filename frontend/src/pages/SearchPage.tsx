import {useState} from 'react';
import {ArrowUp, ArrowUpRight, Download, FileText, LoaderCircle, Search, ShieldCheck, SlidersHorizontal, Sparkles} from 'lucide-react';
import {
  request, deepSeekHeaders, downloadRecord, displayModel, kinds, qualityNames,
  type DeepSeekSession, type Connections, type SearchResult, type Document,
  type Summary, type Evidence, type SearchFacet,
} from '../api';

type Props = {
  deepSeekSession:DeepSeekSession; summary:Summary; connections:Connections|null;
  onSelect:(d:Document)=>void; onSettings:()=>void;
};
const emptyFilters = {category:'', brand:'', model:'', kind:'', protocol:''};
const protocols = ['ONVIF','RTSP','OSDP','Wiegand','SIP','PoE'];
const approaches = {hybrid:'混合检索', cleaned:'清洗文本关键词', raw:'原始文本关键词'};

function EvidenceCard({entry, open}:{entry:Evidence; open:(e:Evidence)=>void}) {
  const flags = entry.quality_flags?.map(f=>qualityNames[f]||f).join('、');
  return <article className="panel evidence-card">
    <div className="evidence-top">
      <span className="citation">{entry.citation}</span>
      <strong>{displayModel(entry.model)}</strong>
      <span className="tag">第 {entry.page} 页</span>
      {flags && <span className="status amber" title={flags}>需核验</span>}
    </div>
    {entry.quality_flags?.includes('degree_layout_checked') && <p className="small muted">已按 PDF 版面合并度数断行，请核对原件。</p>}
    <p className="evidence-text">{entry.content}</p>
    <details className="source-trace">
      <summary>查看来源与定位信息</summary>
      <p>{entry.title} · {entry.run_id} / {entry.asset_id}</p>
      <p>{entry.processing_run_id || '原始提取文本'} · 页内字符 [{entry.start}, {entry.end})</p>
      <p>页文本 SHA-256 · <code>{entry.page_sha256}</code></p>
      {entry.cosine!==undefined && <p>TF-IDF 余弦相似度 {entry.cosine.toFixed(4)}，用于排序，不代表回答正确率。</p>}
      {flags && <p>核验标记 · {flags}</p>}
      {entry.source_page && <a className="text-button" href={entry.source_page} target="_blank" rel="noreferrer">官方来源 <ArrowUpRight size={13}/></a>}
    </details>
    <div className="evidence-footer">
      <span>{entry.brand} · {entry.category} · {kinds[entry.kind]||entry.kind}</span>
      <button className="text-button" onClick={()=>open(entry)}>查看 PDF 原件 <ArrowUpRight size={14}/></button>
    </div>
  </article>;
}

function Results({result, submitted, open}:{result:SearchResult; submitted:string; open:(e:Evidence)=>void}) {
  const gen=result.generation;
  const hints=Object.entries(result.retrieval.translations||{});
  const models=result.retrieval.model_terms||[];
  return <>
    <div className="result-heading">
      <div><span className="eyebrow">SEARCH RESULTS</span><h2>{submitted}</h2></div>
      <button className="text-button" onClick={()=>downloadRecord(submitted,result)}><Download size={14}/>导出本次记录</button>
    </div>
    <div className="search-recap" role="status">
      <strong>{result.evidence.length} 条证据</strong> · 筛选范围 {result.indexed_documents} 份资料 / {result.indexed_pages.toLocaleString()} 页
      {models.length>0 && <p>识别型号 · {models.join('、').toUpperCase()}</p>}
      {hints.length>0 && <p>检索词 · {hints.map(([cn,en])=>cn+' → '+en).join('　')}</p>}
    </div>
    {result.answer && <section className="panel answer-card">
      <div className="composer-title"><Sparkles size={18}/><h3>依据检索结果生成</h3></div>
      <p className="answer-content">{result.answer.split(/(\[S\d+\])/g).map((part,i)=>{
        const item=/^\[S\d+\]$/.test(part)&&result.evidence.find(e=>e.citation===part.slice(1,-1));
        return item?<button key={i} className="inline-cite" onClick={()=>open(item)} title={'查看 PDF 第 '+item.page+' 页'}>{part}</button>:part;
      })}</p>
      <span className="small muted">点击引用编号打开原件。引用编号校验无法保证参数或结论正确。</span>
    </section>}
    {gen && <div className="panel generation-meta"><strong>{gen.model}</strong>
      <span>{gen.status==='completed'?'已生成':gen.status==='no_evidence'||gen.status==='insufficient_evidence'?'证据不足，未调用':'生成未完成'}</span>
      <span>{gen.duration_ms} ms</span>{gen.usage.total_tokens!==undefined && <span>{gen.usage.total_tokens} tokens</span>}
      <code>调用编号：{gen.request_id}</code>
    </div>}
    {result.warnings.map(w=><div className="error" key={w}>{w}</div>)}
    {!result.evidence.length?<div className="panel empty">
      <FileText size={28}/><h3>当前范围内没有找到证据</h3>
      <p>试试减少筛选条件、核对完整型号或改用原文关键词。没有命中不代表设备不支持该功能。</p>
    </div>:result.evidence.map(e=><EvidenceCard key={e.citation} entry={e} open={open}/>)}
  </>;
}

export default function SearchPage({summary,connections,onSelect,onSettings,deepSeekSession}:Props) {
  const index=summary.search_index;
  const [approach,setApproach]=useState<keyof typeof approaches>(index?'hybrid':summary.clean_documents?'cleaned':'raw');
  const [question,setQuestion]=useState('');
  const [filters,setFilters]=useState(emptyFilters);
  const [generate,setGenerate]=useState(false);
  const [result,setResult]=useState<SearchResult|null>(null);
  const [loading,setLoading]=useState(false);
  const [error,setError]=useState('');
  const [submitted,setSubmitted]=useState('');
  const hybrid=approach==='hybrid';
  const canGenerate=deepSeekSession.ready||connections?.chat_configured;
  const count=Object.values(filters).filter(Boolean).length;
  const scope=hybrid&&index?index.pages:approach==='raw'?summary.extracted_pages:summary.clean_pages;

  function updateFilters(next:typeof filters) {
    setFilters(next);
    setResult(null);
    setError('');
  }
  function facet(field:keyof SearchFacet,label:string) {
    const rows=summary.search_facets.filter(row=>
      (field==='category'||!filters.category||row.category===filters.category)&&
      (field==='category'||field==='brand'||!filters.brand||row.brand===filters.brand)&&
      (field!=='kind'||!filters.model||row.model===filters.model));
    const options=[...new Set(rows.map(row=>row[field]).filter(Boolean))].sort();
    return <label>{label}<select value={filters[field]} disabled={loading} onChange={e=>{
      const next={...filters,[field]:e.target.value};
      if(field==='category') next.brand='';
      if(field==='category'||field==='brand') next.model='';
      if(field!=='kind') next.kind='';
      updateFilters(next);
    }}>
      <option value="">全部{label}</option>
      {options.map(v=><option value={v} key={v}>{field==='model'?(v.startsWith('family-')?'系列资料 · '+v.slice(7):displayModel(v)):field==='kind'?kinds[v]||v:v}</option>)}
    </select></label>;
  }
  async function submit(value=question) {
    if(!value.trim()||loading)return;
    setQuestion(value);setSubmitted(value);setLoading(true);setError('');setResult(null);
    const session=generate&&deepSeekSession.ready;
    try {
      setResult(await request<SearchResult>(session?'/ask':'/search',{
        method:'POST',headers:session?deepSeekHeaders():{},
        body:JSON.stringify({
          question:value.trim(), category:filters.category, brand:filters.brand, kind:filters.kind,
          device_model:filters.model, protocol:filters.protocol, generate,
          mode:hybrid?'hybrid':'keyword', text_source:approach==='raw'?'raw':'cleaned',
          ...(session?{model:deepSeekSession.model}:{}),
        }),
      }));
    } catch(e) {setError((e as Error).message);}
    finally {setLoading(false);}
  }
  async function open(entry:Evidence) {
    try {
      const doc=await request<Document>('/documents/'+entry.run_id+'/'+entry.asset_id);
      onSelect({...doc,initial_page:entry.page});
    } catch(e) {setError((e as Error).message);}
  }
  return <>
    <div className="page-heading"><div><div className="eyebrow">EVIDENCE-FIRST SEARCH</div>
      <h1>检索与问答</h1><p>用型号和参数查找依据，打开原始 PDF 核对每一条引用。</p>
    </div><span className="mode-pill"><span className="tiny-dot"/>{approaches[approach]}</span></div>
    <div className="search-layout">
      <section className="search-workspace">
        <form className="panel search-composer" onSubmit={e=>{e.preventDefault();void submit();}}>
          <div className="composer-title"><Search size={19}/><h2>你想了解哪款设备？</h2></div>
          <textarea id="question-input" aria-label="输入检索问题或关键词" disabled={loading}
            placeholder={hybrid?'例如，A1601 支持哪些读卡协议？':'输入型号、协议或原文关键词，例如 PoE、ONVIF…'}
            value={question} maxLength={1000} onChange={e=>setQuestion(e.target.value)}
            onKeyDown={e=>{if((e.metaKey||e.ctrlKey)&&e.key==='Enter')void submit();}}/>
          <div className="composer-controls">
            <select aria-label="检索方式" value={approach} disabled={loading} onChange={e=>{
              setApproach(e.target.value as keyof typeof approaches);setResult(null);setError('');
            }}>
              <option value="hybrid" disabled={!index}>混合检索</option>
              <option value="cleaned" disabled={!summary.clean_documents}>清洗文本关键词</option>
              <option value="raw">原始文本关键词</option>
            </select>
            <label className="toggle-label"><input type="checkbox" checked={generate} disabled={loading||!canGenerate}
              onChange={e=>setGenerate(e.target.checked)}/><Sparkles size={14}/>生成回答</label>
            {!canGenerate && <button className="text-button" type="button" onClick={onSettings}>配置 Key</button>}
            <button className="send-button" aria-label="开始检索" disabled={!question.trim()||loading}>
              {loading?<LoaderCircle size={19} className="spin"/>:<ArrowUp size={21}/>}
            </button>
          </div>
          {generate && <p className="generation-hint">本次将问题和证据发送给 {deepSeekSession.ready?'DeepSeek':connections?.chat_model}，使用当前密钥的额度。</p>}
          <details className="search-filters" open>
            <summary><SlidersHorizontal size={14}/>限定资料范围{count?' · 已选 '+count+' 项':''}</summary>
            <div className="facet-grid">
              {facet('category','类别')}{facet('brand','品牌')}{facet('model','型号')}{facet('kind','资料类型')}
              <label>页内提及<select value={filters.protocol} disabled={loading}
                onChange={e=>updateFilters({...filters,protocol:e.target.value})}>
                <option value="">不限协议或供电</option>{protocols.map(v=><option key={v}>{v}</option>)}
              </select></label>
              <button type="button" className="text-button" disabled={!count||loading} onClick={()=>updateFilters(emptyFilters)}>重置筛选</button>
            </div>
          </details>
        </form>
        {error && <div className="error" role="alert">{error}</div>}
        {!result&&!loading && <div className="search-welcome">
          <div className="welcome-icon"><Search size={30} strokeWidth={1.4}/></div>
          <h2>{hybrid?'用中文查英文参数':'从设备原文开始查找'}</h2>
          <p>{hybrid?'支持常用安保术语。选定具体型号可以区分同系列的不同版本。':'试试一个明确的型号、协议或供电关键词。'}</p>
          <div className="suggestions">
            {(hybrid?['A1601 读卡协议','M2025-LE 视场角','A1210 供电','ONVIF']:['PoE','ONVIF','A1210','RTSP']).map(q=>
              <button key={q} onClick={()=>generate?setQuestion(q):void submit(q)}>{q}<ArrowUpRight size={13}/></button>)}
          </div>
        </div>}
        {loading && <div className="panel loading" role="status"><LoaderCircle size={20} className="spin"/>正在检索资料{generate?'并生成回答':''}…</div>}
        {result && <Results result={result} submitted={submitted} open={open}/>}
      </section>
      <aside className="panel search-scope"><div className="scope-icon"><ShieldCheck size={22}/></div>
        <h3>{approaches[approach]}</h3>
        <div className="scope-number">{scope.toLocaleString()}<span>全库可检索页数</span></div>
        {hybrid&&index?<p>来自 {index.documents} 份资料。清洗文本按页建立 TF-IDF 稀疏向量，结合设备目录和中英文术语排序。</p>:
          <p>在{approach==='raw'?'原始提取':'已清洗'}文本中查找关键词，优先显示型号匹配的资料。</p>}
        <div className="line"/>
        <ul><li>原文内容仍待人工核验</li><li>页内提及不代表实际支持</li><li>共同协议不能证明兼容</li></ul>
        <div className="connection-tip"><strong>{canGenerate?deepSeekSession.ready?deepSeekSession.model:connections?.chat_model:'仅查证据无需 Key'}</strong>
          <p>{canGenerate?'勾选“生成回答”后，会显示引用和调用记录。':'可在连接设置中使用自己的 DeepSeek Key 生成带引用的回答。'}</p>
          <button className="text-button" onClick={onSettings}>连接设置 <ArrowUpRight size={14}/></button>
        </div>
      </aside>
    </div>
  </>;
}
