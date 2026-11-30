# Sentinel · Building Security Knowledge Base

[![简体中文](docs/assets/readme/zh.svg)](README.md) [![English](docs/assets/readme/en.svg)](README.en.md)

Find device documentation, preview original PDFs, and ask DeepSeek questions grounded in retrieved evidence.

**[Live demo](https://sentinel-security-rag.onrender.com/) · [DeepSeek integration](docs/deepseek-api.md) · [API guide](docs/frontend-backend.md)**

**110 official PDFs · 1,888 pages**, covering video surveillance, access control, intercoms, and intrusion alarms.

![Sentinel knowledge dashboard](reports/deployment/render_20261029/live-home.png)

## Features

- **Browse documents** — Filter by category, brand, or model and preview PDFs.
- **Find evidence** — Search raw or cleaned text and locate the source document and page.
- **Ask DeepSeek** — Use your own API key to generate answers with source citations.
- **Trace and export** — Keep source URLs, hashes, and processing records; export catalogs and Q&A records.

## Screenshots

<details>
<summary><strong>DeepSeek setup</strong> · Click to expand</summary>

Enter your key → apply it → enable answer generation on the search page. The key stays in the current page session and is cleared on refresh.

![DeepSeek session configuration](reports/development/deepseek_20261029/live-settings.png)

</details>

<details>
<summary><strong>Original PDF and sources</strong> · Click to expand</summary>

Open the cited PDF page and inspect its official source and file hash.

![PDF preview and source-page navigation](reports/deployment/render_20261029/live-pdf.png)

</details>

## Run locally

Requires Python 3.11+, uv, and Node.js 22+.

```bash
git clone https://github.com/CaptSteven/building-security-rag.git
cd building-security-rag
uv sync --group collection --group dev
npm --prefix frontend ci
uv run python -m pipelines.deployment.snapshot restore
npm --prefix frontend run build
uv run python backend/dev.py
```

Open **http://127.0.0.1:5173/**. Skip snapshot restoration if the catalog already exists; the tool refuses to overwrite a different database. Restore original PDFs separately using the [data recovery guide](docs/github.md).

## Status

| Available | In development |
|---|---|
| Document browsing, keyword search, and DeepSeek integration | Human review and complex-table recovery |
| Page-level extraction and conservative cleaning for 110 documents | Candidate chunking and combined vector/relational retrieval |

The development pilot contains **12 documents, 40 candidate chunks, and 50 draft evaluation cases**. [View the evaluation report](reports/evaluation/pilot_20261129_v2/README.md). Candidate chunks have not entered the production index, and vector search is not yet available. Actual DeepSeek generation requires a valid key and is billed to its owner.

## Stack and documentation

**React · TypeScript · Vite · FastAPI · SQLite · PostgreSQL / pgvector (prototype)**

`frontend/` UI · `backend/` API · `pipelines/` data processing · `database/` databases · `data/` source and derived data

[Development and API](docs/frontend-backend.md) · [Data conventions](data/README.md) · [Processing and evaluation](pipelines/evaluation/README.md) · [Render deployment](docs/render-deployment.md)

<sub>Screenshots are saved captures of the real application. Original PDFs are distributed separately; the repository includes a verifiable read-only catalog snapshot. The free demo may need time to wake after inactivity. The application UI and linked technical guides are currently in Chinese.</sub>
