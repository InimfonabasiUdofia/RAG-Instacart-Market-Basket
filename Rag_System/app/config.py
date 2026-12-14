
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    # ClickHouse
    clickhouse_host: str = ""
    clickhouse_port: int = 8443
    clickhouse_user: str = "2222"
    clickhouse_password: str = "222"
    clickhouse_database: str = "Gold"
    clickhouse_secure: bool = True

    # Qdrant
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "warehouse_knowledge"
    vector_size: int = 384
    min_score: float = 0.35
    top_k: int = 6

    # Ollama
    ollama_host: str = "http://localhost:11434"
    ollama_embed_model: str = "all-minilm"
    ollama_llm_model: str = "llama3.2:3b"

    # Application
    app_name: str = "Instacart Warehouse RAG"
    app_env: str = "development"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()

OLLAMA_URL = settings.ollama_host
EMBED_MODEL = settings.ollama_embed_model
CHAT_MODEL = settings.ollama_llm_model
QDRANT_URL = settings.qdrant_url
COLLECTION = settings.qdrant_collection
VECTOR_SIZE = settings.vector_size
MIN_SCORE = settings.min_score
TOP_K = settings.top_k
