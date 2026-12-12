
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    # ClickHouse
    clickhouse_host: str =""
    clickhouse_port: int = 8443
    clickhouse_user: str ="2222"
    clickhouse_password: str ="222"
    clickhouse_database: str = "Gold"
    clickhouse_secure: bool = True

    # Qdrant
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "instacart_knowledge"

    # Ollama
    ollama_host: str = "http://localhost:11434"
    ollama_embed_model: str = "nomic-embed-text"
    ollama_llm_model: str = "qwen2.5:3b"

    # Application
    app_name: str = "Instacart Warehouse RAG"
    app_env: str = "development"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
