
from qdrant_client import QdrantClient

from app.config import settings


qdrant_client = QdrantClient(
    url=settings.qdrant_url
)


def test_qdrant_connection():

    return qdrant_client.get_collections()
