import {useEffect,useState} from 'react';
import {Check,FileStack,ArrowDown,Clock3,ExternalLink,TriangleAlert} from 'lucide-react';
import {displayModel,request,type Summary,type Document,type Processing} from '../api';
import QualityPanel from '../components/QualityPanel';
export default function Pipeline({summary,onSelect}:{summary:Summary;onSelect:(d:Document)=>void}){
 const [processing,setProcessing]=useState<Processing|null>(null);
 const [attention,setAttention]=useState<Document[]>([]);const [error,setError]=useState('');
 useEffect(()=>{const abort=new AbortController();Promise.all([request<{items:Document[]}>('/attention',{signal:abort.signal}),request<Processing>('/processing',{signal:abort.signal})]).then(([r,p])=>{setAttention(r.items);setProcessing(p);}).catch(e=>{if(e.name!=='AbortError')setError(e.message);});return()=>abort.abort();},[]);
 const index=summary.search_index;
 async function viewPage(item:NonNullable<Processing['excluded_pages']>[number]){
  try{
   const doc=await request<Document>('/documents/'+item.run_id+'/'+item.asset_id);
   onSelect({...doc,initial_page:item.page});
  }catch(e){setError((e as Error).message);}
 }
 const steps=[{title:'原始资料采集',count:summary.documents,description:'官方原件已下载，按 SHA-256 去重并保留来源与采集日志。',path:'data/raw/pdfs/',done:true},{title:'按页文本提取',count:summary.extracted_documents,description:`已有 ${summary.extracted_pages} 页提取文本，${summary.pending_documents} 份资料待提取。原始提取层独立保留。`,path:'data/interim/extracted/',done:summary.pending_documents===0},{title:'保守清洗 · 待人工核验',count:summary.clean_documents,description:`${summary.clean_pages} 页已格式规范化，${summary.quality_flagged_pages} 页有核验标记；人工核验通过 ${summary.reviewed_documents} 份。`,path:'data/processed/cleaned/',done:false},{title:'页级检索索引',count:index?.documents||0,description:index?`共 ${index.pages.toLocaleString()} 页生成 TF-IDF 稀疏向量，${summary.clean_pages-index.pages} 页缺少有效检索词。试验切分单独评测，人工核验进度独立统计。`:'清洗文本索引暂不可用，仍可使用关键词检索。',path:'database/sqlite/',done:!!index}];
 return <><div className="page-heading"><div><div className="eyebrow">DATA PIPELINE</div><h1>每一步处理，都留下记录。</h1><p>当前页面展示实际状态。提取、清洗与索引任务暂不在界面中执行。</p></div><span className="mode-pill"><Clock3 size={14}/>数据准备阶段</span></div><div className="pipeline-layout"><section className="panel pipeline-steps">{steps.map((s,i)=><div key={s.title} className="pipeline-row"><div className={'step-node '+(s.done?'complete':'')}>{s.done?<Check size={18}/>:String(i+1).padStart(2,'0')}</div><div className="pipeline-info"><div className="section-heading"><h2>{s.title}</h2><span className={'tag '+(s.done?'green-text':'')}>{s.done?(i===0?'已归档':i===3?'已构建':'已提取'):i===1?'部分完成':i===2&&summary.clean_documents?'自动完成 · 待核验':'待实施'}</span></div><p>{s.description}</p><div className="stage-metric"><strong>{s.count}</strong><span>/ {summary.documents} 份文档</span><code>{s.path}</code></div><div className="progress"><i style={{width:`${s.count/Math.max(1,summary.documents)*100}%`}}/></div></div>{i<steps.length-1?<ArrowDown className="stage-arrow" size={14}/>:null}</div>)}</section><aside className="panel run-panel"><FileStack size={24}/><h2>采集批次</h2><p>独立目录，保留当时的记录。</p>{summary.runs.map(run=><div className="run-item" key={run.run_id}><span className="tiny-dot"/><div><strong>{run.run_id.startsWith('bulk')?'官方 PDF 批量扩充':'四类设备初始样本'}</strong><code>{run.run_id}</code></div></div>)}<div className="line"/><h3>原件保护原则</h3><p>清洗和切分写入新的数据层，原始 PDF 不覆盖。历史日志也不会随目录调整而改写。</p></aside></div>
 {processing?.excluded_pages?.length ? <details className="panel index-exclusions">
   <summary>未纳入混合检索的页面 · {processing.excluded_pages.length} 页</summary>
   <p>这些页面缺少可用于向量计算的词。点击下方条目直接核对 PDF 原件。</p>
   <div>{processing.excluded_pages.map(item=>
     <button className="button secondary" key={[item.run_id,item.asset_id,item.page].join('/')} onClick={()=>void viewPage(item)}>
       {displayModel(item.model)} · {item.asset_id} · 第 {item.page} 页
     </button>)}</div>
 </details> : null}
 <QualityPanel processing={processing} onSelect={onSelect}/><section className="panel attention-panel"><div className="section-heading"><div><h2><TriangleAlert size={17}/>需要关注的采集项</h2><p>受限或失败的条目不计入已下载数量。</p></div><span className="tag">{summary.attention} 项</span></div>{error?<div className="error">{error}</div>:null}<div className="attention-list">{attention.map(a=><div className="attention-item" key={a.run_id+a.asset_id}><div><span className="status amber"><i/>{a.status==='failed'?'获取失败':'需人工处理'}</span><strong>{a.title}</strong><p>{a.error}</p></div><a className="icon-button bordered" aria-label={`打开来源 ${a.asset_id}`} href={a.source_page||a.source_url} target="_blank" rel="noreferrer"><ExternalLink size={15}/></a></div>)}</div></section></>;
}
