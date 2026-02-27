"""
Refresh Agent — APScheduler-based background job that keeps datasets fresh.

Every REFRESH_INTERVAL_HOURS, it re-runs the pipeline for every dataset,
discovering new URLs and extracting new records (duplicates are ignored via
INSERT OR IGNORE in SQL and upsert in ChromaDB).
"""
import asyncio
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from database.db_manager import db_manager
from agent.orchestrator import run_pipeline
from config.settings import settings
from utils.logger import get_logger

logger = get_logger(__name__)

scheduler = AsyncIOScheduler()


async def refresh_dataset(dataset_id: str, prompt: str):
    """Re-run the full pipeline for a single dataset."""
    logger.info("refresh_start", dataset_id=dataset_id)
    try:
        final_state = await run_pipeline(prompt=prompt, dataset_id=dataset_id)
        new_records = final_state.get("store_result", {}).get("sql_inserted", 0)
        logger.info("refresh_done", dataset_id=dataset_id, new_records=new_records)
    except Exception as e:
        logger.error("refresh_failed", dataset_id=dataset_id, error=str(e))


async def refresh_all_datasets():
    """Refresh every registered dataset."""
    datasets = db_manager.list_datasets()
    logger.info("refresh_all_start", dataset_count=len(datasets))

    for dataset in datasets:
        await refresh_dataset(dataset["id"], dataset["prompt"])

    logger.info("refresh_all_done", dataset_count=len(datasets))


def start_scheduler():
    """Start the APScheduler background refresh loop."""
    scheduler.add_job(
        func=refresh_all_datasets,
        trigger=IntervalTrigger(hours=settings.refresh_interval_hours),
        id="refresh_all",
        name="Refresh all datasets",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(
        "scheduler_started",
        interval_hours=settings.refresh_interval_hours,
    )


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown()
        logger.info("scheduler_stopped")
