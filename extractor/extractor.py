"""
Extractor — takes raw markdown content from Jina and a schema,
then uses Ollama/Qwen to extract structured JSON records.

A single page might yield 0, 1, or many records (e.g. a page with
10 job listings → 10 records).
"""
import json
import uuid
from datetime import datetime, timezone
from extractor.ollama_client import ollama_client
from extractor.schema_generator import schema_to_extraction_guide
from utils.logger import get_logger

logger = get_logger(__name__)

EXTRACT_SYSTEM_PROMPT = """You are a precise data extraction engine.
Extract ALL records from the provided content and return them as structured JSON.

Rules:
1. Output ONLY a JSON object with a "records" array.
2. Each record must follow the schema fields provided.
3. If a field value is not found, use null.
4. Extract EVERY record you can find — do not skip any.
5. No explanation, no markdown, just JSON.
"""

EXTRACT_USER_TEMPLATE = """Extract all records from this content.

SCHEMA FIELDS TO EXTRACT:
{field_guide}

CONTENT (from {source_url}):
---
{content}
---

Return ONLY complete valid JSON - max 5 records:
{{"records": [{{...}}, {{...}}]}}
If no records: {{"records": []}}
IMPORTANT: JSON must be complete and valid. Include all schema fields.
"""

# qwen2.5:7b handles larger context well
MAX_CONTENT_CHARS = 6000
MAX_CHUNKS_PER_PAGE = 5  # process more chunks per page


async def extract_records(
    content: str,
    source_url: str,
    schema: dict,
) -> list[dict]:
    """
    Extract structured records from raw markdown content.
    Chunks large content and merges results.
    """
    field_guide = schema_to_extraction_guide(schema)
    chunks = _chunk_content(content, MAX_CONTENT_CHARS)

    logger.info(
        "extracting_records",
        source_url=source_url,
        chunks=len(chunks),
        content_len=len(content),
    )

    all_records = []
    for i, chunk in enumerate(chunks[:MAX_CHUNKS_PER_PAGE]):
        records = await _extract_chunk(chunk, source_url, field_guide)
        all_records.extend(records)
        logger.info(f"chunk_{i+1}_done", records_found=len(records))
    if len(chunks) > MAX_CHUNKS_PER_PAGE:
        logger.info("chunks_capped", total=len(chunks), processed=MAX_CHUNKS_PER_PAGE, url=source_url)

    # Deduplicate by title/content similarity (simple hash-based)
    unique_records = _deduplicate(all_records)

    # Stamp each record with metadata
    scraped_at = datetime.now(timezone.utc).isoformat()
    for record in unique_records:
        record.setdefault("id", str(uuid.uuid4()))
        record["source_url"] = source_url
        record["scraped_at"] = scraped_at

    logger.info("extraction_done", total_records=len(unique_records))
    return unique_records


async def _extract_chunk(
    content_chunk: str,
    source_url: str,
    field_guide: str,
) -> list[dict]:
    """Extract records from a single content chunk."""
    messages = [
        {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": EXTRACT_USER_TEMPLATE.format(
                field_guide=field_guide,
                source_url=source_url,
                content=content_chunk,
            ),
        },
    ]

    try:
        raw = await ollama_client.chat(messages, temperature=0.0, format="json")
        parsed = json.loads(raw)
        records = parsed.get("records", [])
        if not isinstance(records, list):
            return []
        return [r for r in records if isinstance(r, dict)]
    except (json.JSONDecodeError, KeyError) as e:
        logger.error("extraction_parse_failed", error=str(e))
        return []


def _chunk_content(content: str, max_chars: int) -> list[str]:
    """Split content into overlapping chunks to avoid cutting mid-record."""
    if len(content) <= max_chars:
        return [content]

    chunks = []
    overlap = 500  # chars of overlap to catch records split across chunks
    start = 0
    while start < len(content):
        end = start + max_chars
        chunk = content[start:end]
        chunks.append(chunk)
        start = end - overlap
    return chunks


def _deduplicate(records: list[dict]) -> list[dict]:
    """Remove duplicate records based on a content fingerprint."""
    seen = set()
    unique = []
    for record in records:
        # Fingerprint: first 3 field values concatenated
        vals = list(record.values())[:3]
        fingerprint = "|".join(str(v) for v in vals if v)
        if fingerprint and fingerprint not in seen:
            seen.add(fingerprint)
            unique.append(record)
    return unique
