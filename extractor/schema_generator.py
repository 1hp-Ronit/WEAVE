"""
Schema Generator — takes a natural language prompt and uses the LLM
to auto-design a JSON schema appropriate for that dataset.

Example:
  prompt = "job listings from government sites"
  → {
      "job_title": {"type": "string", "description": "..."},
      "department": {"type": "string", "description": "..."},
      ...
    }
"""
import json
from extractor.ollama_client import ollama_client
from utils.logger import get_logger

logger = get_logger(__name__)

SCHEMA_SYSTEM_PROMPT = """You are a data architect. Output ONLY valid JSON with no explanation or markdown.

Output this exact structure:
{
  "dataset_name": "snake_case_name",
  "description": "one sentence description",
  "fields": [
    {"name": "field_name", "type": "string", "description": "short description", "required": true}
  ]
}

Rules:
- Types: string, number, boolean, date only
- 6-10 fields total
- Always include: id, source_url, scraped_at
- Output must be complete, valid, parseable JSON
"""

SCHEMA_USER_TEMPLATE = """Design a JSON schema for this dataset: {prompt}

Include the 6-8 most useful fields for querying and filtering this data, plus id, source_url, scraped_at.
Output complete valid JSON only. No explanation, no markdown.
"""


async def generate_schema(prompt: str) -> dict:
    """
    Use Ollama to auto-generate a dataset schema from a natural language prompt.
    Returns a dict with 'dataset_name', 'description', 'fields'.
    """
    logger.info("generating_schema", prompt=prompt[:100])

    messages = [
        {"role": "system", "content": SCHEMA_SYSTEM_PROMPT},
        {"role": "user", "content": SCHEMA_USER_TEMPLATE.format(prompt=prompt)},
    ]

    raw = await ollama_client.chat(messages, temperature=0.1, format="json")

    try:
        schema = json.loads(raw)
        logger.info(
            "schema_generated",
            dataset_name=schema.get("dataset_name"),
            fields=len(schema.get("fields", [])),
        )
        return schema
    except json.JSONDecodeError as e:
        logger.error("schema_parse_failed", error=str(e), raw=raw[:200])
        # Return a safe fallback schema
        return _fallback_schema(prompt)


def _fallback_schema(prompt: str) -> dict:
    """Keyword-aware fallback schema if LLM fails to generate one."""
    p = prompt.lower()

    if any(w in p for w in ["job", "career", "vacancy", "recruit", "employ", "hiring"]):
        name = "job_listings"
        fields = [
            {"name": "id", "type": "string", "description": "Unique ID", "required": True},
            {"name": "job_title", "type": "string", "description": "Job title", "required": True},
            {"name": "department", "type": "string", "description": "Department or agency", "required": False},
            {"name": "location", "type": "string", "description": "Job location", "required": False},
            {"name": "salary", "type": "string", "description": "Salary or pay grade", "required": False},
            {"name": "deadline", "type": "string", "description": "Application deadline", "required": False},
            {"name": "source_url", "type": "string", "description": "Source URL", "required": True},
            {"name": "scraped_at", "type": "date", "description": "Scrape timestamp", "required": True},
        ]
    elif any(w in p for w in ["news", "article", "press", "media"]):
        name = "news_articles"
        fields = [
            {"name": "id", "type": "string", "description": "Unique ID", "required": True},
            {"name": "headline", "type": "string", "description": "Article headline", "required": True},
            {"name": "summary", "type": "string", "description": "Article summary", "required": False},
            {"name": "published_date", "type": "date", "description": "Publication date", "required": False},
            {"name": "author", "type": "string", "description": "Author name", "required": False},
            {"name": "source_url", "type": "string", "description": "Source URL", "required": True},
            {"name": "scraped_at", "type": "date", "description": "Scrape timestamp", "required": True},
        ]
    elif any(w in p for w in ["product", "price", "shop", "store", "ecommerce"]):
        name = "products"
        fields = [
            {"name": "id", "type": "string", "description": "Unique ID", "required": True},
            {"name": "product_name", "type": "string", "description": "Product name", "required": True},
            {"name": "price", "type": "number", "description": "Product price", "required": False},
            {"name": "category", "type": "string", "description": "Product category", "required": False},
            {"name": "description", "type": "string", "description": "Product description", "required": False},
            {"name": "source_url", "type": "string", "description": "Source URL", "required": True},
            {"name": "scraped_at", "type": "date", "description": "Scrape timestamp", "required": True},
        ]
    else:
        name = "dataset"
        fields = [
            {"name": "id", "type": "string", "description": "Unique ID", "required": True},
            {"name": "title", "type": "string", "description": "Record title", "required": True},
            {"name": "description", "type": "string", "description": "Details", "required": False},
            {"name": "date", "type": "date", "description": "Relevant date", "required": False},
            {"name": "source_url", "type": "string", "description": "Source URL", "required": True},
            {"name": "scraped_at", "type": "date", "description": "Scrape timestamp", "required": True},
        ]

    return {
        "dataset_name": name,
        "description": f"Dataset for: {prompt[:80]}",
        "fields": fields,
    }


def schema_to_extraction_guide(schema: dict) -> str:
    """Convert a schema dict to a human-readable extraction guide for the LLM."""
    fields = schema.get("fields", [])
    lines = []
    for f in fields:
        req = "REQUIRED" if f.get("required") else "optional"
        lines.append(f"  - {f['name']} ({f['type']}, {req}): {f['description']}")
    return "\n".join(lines)
