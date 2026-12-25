# Sentinel · 楼宇安保设备知识库

[![简体中文](docs/assets/readme/zh.svg)](README.md) [![English](docs/assets/readme/en.svg)](README.en.md)

查设备资料、看原始 PDF、用 DeepSeek 根据证据回答问题。

**[在线体验](https://sentinel-security-rag.onrender.com/) · [DeepSeek 接入](docs/deepseek-api.md) · [API 文档](docs/frontend-backend.md)**

覆盖视频监控、门禁、对讲和入侵报警，收录 **110 份官方 PDF，共 1,888 页**。

## 功能与技术架构

![Sentinel 的核心功能、前后端协作和技术栈](docs/assets/readme/architecture-zh.svg)

## 资料如何变成答案

![从资料采集、清洗、候选切分和评测，到有证据约束的问答流程](docs/assets/readme/pipeline-zh.svg)

试搜 **「A1601 读卡协议」**。混合检索结合设备目录与 TF-IDF 页向量，可按品牌、型号、类别、资料类型和页内协议筛选。点击引用可回到 PDF 原页。

## 本地运行

需要 Python 3.11+、uv 和 Node.js 22+。

```bash
git clone https://github.com/CaptSteven/building-security-rag.git
cd building-security-rag
uv sync --group collection --group dev
npm --prefix frontend ci
uv run python -m pipelines.deployment.snapshot restore
uv run python -m pipelines.retrieval
npm --prefix frontend run build
uv run python backend/dev.py
```

打开 **http://127.0.0.1:5173/**。已有资料库时跳过恢复命令；恢复工具会拒绝覆盖不同版本的数据库。PDF 原件另按[数据恢复说明](docs/github.md)放回本地。

## 当前进度

| 已可用 | 开发中 |
|---|---|
| 资料浏览、关键词与混合检索、DeepSeek 问答 | 人工核验、复杂表格恢复 |
| 104 份资料、1,848 页已建稀疏向量索引 | 图像页识别、审核后的 pgvector 语义检索 |

[检索对照报告](reports/evaluation/retrieval_20261225_v3/README.md)记录了 50 道开发题的结果。40 页缺少有效检索词，可在「数据处理」中查看。检索免费，生成回答使用自己的 DeepSeek Key。

## 技术与文档

**React · TypeScript · Vite · FastAPI · SQLite · TF-IDF · PostgreSQL / pgvector（原型）**

`frontend/` 前端 · `backend/` 后端 · `pipelines/` 数据处理 · `database/` 数据库 · `data/` 分层资料

[开发与 API](docs/frontend-backend.md) · [数据规范](data/README.md) · [处理与评测](pipelines/evaluation/README.md) · [Render 部署](docs/render-deployment.md)

<sub>完整原件不随仓库分发，仓库提供可校验的只读资料库快照。免费演示实例休眠后，首次访问可能需要等待。</sub>
