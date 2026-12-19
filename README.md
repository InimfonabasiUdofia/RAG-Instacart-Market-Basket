# Instacart Market Basket — Medallion Warehouse + Local RAG

A local, zero-cloud-dependency data platform for the Instacart Market Basket dataset:

1. **Medallion warehouse** (ClickHouse + dbt): Bronze → Silver → Gold → One Big Table (`OBT.OBT`).
2. **Local RAG service** (FastAPI + Ollama + Qdrant): product documents embedded locally with `nomic-embed-text`, questions answered with `qwen3:0.6b`, retrieval from Qdrant.
3. **AI analytics app** (Streamlit): natural-language questions translated to validated ClickHouse SQL over the Gold layer, executed against ClickHouse.

Orchestration is handled by Airflow 3.3.0 (ingest → dbt build, daily).

```
ingest/               # Bronze loads: PostgreSQL -> ClickHouse (incremental, watermarked)
clickhouse_dbt/       # dbt models: Bronze, Silver, Gold, OBT + tests + profiles
Rag_System/app/       # FastAPI RAG service: rag.py, main.py, embedding_job.py
ai-search/ai.py       # Streamlit text-to-SQL app over ClickHouse Gold
airflow/dags/         # Airflow DAG: inscart_data (ingest -> dbt run, daily)
Doc/catolog.md        # Data catalog: layers, grains, columns, relationships
tests/test_rag.py     # Unit tests for the RAG service
docker-compose.yml    # Postgres, Qdrant, Ollama, Airflow (local stack)
dockerfile            # Airflow image with dbt-core + dbt-clickhouse in a side venv
.env                  # Runtime configuration (gitignored, contains secrets)
pyproject.toml        # Python project metadata + dependency declarations
uv.lock               # Locked dependency resolution
```

## Architecture diagrams

| Diagram | File | Description |
|---|---|---|
| System architecture | [`Doc/clickhouse_ai_architecture (1).drawio.png`](Doc/clickhouse_ai_architecture%20(1).drawio.png) | End-to-end architecture: ClickHouse warehouse, dbt, Airflow, Ollama, Qdrant, FastAPI RAG, and Streamlit AI app |
| Gold OLAP data model | [`Doc/instacart_gold_olap (1).drawio.png`](Doc/instacart_gold_olap%20(1).drawio.png) | Gold-layer dimensional model: `dim_products`, `dim_order`, `fact_orders` and their relationships |
| ERD | [`Doc/instacart_erd_v2.drawio.png`](Doc/instacart_erd_v2.drawio.png) | Entity-relationship diagram of the Instacart data model |
| Data lineage | [`Doc/linage.PNG`](Doc/linage.PNG) | End-to-end data lineage from source through Bronze, Silver, Gold, and OBT |

![System architecture](Doc/clickhouse_ai_architecture%20(1).drawio.png)

![Gold OLAP data model](Doc/instacart_gold_olap%20(1).drawio.png)

## How it works

**Warehouse.** `ingest/ingest.py` incrementally loads raw Instacart tables from PostgreSQL (Aiven) into ClickHouse `bronze.*`, tracking watermarks so reruns are safe. Airflow then runs `dbt clean_target -> source_freshness -> dbt run` to build Silver, Gold, and the denormalized `OBT.OBT` table at `(order_key, product_key)` grain.

**RAG.** `Rag_System/app/rag.py` aggregates `OBT.OBT` into one document per product (name, department, aisle, times ordered, unique buyers, reorder rate, cart position, weekend percentage), embeds with local Ollama (`nomic-embed-text`), deterministic UUID5 IDs per product, and upserts into Qdrant (`instacart_knowledge` collection). The FastAPI app (`main.py`) exposes `POST /ask` (Qdrant similarity search → local Ollama chat generation, `</think>` blocks stripped) plus `/embed/run` and `/embed/status`. Embeddings refresh on a schedule (06:00 and 18:00 via APScheduler) or on demand.

**AI analytics.** `ai-search/ai.py` is a Streamlit app that turns plain-English business questions into a single read-only ClickHouse SELECT over `Gold.dim_products`, `Gold.dim_order`, `Gold.fact_orders`, validates it with `sqlglot`, runs it, and shows results with an optional bar chart. Requires an AI endpoint (Azure AI Foundry by default) — see Configuration.

## Requirements

- Python 3.14+ managed by [`uv`](https://docs.astral.sh/uv/)
- Docker + Docker Compose
- Local [Ollama](https://ollama.com/) running at `http://localhost:11434` (for the local RAG stack)
- A ClickHouse instance containing `OBT.OBT` (ClickHouse Cloud or self-hosted)
- For `ai-search/ai.py` only: an AI endpoint compatible with the OpenAI chat completions API (e.g. Azure AI Foundry) — optional for the local RAG stack

## Quickstart

### 1. Install Python dependencies

```bash
uv sync
```

### 2. Start the local stack (Qdrant + Ollama + Airflow + Postgres)

```bash
docker compose up -d
```

Wait for Airflow initialization, then verify:

```bash
curl http://localhost:6333/readyz        # Qdrant
curl http://localhost:11434/api/tags     # Ollama
curl http://localhost:8080/api/v2/monitor/health  # Airflow API
```

### 3. Pull local Ollama models

```bash
ollama pull nomic-embed-text
ollama pull qwen3:0.6b
```

These are used by the RAG service (`OLLAMA_EMBED_MODEL` / `OLLAMA_LLM_MODEL`).

### 4. Configure `.env`

Copy the template and fill in your values. The repository-root `.env` is loaded by the app; `Rag_System/app/.env` (if present) takes precedence.

```bash
cp Rag_System/app/.env.example Rag_System/app/.env   # optional, app-local override
```

```dotenv
# ClickHouse (source of OBT.OBT for RAG; Gold layer for the AI app)
CLICKHOUSE_HOST=your-clickhouse-host
CLICKHOUSE_PORT=8443
CLICKHOUSE_USER=your-clickhouse-user
CLICKHOUSE_PASSWORD=your-clickhouse-password
CLICKHOUSE_DATABASE=OBT
CLICKHOUSE_TABLE=OBT.OBT
CLICKHOUSE_SECURE=true

# Qdrant
QDRANT_URL=http://localhost:6333
QDRANT_API_KEY=
QDRANT_COLLECTION=instacart_knowledge

# Local Ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_EMBED_MODEL=nomic-embed-text
OLLAMA_LLM_MODEL=qwen3:0.6b
OLLAMA_TIMEOUT_SECONDS=300

# API security (protects /ask, /embed/run, /embed/status)
API_KEY=generate_a_strong_secret_key

# Timezone / scheduler
TIMEZONE=Africa/Lagos
SCHEDULER_TIMEZONE=UTC

# PostgreSQL (Airflow metadata)
POSTGRES_USER=airflow
POSTGRES_PASSWORD=change-me
POSTGRES_DB=airflow
AIRFLOW_UID=50000
AIRFLOW_FERNET_KEY=
AIRFLOW_SECRET_KEY=change-me
_AIRFLOW_WWW_USER_USERNAME=airflow
_AIRFLOW_WWW_USER_PASSWORD=change-me

# AI endpoint (ai-search/ai.py only; optional for local RAG)
AI_ENDPOINT=https://your-ai-endpoint.openai.azure.com/openai/v1
AI_API_KEY=your-ai-api-key
AI_MODEL=your-deployment-name
```

> Never commit real credentials. `.env` is gitignored.

### 5. Build the dbt warehouse

```bash
uv tool install dbt-clickhouse
set -a && source .env && set +a
cd clickhouse_dbt
dbt debug --profiles-dir .
dbt run --profiles-dir .
dbt test --profiles-dir .
```

Or run the full Airflow DAG (`inscart_data`, daily) after `docker compose up`.

### 6. Run the initial RAG ingestion

```bash
uv run python -m Rag_System.app.rag
```

This fetches products from ClickHouse, creates the Qdrant collection if needed, embeds documents with local Ollama, and stores them in Qdrant.

```bash
curl http://localhost:6333/collections/instacart_knowledge
```

### 7. Start the FastAPI RAG server

```bash
uv run uvicorn Rag_System.app.main:app --host 127.0.0.1 --port 8000
```

Swagger docs: `http://127.0.0.1:8000/docs`

### 8. Start the Streamlit AI app (optional, requires AI endpoint)

```bash
uv run streamlit run ai-search/ai.py
```

## API Endpoints (FastAPI RAG)

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/` | Public | Application status |
| `GET` | `/health` | Public | Health, collection, and embedding job state |
| `POST` | `/ask` | `X-API-Key` | Ask a question; returns `answer` + `sources` |
| `POST` | `/embed/run` | `X-API-Key` | Start a background embedding job (`409` if already running) |
| `GET` | `/embed/status` | `X-API-Key` | Last/current embedding job status |

Pass the key as `X-API-Key: <your-api-key>`.

```bash
curl -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{"question": "Which produce items have the highest reorder rates?"}'
```

Embedding jobs also run automatically at `06:00` and `18:00` (scheduler timezone from `SCHEDULER_TIMEZONE`).

## Airflow orchestration

DAG `inscart_data` (`airflow/dags/ochestrate.py`), schedule `@daily`:

1. `ingest` — `cd /opt/airflow/ingest && python ingest.py` (Bronze loads from PostgreSQL)
2. `clean_target` — remove stale dbt target
3. `source_freshness` — `dbt source freshness`
4. `dbt_run` — `dbt run` (Silver, Gold, OBT)

The Airflow image is built from `dockerfile` (based on `apache/airflow:3.3.0`) with `dbt-core` and `dbt-clickhouse` installed in `/opt/dbt-venv`.

## Testing

```bash
uv run pytest tests/
```

Tests stub optional heavy dependencies and exercise table-name validation, deterministic document/hashing, Qdrant dimension mismatch handling, API-key enforcement, and the embedding-job lock.

## Troubleshooting

- **Ollama model not found**: `ollama pull nomic-embed-text` and `ollama pull qwen3:0.6b` (or update `OLLAMA_LLM_MODEL` / `OLLAMA_EMBED_MODEL`).
- **Qdrant not ready**: `docker compose up -d qdrant` and `curl http://localhost:6333/readyz`.
- **Qdrant dimension mismatch**: recreate the collection or change `QDRANT_COLLECTION` if you switch embedding models.
- **`401 Invalid API key`**: send `X-API-Key` matching `API_KEY` from `.env`.
- **`409 Embedding job is already running`**: wait for the current job to finish, check `GET /embed/status`.
- **`404` collection on `/ask`**: run `uv run python -m Rag_System.app.rag` first to create and populate the collection.
- **dbt connection fails**: confirm `CLICKHOUSE_*` env vars are exported and reachable; run `dbt debug --profiles-dir .` from `clickhouse_dbt/`.

## Documentation

| Document | File | Description |
|---|---|---|
| Full project documentation | [`Doc/documentation.md`](Doc/documentation.md) | Architecture diagrams, implementation steps, FastAPI output (output 1), Streamlit outputs (outputs 2 & 3), API reference, configuration, and troubleshooting |
| Data catalog | [`Doc/catolog.md`](Doc/catolog.md) | Bronze, Silver, Gold, and OBT table descriptions, grains, column definitions, relationships, and business terminology |

For detailed schema and grain definitions, see [`Doc/catolog.md`](Doc/catolog.md). For end-to-end implementation steps and sample outputs, see [`Doc/documentation.md`](Doc/documentation.md).
