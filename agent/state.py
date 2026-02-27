"""
Agent State — typed state object passed between LangGraph nodes.
Every node reads from and writes to this state.
"""
from typing import TypedDict, Annotated
from operator import add


class AgentState(TypedDict):
    # Input
    prompt: str
    dataset_id: str

    # Planning outputs
    search_queries: list[str]       # Generated search queries
    schema: dict                    # Auto-generated JSON schema

    # Scraping outputs
    discovered_urls: list[str]      # URLs found via Jina Search
    crawl_results: list[dict]       # [{url, content, success}]

    # Extraction outputs
    all_records: Annotated[list[dict], add]  # Accumulated across all pages

    # Final outputs
    store_result: dict              # {sql_inserted, vector_inserted}
    error: str                      # Any fatal error message

    # Control flow
    status: str                     # "planning" | "scraping" | "extracting" | "storing" | "done" | "error"
