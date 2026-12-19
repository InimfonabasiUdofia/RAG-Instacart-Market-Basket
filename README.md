# Instacart Market Basket Analytics & Local RAG

A ClickHouse + dbt analytics warehouse paired with a FastAPI RAG service. Product metrics from ClickHouse (`OBT.OBT`) are embedded into Qdrant using **local Ollama** (`nomic-embed-text`) and questions are answered by a local Ollama model (`qwen3:0.6b` by default). No cloud LLM or API token is required.

## Architecture

1. **Data Warehouse (`clickhouse_dbt/`)**
   - **Bronze**: Raw `orders`, `products`, `aisles`, `departments`, and `order_products` tables in ClickHouse.
   - **Silver**: Type casting, whitespace trimming, empty-string filtering, and range validation.
   - **Gold**: `dim_products`, `dim_order`, and `fact_orders`.
   - **OBT (`OBT.OBT`)**: Atomic `MergeTree()` table at `(order_key, product_key)` grain.

2. **RAG & Serving (`Rag_System/app/`)**
   - Aggregates products from `OBT.OBT` into natural-language documents with deterministic UUID5 IDs.
   - Embeds documents with local Ollama and stores them in Qdrant.
   - Answers questions via `POST /ask` using Qdrant similarity retrieval + local Ollama chat generation, stripping `<think>` blocks from reasoning models.
   - Background embedding jobs run via `/embed/run` and are scheduled twice daily at `06:00` and `18:00`.

## Repository Layout

| Path | Purpose |
|---|---|
| `Rag_System/app/rag.py` | Settings, ClickHouse fetch, local Ollama embeddings/LLM, Qdrant ingestion, `answer_question` |
| `Rag_System/app/embedding_job.py` | Thread-locked background job runner and status tracker |
| `Rag_System/app/main.py` | FastAPI app (`/`, `/health`, `/ask`, `/embed/run`, `/embed/status`) and APScheduler |
| `Rag_System/app/.env.example` | Environment configuration template |
| `clickhouse_dbt/` | dbt models, tests (`schema.yml`), and profile |
| `tests/test_rag.py` | Unit tests |
| `Doc/catolog.md` | Warehouse data catalog and grain definitions |
| `docker-compose.yml` | Local Qdrant container (`127.0.0.1:6333`) |
| `pyproject.toml` / `uv.lock` | Python dependencies and lockfile |

## Requirements

- Python 3.14 managed by `uv`
- Local Ollama running at `http://localhost:11434`
- Docker with Docker Compose (for local Qdrant)
- Access to ClickHouse containing `OBT.OBT`

## Quickstart

### 1. Install dependencies

```bash
uv sync
```

### 2. Start Qdrant

```bash
docker compose up -d qdrant
curl http://localhost:6333/readyz
```

### 3. Pull local Ollama models

```bash
ollama pull nomic-embed-text
ollama pull qwen3:0.6b
```

### 4. Configure `.env`

Copy `Rag_System/app/.env.example` to `Rag_System/app/.env` or edit the repository-root `.env`. Both locations are loaded; the app-local file takes precedence.

```dotenv
# ClickHouse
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

# API Security
API_KEY=your-api-key

# Timezone
TIMEZONE=Africa/Lagos
SCHEDULER_TIMEZONE=UTC
```

> Never commit real credentials. `.env` is gitignored.

### 5. Run initial ingestion

```bash
uv run python -m Rag_System.app.rag
```

The script fetches products from ClickHouse, creates the Qdrant collection if needed, embeds documents with local Ollama, and stores them in Qdrant.

Inspect the collection:

```bash
curl http://localhost:6333/collections/instacart_knowledge
```

### 6. Start the FastAPI server

```bash
uv run uvicorn Rag_System.app.main:app --host 127.0.0.1 --port 8000
```

Swagger docs: `http://127.0.0.1:8000/docs`

## API Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/` | Public | Application status |
| `GET` | `/health` | Public | Health, collection, and embedding job state |
| `POST` | `/ask` | `X-API-Key` | Ask a question; returns `answer` + `sources` |
| `POST` | `/embed/run` | `X-API-Key` | Start a background embedding job (`409` if running) |
| `GET` | `/embed/status` | `X-API-Key` | Last/current embedding job status |

`API_KEY` must be configured for protected endpoints. Pass it as `X-API-Key: <your-api-key>`.

```bash
curl -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{"question": "Which produce items have the highest reorder rates?"}'
```

## Build the dbt Warehouse

```bash
uv tool install dbt-clickhouse
set -a && source Rag_System/app/.env && set +a
cd clickhouse_dbt
dbt debug --profiles-dir .
dbt run --profiles-dir .
dbt test --profiles-dir .
```

## Troubleshooting

- **Ollama model not found**: run `ollama pull nomic-embed-text` and `ollama pull qwen3:0.6b` (or update `OLLAMA_LLM_MODEL`).
- **Qdrant not ready**: run `docker compose up -d qdrant` and check `curl http://localhost:6333/readyz`.
- **Qdrant dimension mismatch**: recreate the collection or change `QDRANT_COLLECTION` if switching embedding models.
- **`401 Invalid API key`**: send `X-API-Key` matching `API_KEY` from `.env`.

## Data Documentation

See [Doc/catolog.md](Doc/catolog.md) for Bronze, Silver, Gold, and OBT table descriptions, grains, and relationships.
