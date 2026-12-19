import logging
import threading
from datetime import datetime, timezone

from .rag import get_settings, run_ingestion

logger = logging.getLogger(__name__)

_job_lock = threading.Lock()
# Backwards-compatible alias
job_lock = _job_lock

job_status = {
    "status": "idle",
    "started_at": None,
    "finished_at": None,
    "message": "No embedding job has run yet",
}


def is_job_running() -> bool:
    return _job_lock.locked()


def get_job_status() -> dict:
    return job_status.copy()


def run_embedding_job(settings=None) -> dict:
    if not _job_lock.acquire(blocking=False):
        logger.warning("Embedding job already running")
        return {"status": "already_running"}

    try:
        settings = settings or get_settings()
        job_status.update(
            {
                "status": "running",
                "started_at": datetime.now(timezone.utc).isoformat(),
                "finished_at": None,
                "message": "Embedding job is running",
            }
        )
        logger.info("Starting embedding job")
        result = run_ingestion(settings)
        job_status.update(
            {
                "status": "completed",
                "finished_at": datetime.now(timezone.utc).isoformat(),
                "message": "Embedding job completed successfully",
                "result": result,
            }
        )
        logger.info("Embedding job completed")
        return {"status": "completed", "result": result}
    except Exception as error:
        logger.exception("Embedding job failed")
        job_status.update(
            {
                "status": "failed",
                "finished_at": datetime.now(timezone.utc).isoformat(),
                "message": str(error),
            }
        )
        return {"status": "failed", "message": str(error)}
    finally:
        _job_lock.release()
