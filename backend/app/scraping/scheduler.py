"""Scheduled price refresh with APScheduler, started and stopped by the FastAPI lifespan.

Runs inside the API process, so no extra server is needed. Note: run the API with a
single worker, otherwise every worker would start its own scheduler.
"""
import logging
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import get_settings
from app.scraping.pipeline import PipelineBusy, run_pipeline

logger = logging.getLogger("pricebasket.scheduler")

JOB_ID = "price_refresh"
_scheduler: BackgroundScheduler | None = None


def _scheduled_refresh() -> None:
    try:
        run_pipeline()
    except PipelineBusy:
        logger.info("Skipped scheduled refresh: one is already running")


def start_scheduler() -> None:
    global _scheduler
    minutes = get_settings().refresh_interval_minutes
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(_scheduled_refresh, "interval", minutes=minutes, id=JOB_ID,
                       max_instances=1, coalesce=True)
    _scheduler.start()
    logger.info("Price refresh scheduled every %s minutes", minutes)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def next_run_time() -> datetime | None:
    job = _scheduler.get_job(JOB_ID) if _scheduler else None
    return job.next_run_time if job else None
