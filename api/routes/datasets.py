"""
/datasets — create, list, get, delete datasets and trigger manual refresh.
"""
import asyncio
import traceback
import uuid
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
from database.db_manager import db_manager
from agent.orchestrator import run_pipeline
from utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/datasets", tags=["datasets"])


# ── Request / Response models ─────────────────────────────────────────────────

class CreateDatasetRequest(BaseModel):
    prompt: str = Field(
        ...,
        min_length=10,
        description="Natural language description of the dataset to build",
        example="Build a job listings dataset from US government employment sites",
    )


class DatasetResponse(BaseModel):
    id: str
    name: str
    description: str
    prompt: str
    record_count: int
    source_urls: list[str]
    created_at: str
    updated_at: str


class CreateDatasetResponse(BaseModel):
    dataset_id: str
    status: str
    message: str


# ── In-memory job tracker ─────────────────────────────────────────────────────
_running_jobs: dict[str, dict] = {}


async def _run_pipeline_background(dataset_id: str, prompt: str):
    _running_jobs[dataset_id] = {"status": "running", "error": None}
    try:
        logger.info("pipeline_background_start", dataset_id=dataset_id)
        final_state = await run_pipeline(prompt=prompt, dataset_id=dataset_id)
        status = final_state.get("status", "done")
        records = final_state.get("store_result", {}).get("sql_inserted", 0)
        error_msg = final_state.get("error") or None

        logger.info("pipeline_background_done",
                    dataset_id=dataset_id, status=status, records=records)

        _running_jobs[dataset_id] = {
            "status": status,
            "records_added": records,
            "error": error_msg,
        }
    except Exception as e:
        full_traceback = traceback.format_exc()
        error_msg = f"{type(e).__name__}: {str(e)}"
        logger.error("pipeline_background_error",
                     dataset_id=dataset_id,
                     error=error_msg,
                     traceback=full_traceback)
        print(f"\n\n===== PIPELINE ERROR =====\n{full_traceback}\n==========================\n")
        _running_jobs[dataset_id] = {"status": "error", "error": error_msg}


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/create", response_model=CreateDatasetResponse, status_code=202)
async def create_dataset(
    body: CreateDatasetRequest,
    background_tasks: BackgroundTasks,
):
    """
    Kick off the Meta-Agent pipeline to build a new dataset from a prompt.
    Returns immediately with a dataset_id — use GET /datasets/{id}/status to poll.
    """
    dataset_id = str(uuid.uuid4())

    # Pre-register the dataset so it's immediately visible
    placeholder_schema = {
        "dataset_name": "building...",
        "description": body.prompt[:80],
        "fields": [],
    }
    db_manager.create_dataset(
        dataset_id=dataset_id,
        name="Building dataset...",
        description=body.prompt[:200],
        prompt=body.prompt,
        schema=placeholder_schema,
    )

    # Use asyncio.create_task for proper async background execution
    asyncio.create_task(
        _run_pipeline_background(dataset_id, body.prompt)
    )

    logger.info("dataset_creation_queued", dataset_id=dataset_id)
    return CreateDatasetResponse(
        dataset_id=dataset_id,
        status="queued",
        message=f"Pipeline started. Poll GET /datasets/{dataset_id}/status for updates.",
    )


@router.get("/{dataset_id}/status")
async def get_status(dataset_id: str):
    """Check the pipeline status for a dataset being built."""
    dataset = db_manager.get_dataset(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    job = _running_jobs.get(dataset_id, {})
    record_count = db_manager.count_records(dataset_id)

    return {
        "dataset_id": dataset_id,
        "pipeline_status": job.get("status", "unknown"),
        "records_in_db": record_count,
        "error": job.get("error"),
    }


@router.get("", response_model=list[DatasetResponse])
async def list_datasets():
    """List all registered datasets."""
    return db_manager.list_datasets()


@router.get("/{dataset_id}", response_model=DatasetResponse)
async def get_dataset(dataset_id: str):
    """Get metadata for a specific dataset."""
    dataset = db_manager.get_dataset(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return dataset


@router.post("/{dataset_id}/refresh", status_code=202)
async def refresh_dataset(dataset_id: str, background_tasks: BackgroundTasks):
    """Manually trigger a data refresh for an existing dataset."""
    dataset = db_manager.get_dataset(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    asyncio.create_task(
        _run_pipeline_background(dataset_id, dataset["prompt"])
    )

    return {"message": f"Refresh started for dataset {dataset_id}"}


@router.delete("/{dataset_id}", status_code=204)
async def delete_dataset(dataset_id: str):
    """Delete a dataset and all its records (SQL + Vector)."""
    dataset = db_manager.get_dataset(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    db_manager.delete_dataset(dataset_id)
