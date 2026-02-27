"""
/datasets/{id}/records — paginated SQL retrieval with filters
/datasets/{id}/search  — semantic search via ChromaDB
"""
from fastapi import APIRouter, HTTPException, Query
from database.db_manager import db_manager
from utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/datasets", tags=["query"])


@router.get("/{dataset_id}/records")
async def get_records(
    dataset_id: str,
    limit: int = Query(default=50, ge=1, le=500, description="Max records to return"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    filter: str | None = Query(
        default=None,
        description='JSON string of field filters, e.g. {"location": "New York"}',
    ),
):
    """
    Retrieve records from the SQL store with optional field filters.
    Supports pagination via limit/offset.

    Example:
        GET /datasets/abc123/records?limit=20&offset=0&filter={"location":"remote"}
    """
    dataset = db_manager.get_dataset(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    filters = None
    if filter:
        import json
        try:
            filters = json.loads(filter)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid filter JSON")

    records = db_manager.get_records(dataset_id, limit=limit, offset=offset, filters=filters)
    total = db_manager.count_records(dataset_id)

    return {
        "dataset_id": dataset_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "records": records,
    }


@router.get("/{dataset_id}/search")
async def search_records(
    dataset_id: str,
    q: str = Query(..., min_length=2, description="Natural language search query"),
    n: int = Query(default=10, ge=1, le=100, description="Number of results"),
):
    """
    Semantic search across dataset records using vector similarity.
    Returns records ranked by relevance to the query.

    Example:
        GET /datasets/abc123/search?q=remote+software+engineer&n=10
    """
    dataset = db_manager.get_dataset(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    results = db_manager.semantic_search(dataset_id, query=q, n_results=n)

    return {
        "dataset_id": dataset_id,
        "query": q,
        "results": results,
    }


@router.get("/{dataset_id}/schema")
async def get_schema(dataset_id: str):
    """Return the auto-generated schema for this dataset."""
    dataset = db_manager.get_dataset(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return {
        "dataset_id": dataset_id,
        "schema": dataset.get("schema", {}),
    }
