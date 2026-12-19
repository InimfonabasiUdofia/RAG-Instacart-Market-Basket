import logging
import secrets
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field, field_validator

from .embedding_job import get_job_status, is_job_running, run_embedding_job
from .rag import answer_question, get_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_bootstrap_settings = get_settings()
scheduler = BackgroundScheduler(
    timezone=(
        _bootstrap_settings.scheduler_timezone
        or _bootstrap_settings.timezone
        or "UTC"
    )
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.add_job(
        run_embedding_job,
        trigger="cron",
        hour="6,18",
        minute=0,
        id="embedding_job",
        max_instances=1,
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Embedding scheduler started")
    yield
    scheduler.shutdown(wait=False)
    logger.info("Embedding scheduler stopped")


app = FastAPI(
    title="Instacart Warehouse RAG",
    version="1.0.0",
    lifespan=lifespan,
)


def verify_api_key(
    x_api_key: str = Header(default="", alias="X-API-Key"),
    settings=Depends(get_settings),
):
    if not settings.api_key:
        raise HTTPException(
            status_code=500,
            detail="API key is not configured",
        )
    if not secrets.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
        )


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=1000)

    @field_validator("question", mode="before")
    @classmethod
    def _strip_question(cls, value):
        return value.strip() if isinstance(value, str) else value


@app.get("/")
def root():
    return {
        "application": "Instacart Warehouse RAG",
        "status": "running",
    }


@app.post("/ask", dependencies=[Depends(verify_api_key)])
def ask(request: Question, settings=Depends(get_settings)):
    return answer_question(request.question, settings)


@app.post("/embed/run", dependencies=[Depends(verify_api_key)])
def start_embedding(
    background_tasks: BackgroundTasks,
    settings=Depends(get_settings),
):
    if is_job_running():
        raise HTTPException(
            status_code=409,
            detail="Embedding job is already running",
        )
    background_tasks.add_task(run_embedding_job, settings)
    return {"message": "Embedding job started"}


@app.get("/embed/status", dependencies=[Depends(verify_api_key)])
def embedding_status():
    return get_job_status()


@app.get("/health")
def health(settings=Depends(get_settings)):
    return {
        "application": "Instacart Warehouse RAG",
        "status": "ok",
        "collection": settings.qdrant_collection,
        "embedding_job_running": is_job_running(),
    }
