
import ollama

from app.config import settings


ollama_client = ollama.Client(
    host=settings.ollama_host
)


def test_ollama_connection():

    models = ollama_client.list()

    return models
