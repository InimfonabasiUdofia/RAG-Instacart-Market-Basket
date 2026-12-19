# Instacart Market Basket — Project Documentation

This document describes the end-to-end Instacart Market Basket analytics platform: the medallion data warehouse (ClickHouse + dbt), the local RAG service (FastAPI + Ollama + Qdrant), and the Streamlit AI search app. It includes the architecture diagrams, implementation steps, and sample outputs.

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [Architecture Diagrams](#architecture-diagrams)
3. [Repository Layout](#repository-layout)
4. [Implementation Steps](#implementation-steps)
5. [FastAPI RAG Service — Output 1](#fastapi-rag-service---output-1)
6. [Streamlit AI Search — Outputs 2 & 3](#streamlit-ai-search---outputs-2--3)
7. [API Reference](#api-reference)
8. [Configuration](#configuration)
9. [Troubleshooting](#troubleshooting)

---

## Project Overview

The platform has three layers:

| Layer | Technology | Purpose |
|---|---|---|
| **Medallion Warehouse** | ClickHouse + dbt | Bronze → Silver → Gold → One Big Table (`OBT.OBT`) |
| **Local RAG Service** | FastAPI + Ollama + Qdrant | Embed products locally (`nomic-embed-text`), answer questions (`qwen3:0.6b`) |
| **AI Search App** | Streamlit | Natural-language → validated ClickHouse SQL over Gold tables |

Orchestration is handled by Airflow 3.3.0 (ingest → dbt build, daily). No cloud LLM or API token is required for the local RAG stack.

---

## Architecture Diagrams

All diagram files live in the `Doc/` folder.

| Diagram | File | Description |
|---|---|---|
| System architecture | [`clickhouse_ai_architecture (1).drawio.png`](clickhouse_ai_architecture%20(1).drawio.png) | End-to-end architecture: ClickHouse warehouse, dbt, Airflow, Ollama, Qdrant, FastAPI RAG, Streamlit AI app |
| Gold OLAP data model | [`instacart_gold_olap (1).drawio.png`](instacart_gold_olap%20(1).drawio.png) | Gold-layer dimensional model: `dim_products`, `dim_order`, `fact_orders` and their relationships |
| Entity-relationship diagram | [`instacart_erd_v2.drawio.png`](instacart_erd_v2.drawio.png) | ERD of the Instacart data model |
| Data lineage | [`linage.PNG`](linage.PNG) | End-to-end data lineage from source through Bronze, Silver, Gold, and OBT |

![System architecture](clickhouse_ai_architecture%20(1).drawio.png)

![Gold OLAP data model](instacart_gold_olap%20(1).drawio.png)

![Data lineage](linage.PNG)

---

## Repository Layout

```
RAG-Instacart-Market-Basket/
├── ingest/ingest.py              # Bronze loads: PostgreSQL -> ClickHouse (incremental, watermarked)
├── clickhouse_dbt/               # dbt models: Bronze, Silver, Gold, OBT + tests + profiles
├── Rag_System/app/rag.py         # RAG: settings, ClickHouse fetch, Ollama embeddings/LLM, Qdrant
├── Rag_System/app/main.py        # FastAPI app (/, /health, /ask, /embed/run, /embed/status) + APScheduler
├── Rag_System/app/embedding_job.py  # Thread-locked background embedding job runner
├── ai-search/ai.py               # Streamlit text-to-SQL app over ClickHouse Gold
├── airflow/dags/ochestrate.py    # Airflow DAG: inscart_data (ingest -> dbt run, daily)
├── Doc/catolog.md                # Data catalog: layers, grains, columns, relationships
├── Doc/                          # Diagrams and this documentation
├── tests/test_rag.py             # Unit tests for the RAG service
├── docker-compose.yml            # Postgres, Qdrant, Ollama, Airflow (local stack)
├── dockerfile                    # Airflow image with dbt-core + dbt-clickhouse side venv
├── .env                          # Runtime configuration (gitignored)
├── pyproject.toml / uv.lock      # Python dependencies and lockfile
```

---

## Implementation Steps

### Step 1 — Set up the environment

Install Python dependencies with `uv`:

```bash
uv sync
```

### Step 2 — Start the local infrastructure stack

```bash
docker compose up -d
```

This starts PostgreSQL (Airflow metadata), Qdrant (vector store), Ollama (local LLM/embeddings), and Airflow (webserver, scheduler, dag-processor).

Verify the services:

```bash
curl http://localhost:6333/readyz            # Qdrant
curl http://localhost:11434/api/tags          # Ollama
curl http://localhost:8080/api/v2/monitor/health  # Airflow API
```

### Step 3 — Pull local Ollama models

```bash
ollama pull nomic-embed-text
ollama pull qwen3:0.6b
```

`nomic-embed-text` is used for embeddings; `qwen3:0.6b` is used for answer generation.

### Step 4 — Configure `.env`

Copy the template and fill in your values:

```bash
cp Rag_System/app/.env.example Rag_System/app/.env   # optional app-local override
```

Key variables:

```dotenv
CLICKHOUSE_HOST=your-clickhouse-host
CLICKHOUSE_PORT=8443
CLICKHOUSE_USER=your-clickhouse-user
CLICKHOUSE_PASSWORD=your-clickhouse-password
CLICKHOUSE_DATABASE=OBT
CLICKHOUSE_TABLE=OBT.OBT
CLICKHOUSE_SECURE=true

QDRANT_URL=http://localhost:6333
QDRANT_API_KEY=
QDRANT_COLLECTION=instacart_knowledge

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_EMBED_MODEL=nomic-embed-text
OLLAMA_LLM_MODEL=qwen3:0.6b
OLLAMA_TIMEOUT_SECONDS=300

API_KEY=generate_a_strong_secret_key

TIMEZONE=Africa/Lagos
SCHEDULER_TIMEZONE=UTC

POSTGRES_USER=airflow
POSTGRES_PASSWORD=change-me
POSTGRES_DB=airflow
AIRFLOW_UID=50000
AIRFLOW_FERNET_KEY=
AIRFLOW_SECRET_KEY=change-me
_AIRFLOW_WWW_USER_USERNAME=airflow
_AIRFLOW_WWW_USER_PASSWORD=change-me

# For ai-search/ai.py only (optional for local RAG)
AI_ENDPOINT=https://your-ai-endpoint.openai.azure.com/openai/v1
AI_API_KEY=your-ai-api-key
AI_MODEL=your-deployment-name
```

> Never commit real credentials. `.env` is gitignored.

### Step 5 — Build the dbt warehouse

```bash
uv tool install dbt-clickhouse
set -a && source .env && set +a
cd clickhouse_dbt
dbt debug --profiles-dir .
dbt run --profiles-dir .
dbt test --profiles-dir .
```

This builds Bronze → Silver → Gold → `OBT.OBT`. Alternatively, run the Airflow DAG `inscart_data` (daily schedule).

### Step 6 — Ingest Bronze data from PostgreSQL

```bash
cd ingest && python ingest.py
```

`ingest/ingest.py` incrementally loads raw Instacart tables from PostgreSQL into ClickHouse `bronze.*`, using watermarks so reruns are safe and partial loads are cleaned up.

### Step 7 — Run the initial RAG ingestion

```bash
uv run python -m Rag_System.app.rag
```

This fetches products from `OBT.OBT`, creates the Qdrant collection if needed, embeds documents with local Ollama, and upserts them into Qdrant (`instacart_knowledge` collection).

Verify the collection:

```bash
curl http://localhost:6333/collections/instacart_knowledge
```

### Step 8 — Start the FastAPI RAG server

```bash
uv run uvicorn Rag_System.app.main:app --host 127.0.0.1 --port 8000
```

Swagger docs: `http://127.0.0.1:8000/docs`

### Step 9 — Start the Streamlit AI search app

```bash
uv run streamlit run ai-search/ai.py
```

Requires an AI endpoint (Azure AI Foundry by default). Generates validated ClickHouse SQL over Gold tables from natural-language questions.

---

## Data Catalog Reference

The full data catalog lives in [`Doc/catolog.md`](catolog.md). It documents every layer of the medallion warehouse:

| Layer | File section | Contents |
|---|---|---|
| **Bronze** | Section 1 | Raw `products`, `orders`, `order_products`, `departments`, `aisles` tables — grains and columns |
| **Silver** | Section 2 | Cleaned and standardized tables with typed columns and filtering rules |
| **Gold** | Section 3 | `dim_products`, `dim_order`, `fact_orders` — dimensional models, grains, and relationships |
| **OBT** | Section 4 | `OBT.OBT` One Big Table at `(order_key, product_key)` grain — storage config and columns |
| **Business Terminology** | Section 5 | Reordered, basket, order size, first order, cart position, department, aisle, grain |
| **Table Relationships** | Section 6 | Parent/child join keys and relationship types across all layers |

Refer to [`Doc/catolog.md`](catolog.md) for the authoritative schema, grain definitions, and column-level details when writing SQL queries, dbt models, or RAG ingestion logic.

---

## FastAPI RAG Service — Output 1

**Endpoint:** `POST http://127.0.0.1:8000/ask`  
**Auth:** `X-API-Key` header  
**Description:** Ask a question about Instacart products; the service retrieves similar documents from Qdrant and generates an answer with local Ollama.

### Request

```bash
curl -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{"question": "Which produce items have the highest reorder rates?"}'
```

### Response (Output 1)

```json
{
  "question": "Which produce items have the highest reorder rates?",
  "answer": "Based on the retrieved product data, the produce items with the highest reorder rates include ...",
  "sources": [
    {
      "product_key": "42",
      "product_name": "Organic Bananas",
      "department": "produce",
      "aisle": "fresh fruits",
      "content_hash": "a1b2c3d4..."
    }
  ]
}
```

![FastAPI RAG output — /ask response](output1.png)

> Place your FastAPI `/ask` screenshot as `Doc/output1.png`.

### Other FastAPI endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/` | Public | Application status |
| `GET` | `/health` | Public | Health, collection, and embedding job state |
| `POST` | `/embed/run` | `X-API-Key` | Start a background embedding job (`409` if running) |
| `GET` | `/embed/status` | `X-API-Key` | Last/current embedding job status |

Embedding jobs also run automatically at `06:00` and `18:00` (scheduler timezone from `SCHEDULER_TIMEZONE`).

---

## Streamlit AI Search — Outputs 2 & 3

**App:** `ai-search/ai.py`  
**Command:** `uv run streamlit run ai-search/ai.py`  
**Description:** Natural-language questions are translated into validated read-only ClickHouse SQL over `Gold.dim_products`, `Gold.dim_order`, and `Gold.fact_orders`, then executed against ClickHouse.

### Output 2 — Generated SQL + Results

The app displays the generated ClickHouse SQL query and the query results as a dataframe, with an option to download as CSV.

![Streamlit AI search — SQL generation and results](output2.png)

> Place your Streamlit SQL/results screenshot as `Doc/output2.png`.

### Output 3 — Visualization Tab

The app includes a "Visualize" tab that renders a bar chart from the query results (category vs. numeric measure).

![Streamlit AI search — visualization](output3.png)

> Place your Streamlit visualization screenshot as `Doc/output3.png`.

### Example questions

- "What are the top 10 most frequently added products?"
- "Which departments contain the most purchased products?"
- "What is the distribution of order sizes?"
- "Which products are most frequently purchased together?"
- "What percentage of products are reordered?"
- "At what hours are customers placing the most orders?"

---

## API Reference

### `POST /ask`

- **Auth:** `X-API-Key: <your-api-key>`
- **Body:** `{"question": "string (3–1000 chars)"}`
- **Response:** `{"question", "answer", "sources": [...]}`
- **Notes:** Strips `<think>` blocks from reasoning-model responses; returns `401` if API key is missing/invalid.

### `POST /embed/run`

- **Auth:** `X-API-Key`
- **Response:** `{"message": "Embedding job started"}` or `409` if a job is already running.

### `GET /embed/status`

- **Auth:** `X-API-Key`
- **Response:** `{"status", "started_at", "finished_at", "message", "result"?}`

### `GET /health`

- **Auth:** Public
- **Response:** `{"application", "status", "collection", "embedding_job_running"}`

---

## Configuration

Configuration is loaded from `.env` (repository root) with `Rag_System/app/.env` taking precedence if present. See the `.env.example` template for the full list of variables.

### Key settings

| Setting | Default | Description |
|---|---|---|
| `CLICKHOUSE_HOST` | — | ClickHouse host |
| `CLICKHOUSE_TABLE` | `OBT.OBT` | Source table for RAG embeddings |
| `QDRANT_URL` | `http://localhost:6333` | Qdrant endpoint |
| `QDRANT_COLLECTION` | `instacart_knowledge` | Vector collection name |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama endpoint |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | Embedding model |
| `OLLAMA_LLM_MODEL` | `qwen3:0.6b` | Answer-generation model |
| `API_KEY` | — | Protects `/ask`, `/embed/run`, `/embed/status` |
| `SCHEDULER_TIMEZONE` | `UTC` | Embedding job scheduler timezone |

---

## Troubleshooting

| Issue | Fix |
|---|---|
| Ollama model not found | `ollama pull nomic-embed-text` and `ollama pull qwen3:0.6b` |
| Qdrant not ready | `docker compose up -d qdrant` and `curl http://localhost:6333/readyz` |
| Qdrant dimension mismatch | Recreate the collection or change `QDRANT_COLLECTION` |
| `401 Invalid API key` | Send `X-API-Key` matching `API_KEY` from `.env` |
| `409 Embedding job is already running` | Wait for the current job; check `GET /embed/status` |
| `404` collection on `/ask` | Run `uv run python -m Rag_System.app.rag` first |
| dbt connection fails | Confirm `CLICKHOUSE_*` env vars are exported; run `dbt debug --profiles-dir .` from `clickhouse_dbt/` |

---

## Testing

```bash
uv run pytest tests/
```

Tests cover table-name validation, deterministic document/hashing, Qdrant dimension handling, API-key enforcement, and the embedding-job lock.

---

## Data Documentation

See [`Doc/catolog.md`](catolog.md) for Bronze, Silver, Gold, and OBT table descriptions, grains, column definitions, and relationships.

---
