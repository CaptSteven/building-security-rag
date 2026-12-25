# 前后端实现与边界

前端：React/TypeScript/Vite 独立应用，默认 127.0.0.1:5173。
后端：FastAPI，默认 127.0.0.1:8000；保留原有 PostgreSQL RAG 接口。
资料底座：database/sqlite/library.sqlite3，只读连接。PDF 位于 data/raw/pdfs/，由后端按清单定位后返回；前端不能请求任意磁盘路径。

## 本地启动

在项目根目录：

```bash
uv sync --group collection --group dev
npm --prefix frontend ci
uv run python -m pipelines.deployment.snapshot restore
uv run python -m pipelines.retrieval
uv run python backend/dev.py
```

不需要 PostgreSQL 或模型密钥即可浏览资料和检索已有页文本。浏览器打开 http://127.0.0.1:5173/。Ctrl+C 同时关闭本轮前后端进程。

也可用两个终端分别运行 `uv run uvicorn security_rag.api:app --host 127.0.0.1 --port 8000` 和 `npm --prefix frontend run dev`。Vite 只代理 /api，开发端口必须与上述配置一致。

## 只读资料接口

| 接口 | 行为 |
|---|---|
| GET /api/health | API 进程健康状态，不依赖 PostgreSQL |
| GET /api/library/summary | PDF 数量、页数、类别、已提取文本与批次 |
| GET /api/library/documents | q/category/brand/kind/extraction 筛选和 page/page_size 分页 |
| GET /api/library/documents.csv | 与列表共用 q、category、brand、kind、extraction 筛选，跨页导出全部匹配项。无筛选时导出全库 |
| GET /api/library/documents/{run_id}/{asset_id} | 元数据与少量提取文本预览 |
| GET /api/library/documents/{run_id}/{asset_id}/file | 返回清单中已登记的 PDF 原件 |
| POST /api/library/search | mode=keyword/hybrid 查询原文关键词或使用页级稀疏向量和关系筛选 |
| POST /api/library/ask | 使用会话 DeepSeek Key，检索后生成有引用的回答 |
| POST /api/library/deepseek/check | 读取官方模型列表验证 Key 连通性 |
| GET /api/library/connections | 配置状态，不返回密钥，不声称远程服务已连通 |
| GET /api/library/processing | 最新清洗批次、规则、质量标记和样例 |
| GET /api/library/processing/quality.csv | 导出有标记的逐页核验清单 |
| GET /api/library/attention | 未成功或需人工处理的采集项 |

所有 /api/library 接口使用既有 API_KEY / X-API-Key 认证配置。默认本机使用未设置访问密钥，不面向公网部署。文件接口校验规范目录和 PDF 后缀，阻止跨目录或符号链接访问。CSV 文本做公式前缀防护，所有筛选值参数化绑定。

## 真实状态

- 已归档 110 份 PDF、1,888 页，110 份资料的 1,888 页均有原始提取和保守清洗文本；564 页有核验标记，人工核验通过资料数仍为 0。
- 原始与清洗文本都能做关键词查询。混合检索使用清洗文本和独立的页级 TF-IDF 索引。试验切分与 PostgreSQL 服务独立。
- 同一设备的不同来源、硬件变体与资料版本仍需人工核验；界面不推断兼容性。
- CHAT_API_KEY 为空时只查证据；配置后可显式选择生成，问题与证据会发送到相应服务。模型引用编号错误时隐藏回答。
- 界面没有数据库管理、自动修改来源资料或伪造任务状态的功能。

## 验证

`uv run --group collection pytest -q`；`npm --prefix frontend run build`。

端到端检查涵盖：浏览器查看真实统计 → 类别筛选 → 打开 PDF → 翻页 → 关键词检索 → 引用回到原件 → CSV 导出。外部生成与 PostgreSQL 稠密向量原型需单独配置和验证。

DeepSeek 会话密钥入口、限流、脱敏审计、导出记录及真实调用验证边界见 deepseek-api.md。/ask 使用 X-DeepSeek-Key，与后端 X-API-Key 分离。

## 从问题到引用

网页在索引可用时默认使用混合检索。API 为兼容既有客户端默认使用关键词。以下请求可以在本地独立复现，不需要 DeepSeek 密钥。

```bash
curl http://127.0.0.1:8000/api/library/search \
  -H 'Content-Type: application/json' \
  -d '{"question":"A1601 资料列出哪些 ONVIF Profile？","mode":"hybrid","text_source":"cleaned","category":"门禁","brand":"AXIS","kind":"datasheet","protocol":"ONVIF","top_k":5}'
```

1. 用 `pipelines.retrieval` 校对清洗页文本和 PDF 的哈希记录。按英文词、带连字符的标识符及中文双字词计数。处理常见黏连术语，仅在索引中增加检索词。TF 权重为 1 + ln(出现次数)，IDF 为 1 + ln((有效页数 + 1) / (含词页数 + 1))。向量按 L2 范数归一化，倒排表保存在独立 SQLite 文件。服务只读挂载与当前资料库哈希和索引版本匹配的文件。
2. `category`、`brand`、`kind`、`device_model` 是设备与文档目录中的精确筛选条件。完整型号取自 `/summary` 的 `search_facets`。聊天模型仍使用 `model` 字段。可选 `protocol` 限制同一页须出现 ONVIF、RTSP、OSDP、Wiegand、SIP 或 PoE 中指定的一个独立词。该字段表示原文提及，不推断支持或互操作性。
3. 混合查询仅接受 `text_source=cleaned`。识别目录型号并区分硬件变体，使用内置中英文词典扩展常见问题。对匹配页计算稀疏余弦相似度，加上 0.12 倍的检索词覆盖率。识别到型号时，参数表额外加 0.08。仅查询型号时可依据目录召回。按得分、批次、资料号和页码稳定排序。
4. 在页内寻找最多 420 个字符的密集命中区，向两侧扩展出最长 1,300 字符的连续证据。导出记录包含筛选条件、扩展词和检索版本。每项证据的 `start`、`end` 对应所选页文本的 Unicode 字符区间，含起点、不含终点。可用 `page_sha256` 和 `processing_run_id` 对照清洗记录。PDF 哈希由 `sha256` 提供。
5. 缺失或过期索引会禁用混合模式，显式提交返回 409。原始和清洗文本的关键词检索仍可用。无有效词的页可在数据处理页核对原件。中英文询价、保证跨版本兼容、未解决的度数断行会保留候选并跳过生成。
6. 对形如字母加四位数字或字母加连字符和数字的未登记型号，两种模式都要求候选页完整提及该标识，避免只因 PoE 等常见词误召回。没有对应证据时返回空列表、型号提示和 `generation_blocked=true`。该识别规则不覆盖所有厂商的型号写法。

[对照实验与限制](../reports/evaluation/retrieval_20261225_v3/README.md) · [索引表结构](../database/sqlite/retrieval_schema.sql)
