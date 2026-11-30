# Sentinel · 楼宇安保设备知识库

[![简体中文](docs/assets/readme/zh.svg)](README.md) [![English](docs/assets/readme/en.svg)](README.en.md)

查设备资料、看原始 PDF、用 DeepSeek 根据证据回答问题。

**[在线体验](https://sentinel-security-rag.onrender.com/) · [DeepSeek 接入](docs/deepseek-api.md) · [API 文档](docs/frontend-backend.md)**

覆盖视频监控、门禁、对讲和入侵报警，收录 **110 份官方 PDF，共 1,888 页**。

![Sentinel 知识总览](reports/deployment/render_20261029/live-home.png)

## 核心功能

- **资料浏览**：按类别、品牌和型号筛选，在线预览 PDF。
- **证据检索**：查询原始或清洗文本，定位资料和页码。
- **DeepSeek 问答**：使用自己的 API Key，生成带来源引用的回答。
- **过程追溯**：保留来源、哈希和处理记录，导出资料清单与问答记录。

## 界面预览

<details>
<summary><strong>DeepSeek 配置</strong> · 点击查看</summary>

填写 Key → 应用 Key → 在“检索与问答”勾选“生成回答”。密钥仅用于当前页面会话，刷新后清除。

![DeepSeek 会话配置](reports/development/deepseek_20261029/live-settings.png)

</details>

<details>
<summary><strong>PDF 原件与来源</strong> · 点击查看</summary>

检索证据可跳转到 PDF 对应页，并查看官方来源与文件哈希。

![PDF 原件预览与页码定位](reports/deployment/render_20261029/live-pdf.png)

</details>

## 本地运行

需要 Python 3.11+、uv 和 Node.js 22+。

```bash
git clone https://github.com/CaptSteven/building-security-rag.git
cd building-security-rag
uv sync --group collection --group dev
npm --prefix frontend ci
uv run python -m pipelines.deployment.snapshot restore
npm --prefix frontend run build
uv run python backend/dev.py
```

打开 **http://127.0.0.1:5173/**。已有资料库时跳过恢复命令；恢复工具会拒绝覆盖不同版本的数据库。PDF 原件另按[数据恢复说明](docs/github.md)放回本地。

## 当前进度

| 已可用 | 开发中 |
|---|---|
| 资料浏览、关键词检索、DeepSeek 接口 | 人工核验、复杂表格恢复 |
| 110 份资料的逐页提取与保守清洗 | 候选切分、向量与关系联合检索 |

开发样本已建立 **12 份资料、40 个候选片段、50 道评测草案**。[查看评测报告](reports/evaluation/pilot_20261129_v2/README.md)。候选片段未进入正式索引，向量检索尚未开放；DeepSeek 真实生成需使用有效 Key，按本人账户用量计费。

## 技术与文档

**React · TypeScript · Vite · FastAPI · SQLite · PostgreSQL / pgvector（原型）**

`frontend/` 前端 · `backend/` 后端 · `pipelines/` 数据处理 · `database/` 数据库 · `data/` 分层资料

[开发与 API](docs/frontend-backend.md) · [数据规范](data/README.md) · [处理与评测](pipelines/evaluation/README.md) · [Render 部署](docs/render-deployment.md)

<sub>截图来自已保存的真实界面；完整原件不随仓库分发，仓库提供可校验的只读资料库快照。免费演示实例休眠后，首次访问可能需要等待。</sub>
