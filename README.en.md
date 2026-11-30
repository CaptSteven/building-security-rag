# Sentinel · Building Security Knowledge Base

[![简体中文](docs/assets/readme/zh.svg)](README.md) [![English](docs/assets/readme/en.svg)](README.en.md)

Find device documentation, preview original PDFs, and ask DeepSeek questions grounded in retrieved evidence.

**[Live demo](https://sentinel-security-rag.onrender.com/) · [DeepSeek integration](docs/deepseek-api.md) · [API guide](docs/frontend-backend.md)**

**110 official PDFs · 1,888 pages**, covering video surveillance, access control, intercoms, and intrusion alarms.

## Functions and architecture

![Sentinel functions, application architecture and technology stack](docs/assets/readme/architecture-en.svg)

## From documents to answers

![Document acquisition, cleaning, candidate chunking, evaluation and evidence-grounded Q&A](docs/assets/readme/pipeline-en.svg)

The live application uses keyword retrieval and the DeepSeek API. Candidate chunking and evaluation run separately; production vector and relational retrieval are still in development.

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

<sub>Original PDFs are distributed separately; the repository includes a verifiable read-only catalog snapshot. The free demo may need time to wake after inactivity. The application UI and linked technical guides are currently in Chinese.</sub>
