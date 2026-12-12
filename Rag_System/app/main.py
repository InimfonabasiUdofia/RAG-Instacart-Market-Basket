
from fastapi import FastAPI, HTTPException

from app.config import settings
from app.services.warehouse import test_warehouse_connection
from app.services.qdrant_service import test_qdrant_connection
from app.services.llm import test_ollama_connection


app = FastAPI(
    title=settings.app_name,
    description="RAG API for the Instacart Gold Data Warehouse",
    version="1.0.0"
)


@app.get("/")
def root():

    return {
        "application": settings.app_name,
        "status": "running"
    }


@app.get("/health")
def health():

    services = {}

    try:
        test_warehouse_connection()
        services["clickhouse"] = "connected"
    except Exception:
        services["clickhouse"] = "disconnected"

    try:
        test_qdrant_connection()
        services["qdrant"] = "connected"
    except Exception:
        services["qdrant"] = "disconnected"

    try:
        test_ollama_connection()
        services["ollama"] = "connected"
    except Exception:
        services["ollama"] = "disconnected"

    healthy = all(
        value == "connected"
        for value in services.values()
    )

    return {
        "status": "healthy" if healthy else "degraded",
        "services": services
    }
