"""
Orchestrator — LangGraph-based Meta-Agent.

Graph flow:
  plan → discover_urls → crawl → extract → store → END
"""
import asyncio
import traceback
import uuid
from langgraph.graph import StateGraph, END
from agent.state import AgentState
from agent.planner import plan
from scraper.jina_client import jina_client
from scraper.crawler import crawl_urls
from extractor.extractor import extract_records
from database.db_manager import db_manager
from utils.logger import get_logger

logger = get_logger(__name__)


# ── Node: Discover URLs ───────────────────────────────────────────────────────

# Domains that never contain useful structured data
BLOCKLIST = {
    "news.ycombinator.com", "reddit.com", "twitter.com", "facebook.com",
    "linkedin.com", "youtube.com", "wikipedia.org", "academia.edu",
    "researchgate.net", "medium.com", "quora.com", "stackoverflow.com",
    "github.com", "slideshare.net", "scribd.com", "amazon.com",
    "ebay.com", "etsy.com", "yelp.com", "tripadvisor.com",
}

def _is_valid_url(url: str, prompt: str) -> bool:
    """Filter out irrelevant URLs based on blocklist and basic relevance."""
    from urllib.parse import urlparse
    try:
        domain = urlparse(url).netloc.lower().replace("www.", "")
        # Block known junk domains
        if any(blocked in domain for blocked in BLOCKLIST):
            return False
        # Block PDF files — often scanned images with no extractable text
        if url.lower().endswith(".pdf"):
            return False
        return True
    except Exception:
        return False


async def discover_urls(state: AgentState) -> dict:
    queries = state["search_queries"]
    prompt = state["prompt"]
    logger.info("discovering_urls", query_count=len(queries))

    search_tasks = [jina_client.search(q, num_results=5) for q in queries]
    results = await asyncio.gather(*search_tasks, return_exceptions=True)

    urls = []
    rejected = []
    for result in results:
        if isinstance(result, Exception):
            logger.warning("search_failed", error=str(result))
            continue
        for item in result:
            url = item.get("url")
            if not url:
                continue
            if url in urls:
                continue
            if _is_valid_url(url, prompt):
                urls.append(url)
            else:
                rejected.append(url)

    logger.info("urls_discovered", count=len(urls), rejected=len(rejected), urls=urls[:3])
    return {"discovered_urls": urls, "status": "scraping"}


# ── Node: Crawl ───────────────────────────────────────────────────────────────

async def crawl(state: AgentState) -> dict:
    urls = state["discovered_urls"]
    if not urls:
        logger.warning("no_urls_to_crawl")
        return {"crawl_results": [], "status": "error", "error": "No URLs discovered"}

    results = await crawl_urls(urls, max_concurrent=3)

    crawl_results = [
        {
            "url": r.url,
            "content": r.content,
            "success": r.success,
            "error": r.error,
        }
        for r in results
    ]

    success_count = sum(1 for r in crawl_results if r["success"])
    logger.info("crawl_complete", total=len(crawl_results), success=success_count)

    if success_count == 0:
        return {
            "crawl_results": crawl_results,
            "status": "error",
            "error": "All URLs failed to crawl",
        }

    return {"crawl_results": crawl_results, "status": "extracting"}


# ── Node: Extract ─────────────────────────────────────────────────────────────

async def extract(state: AgentState) -> dict:
    schema = state["schema"]
    crawl_results = state["crawl_results"]
    successful = [r for r in crawl_results if r["success"] and r["content"]]

    logger.info("extracting", pages=len(successful))

    semaphore = asyncio.Semaphore(2)

    async def bounded_extract(result: dict) -> list[dict]:
        async with semaphore:
            try:
                records = await extract_records(
                    content=result["content"],
                    source_url=result["url"],
                    schema=schema,
                )
                logger.info("page_extracted", url=result["url"], records=len(records))
                return records
            except Exception as e:
                logger.error("page_extraction_failed", url=result["url"], error=str(e))
                return []

    tasks = [bounded_extract(r) for r in successful]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    all_records = []
    for result in results:
        if isinstance(result, Exception):
            logger.warning("extraction_error", error=str(result))
            continue
        all_records.extend(result)

    logger.info("extraction_complete", total_records=len(all_records))
    return {"all_records": all_records, "status": "storing"}


# ── Node: Store ───────────────────────────────────────────────────────────────

async def store(state: AgentState) -> dict:
    dataset_id = state["dataset_id"]
    records = state.get("all_records", [])
    schema = state["schema"]

    logger.info("storing_records", dataset_id=dataset_id, count=len(records))

    # Update the dataset with the real schema now that we have it
    from database.sql_store import sql_store
    sql_store.create_records_table(dataset_id, schema)

    # Update dataset name/description from real schema
    now = __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()
    sql_store.conn.execute("""
        UPDATE _datasets SET name=?, description=?, schema_json=?, updated_at=?
        WHERE id=?
    """, (
        schema.get("dataset_name", "dataset"),
        schema.get("description", ""),
        __import__('json').dumps(schema),
        now,
        dataset_id,
    ))
    sql_store.conn.commit()

    result = db_manager.store_records(dataset_id, records)
    logger.info("store_complete", dataset_id=dataset_id, **result)

    return {"store_result": result, "status": "done"}


# ── Edge routing ──────────────────────────────────────────────────────────────

def route_after_crawl(state: AgentState) -> str:
    if state.get("status") == "error":
        return END
    return "extract"


# ── Build the graph ───────────────────────────────────────────────────────────

def build_agent_graph():
    graph = StateGraph(AgentState)

    graph.add_node("plan", plan)
    graph.add_node("discover_urls", discover_urls)
    graph.add_node("crawl", crawl)
    graph.add_node("extract", extract)
    graph.add_node("store", store)

    graph.set_entry_point("plan")
    graph.add_edge("plan", "discover_urls")
    graph.add_edge("discover_urls", "crawl")
    graph.add_conditional_edges(
        "crawl", route_after_crawl, {"extract": "extract", END: END}
    )
    graph.add_edge("extract", "store")
    graph.add_edge("store", END)

    return graph.compile()


# ── Public API ────────────────────────────────────────────────────────────────

async def run_pipeline(prompt: str, dataset_id: str | None = None) -> dict:
    if dataset_id is None:
        dataset_id = str(uuid.uuid4())

    initial_state: AgentState = {
        "prompt": prompt,
        "dataset_id": dataset_id,
        "search_queries": [],
        "schema": {},
        "discovered_urls": [],
        "crawl_results": [],
        "all_records": [],
        "store_result": {},
        "error": "",
        "status": "planning",
    }

    logger.info("pipeline_start", dataset_id=dataset_id, prompt=prompt[:100])

    try:
        app = build_agent_graph()
        final_state = await app.ainvoke(initial_state)
    except Exception as e:
        tb = traceback.format_exc()
        logger.error("pipeline_exception", error=str(e), traceback=tb)
        print(f"\n===== PIPELINE EXCEPTION =====\n{tb}\n==============================\n")
        initial_state["status"] = "error"
        initial_state["error"] = f"{type(e).__name__}: {str(e)}"
        return initial_state

    logger.info(
        "pipeline_done",
        dataset_id=dataset_id,
        status=final_state.get("status"),
        records=final_state.get("store_result", {}).get("sql_inserted", 0),
    )

    return final_state
