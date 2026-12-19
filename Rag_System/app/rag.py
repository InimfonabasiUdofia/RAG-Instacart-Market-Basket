
import hashlib
import logging
from pathlib import Path
import re
import uuid

import clickhouse_connect

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from langchain_core.documents import Document
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient, models


# =====================================================
# 1. LOGGING
# =====================================================

logger = logging.getLogger(__name__)


# =====================================================
# 2. APPLICATION SETTINGS
# =====================================================

class Settings(BaseSettings):

    # ClickHouse
    clickhouse_host: str
    clickhouse_port: int = 8443
    clickhouse_user: str = "default"
    clickhouse_password: str
    clickhouse_database: str = "OBT"
    clickhouse_table: str = "OBT.OBT"
    clickhouse_secure: bool = True

    # Qdrant
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "instacart_knowledge"

    # Local Ollama
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        validation_alias=AliasChoices(
            "OLLAMA_BASE_URL", "OLLAMA_HOST", "ollama_base_url"
        ),
    )
    ollama_model: str = Field(
        default="qwen3:8b",
        validation_alias=AliasChoices(
            "OLLAMA_LLM_MODEL", "OLLAMA_MODEL", "ollama_model"
        ),
    )
    ollama_embedding_model: str = Field(
        default="nomic-embed-text",
        validation_alias=AliasChoices(
            "OLLAMA_EMBED_MODEL", "OLLAMA_EMBEDDING_MODEL", "ollama_embedding_model"
        ),
    )

    # API security
    api_key: str = ""

    # Timezone / scheduler
    timezone: str = "Africa/Lagos"
    scheduler_timezone: str = ""

    model_config = SettingsConfigDict(
        env_file=(
            Path(__file__).resolve().parents[2] / ".env",
            Path(__file__).resolve().with_name(".env"),
        ),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )


def get_settings():
    return Settings()


# =====================================================
# 3. LOCAL OLLAMA EMBEDDINGS
# =====================================================

def get_embeddings(settings):

    return OllamaEmbeddings(
        model=settings.ollama_embedding_model,
        base_url=settings.ollama_base_url,
    )


# =====================================================
# 4. LOCAL OLLAMA LLM
# =====================================================

def generate_answer(settings, question, context):

    llm = ChatOllama(
        model=settings.ollama_model,
        base_url=settings.ollama_base_url,
        temperature=0.1,
    )

    system_prompt = """
    You are an Instacart data assistant.

    Your task is to answer questions about Instacart
    products, departments, aisles, purchasing behaviour,
    and reorder patterns.

    STRICT RULES:

    1. Answer using ONLY the supplied context.
    2. Never invent statistics, products, or facts.
    3. If the context does not contain the answer,
       clearly say you do not have enough information.
    4. Do not assume that retrieved examples represent
       the entire Instacart dataset.
    5. Explain numerical values accurately.
    6. Keep answers clear and useful.
    """

    response = llm.invoke(
        [
            ("system", system_prompt),
            (
                "human",
                f"""
                Retrieved context:

                {context}

                User question:

                {question}

                Answer using only the retrieved context.
                """
            ),
        ]
    )

    return re.sub(
        r"<think\b[^>]*>.*?</think\s*>",
        "",
        response.content,
        flags=re.DOTALL | re.IGNORECASE,
    ).strip()


# =====================================================
# 5. CONNECT TO CLICKHOUSE
# =====================================================

def get_clickhouse_client(settings):

    return clickhouse_connect.get_client(
        host=settings.clickhouse_host,
        port=settings.clickhouse_port,
        username=settings.clickhouse_user,
        password=settings.clickhouse_password,
        database=settings.clickhouse_database,
        secure=settings.clickhouse_secure,
    )


# =====================================================
# 6. FETCH PRODUCT DATA
# =====================================================

def fetch_products(settings):

    if not re.fullmatch(
        r"[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*",
        settings.clickhouse_table,
    ):
        raise ValueError("Invalid ClickHouse table name")

    client = get_clickhouse_client(settings)

    query = f"""
        SELECT
            product_key,
            product_name,
            department,
            aisle,
            count() AS times_ordered,
            uniqExact(user_key) AS unique_buyers,
            avg(reordered) AS reorder_rate,
            avg(add_to_cart_order) AS avg_cart_position,
            avg(is_weekend) AS weekend_percentage

        FROM {settings.clickhouse_table}

        GROUP BY
            product_key,
            product_name,
            department,
            aisle
    """

    try:

        result = client.query(query)

        columns = result.column_names

        return [
            dict(zip(columns, row))
            for row in result.result_rows
        ]

    finally:
        client.close()


# =====================================================
# 7. CREATE RAG DOCUMENTS
# =====================================================

def create_document(product):

    content = f"""
    Product: {product['product_name']}

    Department: {product['department']}

    Aisle: {product['aisle']}

    Times ordered: {product['times_ordered']}

    Unique buyers: {product['unique_buyers']}

    Reorder rate: {product['reorder_rate']}

    Average cart position: {product['avg_cart_position']}

    Weekend percentage: {product['weekend_percentage']}
    """

    content_hash = hashlib.sha256(
        content.encode("utf-8")
    ).hexdigest()

    return Document(
        page_content=content.strip(),
        metadata={
            "product_key": str(product["product_key"]),
            "product_name": str(product["product_name"]),
            "department": str(product["department"]),
            "aisle": str(product["aisle"]),
            "content_hash": content_hash,
        },
    )


# =====================================================
# 8. CONNECT TO QDRANT
# =====================================================

def get_qdrant_client(settings):

    return QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key or None,
    )


# =====================================================
# 9. CREATE / GET VECTOR STORE
# =====================================================

def get_vector_store(settings, client, embeddings):

    collection = settings.qdrant_collection

    if not client.collection_exists(collection):

        logger.info("Creating Qdrant collection: %s", collection)

        sample_vector = embeddings.embed_query(
            "Instacart product information"
        )

        client.create_collection(
            collection_name=collection,
            vectors_config=models.VectorParams(
                size=len(sample_vector),
                distance=models.Distance.COSINE,
            ),
        )

    else:

        info = client.get_collection(collection)

        vector_config = info.config.params.vectors

        if isinstance(vector_config, dict):
            raise ValueError(
                "This code expects a single unnamed Qdrant vector. "
                "Your collection uses named vectors."
            )

        expected_size = len(
            embeddings.embed_query("Instacart product information")
        )

        if vector_config.size != expected_size:
            raise ValueError(
                f"Qdrant dimension mismatch. "
                f"Existing collection: {vector_config.size}; "
                f"Ollama embedding model: {expected_size}. "
                f"Use a new collection or recreate the old one."
            )

    return QdrantVectorStore(
        client=client,
        collection_name=collection,
        embedding=embeddings,
    )


# =====================================================
# 10. RUN DATA INGESTION
# =====================================================

def run_ingestion(settings=None):

    settings = settings or get_settings()

    logger.info("Fetching product data from ClickHouse")

    products = fetch_products(settings)

    if not products:
        logger.warning("No products found in ClickHouse")
        return {"products_processed": 0}

    documents = [
        create_document(product)
        for product in products
    ]

    embeddings = get_embeddings(settings)

    client = get_qdrant_client(settings)

    try:

        vector_store = get_vector_store(
            settings,
            client,
            embeddings,
        )

        ids = [
            str(
                uuid.uuid5(
                    uuid.NAMESPACE_DNS,
                    document.metadata["product_key"],
                )
            )
            for document in documents
        ]

        vector_store.add_documents(
            documents=documents,
            ids=ids,
        )

        logger.info(
            "Ingestion completed: %s products",
            len(documents),
        )

        return {
            "products_processed": len(documents),
            "collection": settings.qdrant_collection,
            "embedding_model": settings.ollama_embedding_model,
        }

    finally:
        client.close()


# =====================================================
# 11. ANSWER USER QUESTIONS
# =====================================================

def answer_question(question, settings=None):

    settings = settings or get_settings()

    client = get_qdrant_client(settings)

    embeddings = get_embeddings(settings)

    try:

        vector_store = QdrantVectorStore(
            client=client,
            collection_name=settings.qdrant_collection,
            embedding=embeddings,
        )

        documents = vector_store.similarity_search(
            question,
            k=5,
        )

        if not documents:

            return {
                "question": question,
                "answer": "I could not find relevant information.",
                "sources": [],
            }

        context = "\n\n".join(
            document.page_content
            for document in documents
        )

        answer = generate_answer(
            settings,
            question,
            context,
        )

        return {
            "question": question,
            "answer": answer,
            "sources": [
                document.metadata
                for document in documents
            ],
        }

    finally:
        client.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(run_ingestion())
