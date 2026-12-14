from contextlib import asynccontextmanager
from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel
from apscheduler.schedulers.background import BackgroundScheduler
from .embedding_job import run_embedding_job
from .rag import answer_question

scheduler = BackgroundScheduler()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # twice a day: 06:00 and 18:00
    scheduler.add_job(run_embedding_job, "cron", hour="6,18", id="embed_twice_daily")
    scheduler.start()
    yield
    scheduler.shutdown()

app = FastAPI(title="Warehouse RAG", lifespan=lifespan)

class Question(BaseModel):
    question: str

@app.post("/ask")
def ask(body: Question):
    return answer_question(body.question)

@app.post("/embed/run")
def trigger_embedding(background: BackgroundTasks):
    background.add_task(run_embedding_job)
    return {"status": "embedding job started"}

@app.get("/health")
def health():
    return {"status": "ok"}