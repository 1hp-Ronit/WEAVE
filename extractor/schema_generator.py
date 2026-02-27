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

SCHEMA_SYSTEM_PROMPT = """You are a data architect. Your job is to design JSON schemas for datasets.

Given a dataset description, output a JSON object with:
- "fields": array of field definitions
- "dataset_name": a snake_case name for this dataset
- "description": one sentence describing the dataset

Each field must have:
- "name": snake_case field name
- "type": one of "string", "number", "boolean", "date", "array"
- "description": what this field contains
- "required": true/false

Output ONLY valid JSON, no explanation, no markdown.
"""

SCHEMA_USER_TEMPLATE = """Design a JSON schema for this dataset:

{prompt}

Think about what structured fields would be most useful for querying and filtering this data.
Include 5-15 fields. Always include: id, source_url, scraped_at.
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
    """Basic fallback schema if LLM fails to generate one."""
    return {
        "dataset_name": "generic_dataset",
        "description": f"Dataset for: {prompt[:80]}",
        "fields": [
            {"name": "id", "type": "string", "description": "Unique record ID", "required": True},
            {"name": "title", "type": "string", "description": "Record title", "required": True},
            {"name": "content", "type": "string", "description": "Main content", "required": False},
            {"name": "source_url", "type": "string", "description": "Source URL", "required": True},
            {"name": "scraped_at", "type": "date", "description": "Scrape timestamp", "required": True},
        ],
    }


def schema_to_extraction_guide(schema: dict) -> str:
    """Convert a schema dict to a human-readable extraction guide for the LLM."""
    fields = schema.get("fields", [])
    lines = []
    for f in fields:
        req = "REQUIRED" if f.get("required") else "optional"
        lines.append(f"  - {f['name']} ({f['type']}, {req}): {f['description']}")
    return "\n".join(lines)
