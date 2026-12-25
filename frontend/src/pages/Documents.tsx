import { useEffect, useState } from 'react';
import {
  Search,
  ArrowUpRight,
  FileText,
  ChevronLeft,
  ChevronRight,
  Download,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import {
  request,
  exportCsv,
  displayModel,
  kinds,
  categories,
  size,
  type Document,
  type Summary,
} from '../api';
export default function Documents({
  summary,
  category,
  setCategory,
  onSelect,
}: {
  summary: Summary;
  category: string;
  setCategory: (s: string) => void;
  onSelect: (doc: Document) => void;
}) {
  const [q, setQ] = useState('');
  const [kind, setKind] = useState('');
  const [brand, setBrand] = useState('');
  const [extraction, setExtraction] = useState('');
  const [page, setPage] = useState(1);
  const [retry, setRetry] = useState(0);
  const [exportError, setExportError] = useState('');
  type Page = { items: Document[]; total: number; page: number };
  const [response, setResponse] = useState<(Page & { filters: string; error?: string }) | null>(null);
  const filters = new URLSearchParams({ q, category, kind, brand, extraction }).toString();
  const filtered = Boolean(q.trim() || category || kind || brand || extraction);
  // Keep a page and its count together until their replacement arrives.
  const data = response?.filters === filters ? response : null;
  const loading = data?.page !== page;
  const error = data?.error || exportError;
  useEffect(() => {
    const abort = new AbortController();
    setExportError('');
    const timer = setTimeout(
      async () => {
        try {
          const result = await request<Page>('/documents?' + filters + '&page=' + page + '&page_size=12', {
            signal: abort.signal,
          });
          if (!abort.signal.aborted) setResponse({ ...result, filters });
        } catch (e) {
          if (!abort.signal.aborted)
            setResponse({ items: [], total: 0, page, filters, error: (e as Error).message });
        }
      },
      q ? 180 : 0,
    );
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [filters, page, q, retry]);
  async function download() {
    setExportError('');
    try {
      await exportCsv(
        '/documents.csv?' + filters,
        filtered ? '安保设备资料清单-筛选结果.csv' : '安保设备资料清单.csv',
      );
    } catch (e) {
      setExportError((e as Error).message);
    }
  }
  const filter = (set: (s: string) => void, value: string) => {
    set(value);
    setPage(1);
  };
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">DOCUMENT LIBRARY</div>
          <h1>设备资料库</h1>
          <p>原件独立存放，来源、版本与处理状态清晰可查。</p>
        </div>
        <button className="button secondary" disabled={loading || !data?.total} onClick={download}>
          <Download size={16} />
          {filtered ? '导出筛选结果' : '导出全部资料'}
          {!loading && data ? '（' + data.total + ' 份）' : ''}
        </button>
      </div>
      <div className="tabs">
        {['', ...categories].map((c) => (
          <button key={c} className={category === c ? 'selected' : ''} onClick={() => filter(setCategory, c)}>
            {c || '全部资料'}
            <span>{c ? summary.categories[c] : summary.documents}</span>
          </button>
        ))}
      </div>
      <section className="panel library-panel">
        <div className="library-toolbar">
          <label className="search-input">
            <Search size={18} />
            <input
              aria-label="搜索型号或文档"
              maxLength={200}
              placeholder="搜索设备型号、文档名称或品牌…"
              value={q}
              onChange={(e) => filter(setQ, e.target.value)}
            />
            {q ? (
              <button className="icon-button" aria-label="清除搜索" onClick={() => filter(setQ, '')}>
                <X size={14} />
              </button>
            ) : null}
          </label>
          <div className="filters">
            <SlidersHorizontal size={16} />
            <select aria-label="资料类型" value={kind} onChange={(e) => filter(setKind, e.target.value)}>
              <option value="">全部类型</option>
              {Object.entries(kinds).map(([v, label]) => (
                <option value={v} key={v}>
                  {label}
                </option>
              ))}
            </select>
            <select aria-label="品牌" value={brand} onChange={(e) => filter(setBrand, e.target.value)}>
              <option value="">全部品牌</option>
              {Object.keys(summary.brands).map((b) => (
                <option key={b}>{b}</option>
              ))}
            </select>
            <select
              aria-label="提取状态"
              value={extraction}
              onChange={(e) => filter(setExtraction, e.target.value)}
            >
              <option value="">全部状态</option>
              <option value="ready">已提取</option>
              <option value="pending">待提取</option>
            </select>
          </div>
        </div>
        {error ? (
          <div className="error" role="alert">
            {error}
            {data?.error && (
              <button
                className="text-button"
                onClick={() => {
                  setResponse(null);
                  setRetry((v) => v + 1);
                }}
              >
                重试
              </button>
            )}
          </div>
        ) : null}
        <div className="table-wrap" aria-busy={loading}>
          <table>
            <thead>
              <tr>
                <th>文档 / 产品</th>
                <th>设备类别</th>
                <th>类型</th>
                <th>页数 / 大小</th>
                <th>处理状态</th>
                <th>
                  <span className="sr-only">操作</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {data?.items.map((doc) => (
                <tr key={doc.run_id + doc.asset_id}>
                  <td>
                    <button className="document-name" onClick={() => onSelect(doc)}>
                      <span className="file-icon">
                        <FileText size={20} />
                        <small>PDF</small>
                      </span>
                      <span>
                        <strong>{displayModel(doc.model)}</strong>
                        <small>
                          {doc.brand} · {kinds[doc.kind] || doc.kind} · {doc.asset_id}
                        </small>
                      </span>
                    </button>
                  </td>
                  <td>
                    <span className="category-label">{doc.category}</span>
                  </td>
                  <td className="muted">{kinds[doc.kind] || doc.kind}</td>
                  <td>
                    <span>{doc.page_count} 页</span>
                    <small className="cell-small">{size(doc.byte_size)}</small>
                  </td>
                  <td>
                    <span className={'status ' + (doc.extracted_pages ? 'green' : 'amber')}>
                      <i />
                      {doc.cleaning_status === 'completed_unreviewed'
                        ? '已清洗 · 待核验'
                        : doc.extracted_pages
                          ? '已提取 · 未清洗'
                          : '待提取'}
                    </span>
                  </td>
                  <td>
                    <button
                      className="icon-button"
                      aria-label={`查看 ${displayModel(doc.model)}`}
                      onClick={() => onSelect(doc)}
                    >
                      <ArrowUpRight size={18} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {data && !data.error && !data.items.length ? (
            <div className="empty">
              <Search size={28} />
              <h3>没有找到符合条件的资料</h3>
              <p>试试其他型号，或减少筛选条件。</p>
            </div>
          ) : null}
          {loading && !data ? <div className="loading">正在读取资料目录…</div> : null}
        </div>
        {data && !data.error && (
          <div className="pagination" aria-live="polite">
            <span>
              共 {data.total} 份资料
              {data.total
                ? ` · 当前 ${(data.page - 1) * 12 + 1}–${Math.min(data.page * 12, data.total)}`
                : ''}
            </span>
            <div>
              <button
                className="icon-button bordered"
                aria-label="上一页"
                disabled={page <= 1 || loading}
                onClick={() => setPage((v) => v - 1)}
              >
                <ChevronLeft size={17} />
              </button>
              <span>{loading ? '加载中…' : data.page + ' / ' + Math.max(1, Math.ceil(data.total / 12))}</span>
              <button
                className="icon-button bordered"
                aria-label="下一页"
                disabled={page * 12 >= data.total || loading}
                onClick={() => setPage((v) => v + 1)}
              >
                <ChevronRight size={17} />
              </button>
            </div>
          </div>
        )}
      </section>
      <p className="page-footnote">资料仍待人工核验。清洗文本保留页码，参数和表格请以 PDF 原件为准。</p>
    </>
  );
}
