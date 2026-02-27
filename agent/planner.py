"""
Planner — takes a natural language prompt and:
1. Generates targeted search queries to find relevant data sources
2. Generates the JSON schema for the dataset

This is the "brain" that turns intent into a concrete plan.
"""
import json
from extractor.ollama_client import ollama_client
from extractor.schema_generator import generate_schema
from utils.logger import get_logger

logger = get_logger(__name__)

PLANNER_SYSTEM = """You are a data research strategist.
Given a dataset goal, generate optimal web search queries to find the best data sources.

Focus on:
- Official government websites (.gov, .gov.in, data.gov, etc.)
- Official organizational portals
- Open data platforms
- Structured data pages (not news or opinion)

Output ONLY valid JSON, no markdown.
"""

PLANNER_USER = """Goal: {prompt}

Generate 5-8 specific search queries to find high-quality data sources for this goal.
Prefer government and official sources.

Return JSON: {{"queries": ["query1", "query2", ...]}}
"""


async def plan(state: dict) -> dict:
    """
    LangGraph node: generates search queries and schema from the prompt.
    """
    prompt = state["prompt"]
    logger.info("planning", prompt=prompt[:100])

    # Generate search queries
    messages = [
        {"role": "system", "content": PLANNER_SYSTEM},
        {"role": "user", "content": PLANNER_USER.format(prompt=prompt)},
    ]
    raw = await ollama_client.chat(messages, temperature=0.2, format="json")

    try:
        parsed = json.loads(raw)
        queries = parsed.get("queries", [])
    except json.JSONDecodeError:
        logger.warning("planner_parse_failed", raw=raw[:200])
        queries = [prompt]  # Fallback: use the prompt itself as a query

    # Generate schema
    schema = await generate_schema(prompt)

    logger.info("planning_done", queries=len(queries), schema_fields=len(schema.get("fields", [])))

    return {
        "search_queries": queries,
        "schema": schema,
        "status": "scraping",
    }
