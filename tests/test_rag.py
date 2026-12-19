import importlib
import sys
import types
import unittest
from unittest.mock import MagicMock, patch


def _install_optional_stubs() -> list[str]:
    """Install lightweight stubs only for dependencies absent outside `uv sync`."""
    stubbed: list[str] = []

    if "pydantic_settings" not in sys.modules:
        try:
            importlib.import_module("pydantic_settings")
        except ImportError:
            from pydantic import BaseModel, ConfigDict

            mod = types.ModuleType("pydantic_settings")

            class _BaseSettings(BaseModel):
                model_config = ConfigDict(populate_by_name=True, extra="ignore")

            def _SettingsConfigDict(**kwargs):
                return ConfigDict(**{k: v for k, v in kwargs.items() if k in ("extra", "populate_by_name")})

            mod.BaseSettings = _BaseSettings
            mod.SettingsConfigDict = _SettingsConfigDict
            sys.modules["pydantic_settings"] = mod
            stubbed.append("pydantic_settings")

    if "clickhouse_connect" not in sys.modules:
        try:
            importlib.import_module("clickhouse_connect")
        except ImportError:
            mod = types.ModuleType("clickhouse_connect")
            mod.get_client = MagicMock()
            sys.modules["clickhouse_connect"] = mod
            stubbed.append("clickhouse_connect")

    if "langchain_core" not in sys.modules:
        try:
            importlib.import_module("langchain_core.documents")
        except ImportError:
            lc_core = types.ModuleType("langchain_core")
            lc_docs = types.ModuleType("langchain_core.documents")
            lc_embs = types.ModuleType("langchain_core.embeddings")

            class _Document:
                def __init__(self, page_content: str, metadata: dict | None = None):
                    self.page_content = page_content
                    self.metadata = metadata or {}

            class _Embeddings:
                pass

            lc_docs.Document = _Document
            lc_embs.Embeddings = _Embeddings
            sys.modules["langchain_core"] = lc_core
            sys.modules["langchain_core.documents"] = lc_docs
            sys.modules["langchain_core.embeddings"] = lc_embs
            stubbed.append("langchain_core")

    if "langchain_qdrant" not in sys.modules:
        try:
            importlib.import_module("langchain_qdrant")
        except ImportError:
            mod = types.ModuleType("langchain_qdrant")
            mod.QdrantVectorStore = MagicMock
            sys.modules["langchain_qdrant"] = mod
            stubbed.append("langchain_qdrant")

    if "qdrant_client" not in sys.modules:
        try:
            importlib.import_module("qdrant_client")
        except ImportError:
            qc = types.ModuleType("qdrant_client")
            qc_models = types.ModuleType("qdrant_client.models")
            qc.QdrantClient = MagicMock
            qc_models.Distance = types.SimpleNamespace(COSINE="Cosine")
            qc_models.PayloadSchemaType = types.SimpleNamespace(
                INTEGER="integer", KEYWORD="keyword"
            )
            qc_models.VectorParams = lambda **kw: types.SimpleNamespace(**kw)
            qc_models.PointIdsList = lambda **kw: types.SimpleNamespace(**kw)
            qc.models = qc_models
            sys.modules["qdrant_client"] = qc
            sys.modules["qdrant_client.models"] = qc_models
            stubbed.append("qdrant_client")

    if "apscheduler" not in sys.modules:
        try:
            importlib.import_module("apscheduler.schedulers.background")
        except ImportError:
            aps = types.ModuleType("apscheduler")
            sched = types.ModuleType("apscheduler.schedulers")
            bg = types.ModuleType("apscheduler.schedulers.background")

            class _FakeScheduler:
                def __init__(self, **kwargs):
                    self.jobs = []

                def add_job(self, *args, **kwargs):
                    self.jobs.append((args, kwargs))

                def start(self):
                    pass

                def shutdown(self, wait=False):
                    pass

            bg.BackgroundScheduler = _FakeScheduler
            sys.modules["apscheduler"] = aps
            sys.modules["apscheduler.schedulers"] = sched
            sys.modules["apscheduler.schedulers.background"] = bg
            stubbed.append("apscheduler")

    return stubbed


_install_optional_stubs()

from fastapi.testclient import TestClient  # noqa: E402
from Rag_System.app import embedding_job, main, rag  # noqa: E402


class TestRagHelpers(unittest.TestCase):
    def test_validate_table_name_rejects_injection(self):
        self.assertEqual(rag._validate_table_name("OBT.OBT"), "OBT.OBT")
        with self.assertRaises(ValueError):
            rag._validate_table_name("OBT.OBT; DROP TABLE users")

    def test_build_product_document_deterministic_id_and_hash(self):
        row = {
            "product_key": 42,
            "product_name": "Organic Bananas",
            "department": "produce",
            "aisle": "fresh fruits",
            "times_ordered": 100,
            "unique_buyers": 50,
            "reorder_rate_pct": 80.5,
            "avg_cart_position": 2.1,
            "weekend_pct": 30.0,
            "top_day": "Sunday",
            "top_day_part": "Morning",
            "_source_table": "OBT.OBT",
        }
        id1, doc1 = rag._build_product_document(row)
        id2, doc2 = rag._build_product_document(row)
        self.assertEqual(id1, id2)
        self.assertEqual(doc1.metadata["content_hash"], doc2.metadata["content_hash"])
        self.assertIn("Organic Bananas", doc1.page_content)
        self.assertEqual(doc1.metadata["product_key"], 42)

    def test_cloud_embeddings_sorts_by_index_and_sends_bearer_token(self):
        fake_response = MagicMock()
        fake_response.json.return_value = {
            "data": [
                {"index": 1, "embedding": [0.3, 0.4]},
                {"index": 0, "embedding": [0.1, 0.2]},
            ]
        }
        fake_client = MagicMock()
        fake_client.__enter__.return_value = fake_client
        fake_client.post.return_value = fake_response

        emb = rag.CloudEmbeddings(
            base_url="https://router.huggingface.co/v1/",
            api_key="hf_test_token",
            model="sentence-transformers/all-MiniLM-L6-v2",
        )
        with patch.object(rag.httpx, "Client", return_value=fake_client):
            vectors = emb.embed_documents(["first", "second"])

        self.assertEqual(vectors, [[0.1, 0.2], [0.3, 0.4]])
        fake_client.post.assert_called_once()
        args, kwargs = fake_client.post.call_args
        self.assertEqual(args[0], "https://router.huggingface.co/v1/embeddings")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer hf_test_token")
        self.assertEqual(kwargs["json"]["model"], "sentence-transformers/all-MiniLM-L6-v2")

    def test_generate_cloud_answer_strips_think_block(self):
        settings = rag.Settings(
            cloud_base_url="https://router.huggingface.co/v1",
            cloud_api_key="hf_test_token",
            cloud_llm_model="Qwen/Qwen3-8B",
        )
        fake_response = MagicMock()
        fake_response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": "<think>checking context</think>\nOrganic Bananas lead reorders."
                    }
                }
            ]
        }
        fake_client = MagicMock()
        fake_client.__enter__.return_value = fake_client
        fake_client.post.return_value = fake_response

        with patch.object(rag.httpx, "Client", return_value=fake_client):
            answer = rag._generate_cloud_answer("Context...\nQuestion: top?", settings)

        self.assertEqual(answer, "Organic Bananas lead reorders.")
        args, kwargs = fake_client.post.call_args
        self.assertEqual(args[0], "https://router.huggingface.co/v1/chat/completions")
        self.assertEqual(kwargs["json"]["model"], "Qwen/Qwen3-8B")

    def test_delta_ingestion_skips_unchanged_and_deletes_stale(self):
        settings = rag.Settings(
            clickhouse_host="ch.example.com",
            clickhouse_user="reader",
            clickhouse_password="secret",
            qdrant_url="http://localhost:6333",
            cloud_api_key="hf_test_token",
        )
        sample_row = (
            42,
            "Organic Bananas",
            "produce",
            "fresh fruits",
            100,
            50,
            80.5,
            2.1,
            30.0,
            "Sunday",
            "Morning",
        )
        cols = [
            "product_key",
            "product_name",
            "department",
            "aisle",
            "times_ordered",
            "unique_buyers",
            "reorder_rate_pct",
            "avg_cart_position",
            "weekend_pct",
            "top_day",
            "top_day_part",
        ]
        doc_id, doc = rag._build_product_document(dict(zip(cols, sample_row)))

        fake_qdrant = MagicMock()
        fake_qdrant.collection_exists.return_value = True
        fake_qdrant.scroll.return_value = (
            [
                types.SimpleNamespace(
                    id=doc_id,
                    payload={"metadata": {"content_hash": doc.metadata["content_hash"]}},
                ),
                types.SimpleNamespace(
                    id="stale-id-999",
                    payload={"metadata": {"content_hash": "old"}},
                ),
            ],
            None,
        )

        with (
            patch.object(rag, "_fetch_product_rows", return_value=(cols, [sample_row])),
            patch.object(rag, "_build_qdrant_client", return_value=fake_qdrant),
            patch.object(rag, "QdrantVectorStore") as mock_vs,
        ):
            stats = rag.run_ingestion(settings)

        self.assertEqual(
            stats,
            {
                "total_products": 1,
                "upserted": 0,
                "skipped_unchanged": 1,
                "deleted": 1,
            },
        )
        fake_qdrant.delete.assert_called_once()
        mock_vs.assert_not_called()

    def test_answer_question_requires_cloud_api_key(self):
        settings = rag.Settings(cloud_api_key="", qdrant_url="http://localhost:6333")
        with self.assertRaises(RuntimeError):
            rag.answer_question("What is popular?", settings)

    def test_answer_question_low_score_returns_fallback(self):
        settings = rag.Settings(
            qdrant_url="http://localhost:6333",
            cloud_api_key="hf_test_token",
            min_score=0.5,
        )
        fake_qdrant = MagicMock()
        fake_qdrant.collection_exists.return_value = True
        fake_doc = rag.Document(page_content="Product: Milk", metadata={"product_key": 1})
        fake_vs = MagicMock()
        fake_vs.similarity_search_with_score.return_value = [(fake_doc, 0.2)]

        with (
            patch.object(rag, "_build_qdrant_client", return_value=fake_qdrant),
            patch.object(rag, "QdrantVectorStore", return_value=fake_vs),
            patch.object(rag, "_build_embeddings"),
            patch.object(rag, "_generate_cloud_answer") as mock_llm,
        ):
            res = rag.answer_question("What is popular?", settings)

        self.assertEqual(res["sources"], [])
        self.assertIn("could not find relevant product data", res["answer"].lower())
        mock_llm.assert_not_called()

    def test_answer_question_synthesizes_with_sources(self):
        settings = rag.Settings(
            qdrant_url="http://localhost:6333",
            cloud_api_key="hf_test_token",
            min_score=0.3,
        )
        fake_qdrant = MagicMock()
        fake_qdrant.collection_exists.return_value = True
        fake_doc = rag.Document(
            page_content="Product: Organic Bananas. Reorder rate: 80.5%.",
            metadata={
                "product_key": 42,
                "product_name": "Organic Bananas",
                "department": "produce",
                "aisle": "fresh fruits",
            },
        )
        fake_vs = MagicMock()
        fake_vs.similarity_search_with_score.return_value = [(fake_doc, 0.88)]

        with (
            patch.object(rag, "_build_qdrant_client", return_value=fake_qdrant),
            patch.object(rag, "QdrantVectorStore", return_value=fake_vs),
            patch.object(rag, "_build_embeddings"),
            patch.object(
                rag,
                "_generate_cloud_answer",
                return_value="Organic Bananas have an 80.5% reorder rate.",
            ),
        ):
            res = rag.answer_question("Which banana product has high reorders?", settings)

        self.assertEqual(res["answer"], "Organic Bananas have an 80.5% reorder rate.")
        self.assertEqual(len(res["sources"]), 1)
        self.assertEqual(res["sources"][0]["product_key"], 42)
        self.assertEqual(res["sources"][0]["score"], 0.88)

    def test_ensure_collection_autodetects_vector_size_for_cloud_model(self):
        settings = rag.Settings(
            qdrant_collection="hf_collection",
            cloud_embed_model="BAAI/bge-large-en-v1.5",
            vector_size=None,
        )
        fake_qdrant = MagicMock()
        fake_qdrant.collection_exists.return_value = False
        fake_embeddings = MagicMock()
        fake_embeddings.embed_query.return_value = [0.1] * 1024

        rag._ensure_collection(fake_qdrant, settings, fake_embeddings)

        fake_qdrant.create_collection.assert_called_once()
        _, kwargs = fake_qdrant.create_collection.call_args
        self.assertEqual(kwargs["vectors_config"].size, 1024)

    def test_ensure_collection_rejects_vector_size_mismatch(self):
        settings = rag.Settings(qdrant_collection="hf_collection", vector_size=1024)
        fake_qdrant = MagicMock()
        fake_qdrant.collection_exists.return_value = True
        fake_qdrant.get_collection.return_value = types.SimpleNamespace(
            config=types.SimpleNamespace(
                params=types.SimpleNamespace(
                    vectors=types.SimpleNamespace(size=384)
                )
            )
        )

        with self.assertRaises(RuntimeError):
            rag._ensure_collection(fake_qdrant, settings, MagicMock())


class TestApiAndEmbeddingJob(unittest.TestCase):
    def setUp(self):
        self.test_settings = rag.Settings(api_key="top-secret")
        main.app.dependency_overrides[rag.get_settings] = lambda: self.test_settings
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.clear()

    def test_health_endpoint(self):
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "ok")

    def test_api_key_enforced_on_ask(self):
        resp = self.client.post("/ask", json={"question": "top products"})
        self.assertEqual(resp.status_code, 401)

    def test_ask_endpoint_validates_and_returns_answer(self):
        with patch.object(
            main,
            "answer_question",
            return_value={
                "question": "top products",
                "answer": "Organic Bananas",
                "sources": [],
            },
        ):
            resp = self.client.post(
                "/ask",
                json={"question": "  top products  "},
                headers={"X-API-Key": "top-secret"},
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["answer"], "Organic Bananas")

    def test_embed_run_rejects_overlapping_job(self):
        with patch.object(main, "is_job_running", return_value=True):
            resp = self.client.post("/embed/run", headers={"X-API-Key": "top-secret"})
        self.assertEqual(resp.status_code, 409)

    def test_run_embedding_job_lock_prevents_concurrent_runs(self):
        acquired = embedding_job._job_lock.acquire(blocking=False)
        self.assertTrue(acquired)
        try:
            res = embedding_job.run_embedding_job(self.test_settings)
            self.assertEqual(res["status"], "already_running")
        finally:
            embedding_job._job_lock.release()


if __name__ == "__main__":
    unittest.main()
