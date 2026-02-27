"""Tests for the extractor layer."""
import pytest
from unittest.mock import AsyncMock, patch
import json
from extractor.extractor import extract_records, _chunk_content, _deduplicate
from extractor.schema_generator import _fallback_schema, schema_to_extraction_guide


# ── Schema generator tests ────────────────────────────────────────────────────

def test_fallback_schema():
    schema = _fallback_schema("job listings")
    assert "dataset_name" in schema
    assert "fields" in schema
    assert len(schema["fields"]) > 0
    field_names = [f["name"] for f in schema["fields"]]
    assert "id" in field_names
    assert "source_url" in field_names


def test_schema_to_extraction_guide():
    schema = _fallback_schema("jobs")
    guide = schema_to_extraction_guide(schema)
    assert isinstance(guide, str)
    assert "id" in guide
    assert "source_url" in guide


# ── Extractor tests ───────────────────────────────────────────────────────────

def test_chunk_content_small():
    """Content smaller than max should not be chunked."""
    content = "Small content"
    chunks = _chunk_content(content, max_chars=1000)
    assert len(chunks) == 1
    assert chunks[0] == content


def test_chunk_content_large():
    """Large content should be split into overlapping chunks."""
    content = "x" * 10000
    chunks = _chunk_content(content, max_chars=3000)
    assert len(chunks) > 1
    # Each chunk should be <= max_chars
    for chunk in chunks:
        assert len(chunk) <= 3000


def test_deduplicate():
    """Should remove exact duplicates based on first 3 fields."""
    records = [
        {"title": "Software Engineer", "dept": "IT", "salary": "80k"},
        {"title": "Software Engineer", "dept": "IT", "salary": "80k"},  # duplicate
        {"title": "Data Analyst", "dept": "Analytics", "salary": "70k"},
    ]
    unique = _deduplicate(records)
    assert len(unique) == 2


@pytest.mark.asyncio
async def test_extract_records():
    """extract_records should call the LLM and return stamped records."""
    fake_records = [
        {"title": "Gov Engineer", "department": "DoT", "location": "DC"}
    ]
    mock_response = json.dumps({"records": fake_records})

    schema = _fallback_schema("government jobs")

    with patch(
        "extractor.extractor.ollama_client.chat",
        return_value=mock_response
    ):
        records = await extract_records(
            content="Some page content about jobs",
            source_url="https://test.gov/jobs",
            schema=schema,
        )

    assert len(records) >= 1
    # Every record should be stamped with metadata
    for r in records:
        assert "id" in r
        assert r["source_url"] == "https://test.gov/jobs"
        assert "scraped_at" in r
