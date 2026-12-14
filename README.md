# Instacart Market Basket Analytics and RAG

This project combines an Instacart ClickHouse/dbt warehouse with a Python ingestion script that turns product-level warehouse data into vector embeddings.

The ingestion script:

- Reads aggregated product data from `OBT.OBT` in ClickHouse.
- Builds a natural-language document for each product.
- Generates embeddings with Ollama.
- Stores the documents and embeddings in a Qdrant collection.
- Uses deterministic UUIDs so rerunning ingestion updates products instead of duplicating them.

## Repository layout

| Path | Purpose |
|---|---|
| `Rag_System/app/rag.py` | ClickHouse-to-Ollama-to-Qdrant ingestion script |
| `Rag_System/app/.env.example` | Environment configuration template |
| `Rag_System/app/config.py` | Pydantic application settings |
| `Rag_System/app/main.py` | FastAPI routes and scheduled embedding job |
| `clickhouse_dbt/` | dbt models and ClickHouse profile |
| `Doc/catolog.md` | Data catalog |
| `Doc/instacart_erd_v2.drawio.png` | Entity relationship diagram |
| `docker-compose.yml` | Local Qdrant and Ollama services |
| `pyproject.toml` / `uv.lock` | Python dependencies and lockfile |

## Requirements

- Python 3.14
- [uv](https://docs.astral.sh/uv/)
- Docker with Docker Compose
- Access to a ClickHouse instance containing `OBT.OBT`

## Install Python dependencies

From the repository root:

```bash
uv sync
```

## Start Qdrant and Ollama

Start the local containers:

```bash
docker compose up -d qdrant ollama ollama-init
```

The Compose configuration starts:

- Qdrant at `http://localhost:6333`
- Ollama at `http://localhost:11434`
- The `ollama-init` helper, which pulls `all-minilm` and `llama3.2:3b`

Verify Ollama:

```bash
curl http://localhost:11434/api/tags
```

Verify Qdrant:

```bash
curl http://localhost:6333/readyz
```

## Configure the environment

Copy `Rag_System/app/.env.example` to `Rag_System/app/.env` and set your ClickHouse credentials:

```dotenv
# ClickHouse
CLICKHOUSE_HOST=your-clickhouse-host
CLICKHOUSE_PORT=8443
CLICKHOUSE_USER=your-clickhouse-user
CLICKHOUSE_PASSWORD=your-clickhouse-password
CLICKHOUSE_DATABASE=OBT
CLICKHOUSE_SECURE=true

# Qdrant
QDRANT_URL=http://localhost:6333
QDRANT_COLLECTION=instacart_knowledge

# Ollama
OLLAMA_HOST=http://localhost:11434
OLLAMA_EMBED_MODEL=all-minilm:latest
OLLAMA_LLM_MODEL=llama3.2:3b
```

Do not commit real credentials.

## Run the ingestion script

Run it from the repository root:

```bash
uv run python Rag_System/app/rag.py
```

The script loads `Rag_System/app/.env` itself. It aggregates approximately 49,685 products, so embedding ingestion can take several minutes. It processes documents in batches of 64 and reports progress as it runs.

Example output:

```text
Retrieved 49685 products
Ingested 64/49685
Ingested 128/49685
...
Done!
```

The script uses `OLLAMA_EMBED_MODEL`, falling back to `all-minilm:latest` if the variable is absent. If a model is missing, Ollama returns an HTTP 404. Pull it with:

```bash
docker compose exec ollama ollama pull all-minilm
```

If Ollama is running outside Docker, use:

```bash
ollama pull all-minilm
```

## Inspect Qdrant

After ingestion, inspect the collection:

```bash
curl http://localhost:6333/collections/instacart_knowledge
```

The default collection name used by `rag.py` is `instacart_knowledge` because `QDRANT_COLLECTION` is read from the environment. If the variable is absent, the script falls back to `documents_rag`.

## Build the dbt warehouse

The dbt project is in `clickhouse_dbt/`. It expects a ClickHouse `bronze` schema containing:

- `orders`
- `products`
- `aisles`
- `departments`
- `order_products`

Install and run dbt from the project directory:

```bash
uv tool install dbt-clickhouse
cd clickhouse_dbt
dbt debug --profiles-dir .
dbt run --profiles-dir .
dbt test --profiles-dir .
```

Configure `clickhouse_dbt/profiles.yml` for the target ClickHouse instance. Keep passwords out of version control.

## API

`Rag_System/app/main.py` defines these endpoints:

| Method | Path | Behavior |
|---|---|---|
| `GET` | `/health` | Returns `{"status": "ok"}` |
| `POST` | `/ask` | Accepts `{"question": "..."}` and returns an answer |
| `POST` | `/embed/run` | Starts an embedding job in the background |

The application also schedules embedding jobs daily at 06:00 and 18:00 in the server's local timezone. After the missing implementations described below are added, launch the API with:

```bash
uv run uvicorn Rag_System.app.main:app --reload
```

The API cannot be started yet: `main.py` imports `run_embedding_job` from `Rag_System/app/embedding_job.py` and `answer_question` from `Rag_System/app/rag.py`, but those implementations are not currently present. The standalone ingestion script remains available as documented above.

## Data documentation

See [data catalog](Doc/catolog.md) for table descriptions, grains, and relationships across the Bronze, Silver, Gold, and OBT layers.
