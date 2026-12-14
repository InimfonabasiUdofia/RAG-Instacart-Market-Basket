import os
import uuid
from pathlib import Path

import clickhouse_connect
from dotenv import load_dotenv

from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings
from langchain_qdrant import QdrantVectorStore

load_dotenv(Path(__file__).with_name(".env"))


def run_ingestion() -> None:
    missing = [
        name
        for name in ("CLICKHOUSE_HOST", "CLICKHOUSE_USER", "CLICKHOUSE_PASSWORD", "QDRANT_URL")
        if not os.getenv(name)
    ]
    if missing:
        raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")

    ch_client = clickhouse_connect.get_client(
        host=os.getenv("CLICKHOUSE_HOST"),
        port=int(os.getenv("CLICKHOUSE_PORT", "8123")),
        username=os.getenv("CLICKHOUSE_USER"),
        password=os.getenv("CLICKHOUSE_PASSWORD"),
        database=os.getenv("CLICKHOUSE_DATABASE"),
        secure=os.getenv("CLICKHOUSE_SECURE", "false").lower() == "true",
    )

    query = """
    SELECT
        product_key,
        any(product_name)                  AS product_name,
        any(department)                    AS department,
        any(aisle)                         AS aisle,
        count()                            AS times_ordered,
        uniq(user_key)                     AS unique_buyers,
        round(avg(reordered) * 100, 1)     AS reorder_rate_pct,
        round(avg(add_to_cart_order), 1)   AS avg_cart_position,
        round(avg(is_weekend) * 100, 1)    AS weekend_pct,
        topK(1)(day_name)[1]               AS top_day,
        topK(1)(day_part)[1]               AS top_day_part
    FROM OBT.OBT
    GROUP BY product_key
    ORDER BY product_key
    """

    result = ch_client.query(query)
    cols = result.column_names
    print(f"Retrieved {len(result.result_rows)} products")

    documents, ids = [], []
    for row in result.result_rows:
        r = dict(zip(cols, row))
        text = (
            f"Product: {r['product_name']}. "
            f"Department: {r['department']}. Aisle: {r['aisle']}. "
            f"Ordered {r['times_ordered']} times by {r['unique_buyers']} unique customers. "
            f"Reorder rate: {r['reorder_rate_pct']}%. "
            f"Average position in cart: {r['avg_cart_position']}. "
            f"{r['weekend_pct']}% of orders are on weekends. "
            f"Most popular day: {r['top_day']}, most popular time: {r['top_day_part']}."
        )
        documents.append(Document(
            page_content=text,
            metadata={
                "product_key": int(r["product_key"]),
                "product_name": r["product_name"],
                "department": r["department"],
                "aisle": r["aisle"],
                "source": "clickhouse.OBT",
            },
        ))
        ids.append(str(uuid.uuid5(uuid.NAMESPACE_URL, f"product:{r['product_key']}")))

    if not documents:
        raise RuntimeError("No product rows were returned from ClickHouse")

    ollama_base_url = os.getenv("OLLAMA_BASE_URL") or os.getenv("OLLAMA_HOST")
    if not ollama_base_url:
        raise RuntimeError("Missing required environment variable: OLLAMA_BASE_URL or OLLAMA_HOST")

    embedding_model = OllamaEmbeddings(
        model=os.getenv("OLLAMA_EMBED_MODEL", "all-minilm:latest"),
        base_url=ollama_base_url,
    )

    batch_size = 64
    vectorstore = None
    for i in range(0, len(documents), batch_size):
        docs = documents[i:i + batch_size]
        batch_ids = ids[i:i + batch_size]
        if vectorstore is None:
            vectorstore = QdrantVectorStore.from_documents(
                documents=docs,
                embedding=embedding_model,
                url=os.getenv("QDRANT_URL"),
                collection_name=os.getenv("QDRANT_COLLECTION", "documents_rag"),
                ids=batch_ids,
            )
        else:
            vectorstore.add_documents(docs, ids=batch_ids)
        print(f"Ingested {min(i + batch_size, len(documents))}/{len(documents)}")

    print("Done!")


if __name__ == "__main__":
    run_ingestion()