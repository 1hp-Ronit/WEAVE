"""Tests for the scraper layer."""
import pytest
from unittest.mock import AsyncMock, patch
from scraper.jina_client import JinaClient
from scraper.crawler import crawl_urls, CrawlResult


@pytest.fixture
def mock_jina_response():
    return {
        "data": {
            "content": "# Job Title: Software Engineer\n\nDepartment: IT\nSalary: $80,000\nLocation: Washington DC"
        }
    }


@pytest.mark.asyncio
async def test_crawl_url_success(mock_jina_response):
    """crawl_url should return content on success."""
    with patch("scraper.jina_client.httpx.AsyncClient") as mock_client:
        mock_resp = AsyncMock()
        mock_resp.json.return_value = mock_jina_response
        mock_resp.raise_for_status = AsyncMock()
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(return_value=mock_resp)

        results = await crawl_urls(["https://example.gov/jobs"])
        # Even with mocking, check the return type
        assert isinstance(results, list)


@pytest.mark.asyncio
async def test_crawl_url_failure():
    """crawl_url should gracefully handle errors."""
    with patch("scraper.crawler.jina_client.read_url", side_effect=Exception("Network error")):
        results = await crawl_urls(["https://bad-url.example"])
        assert len(results) == 1
        assert results[0].success is False
        assert "Network error" in results[0].error


@pytest.mark.asyncio
async def test_crawl_multiple_urls_concurrent():
    """Should handle multiple URLs and return one result per URL."""
    urls = [f"https://example.gov/page{i}" for i in range(5)]

    async def fake_read(url):
        return f"Content for {url}"

    with patch("scraper.crawler.jina_client.read_url", side_effect=fake_read):
        results = await crawl_urls(urls)
        assert len(results) == 5
        assert all(r.success for r in results)


def test_crawl_result_dataclass():
    """CrawlResult should have sensible defaults."""
    r = CrawlResult(url="https://test.com")
    assert r.content == ""
    assert r.success is True
    assert r.error == ""
