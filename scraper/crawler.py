"""
Crawler — takes a list of URLs, fetches them concurrently via Jina,
returns list of {url, content, error} results.
"""
import asyncio
from dataclasses import dataclass, field
from scraper.jina_client import jina_client
from config.settings import settings
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class CrawlResult:
    url: str
    content: str = ""
    error: str = ""
    success: bool = True


async def crawl_url(url: str) -> CrawlResult:
    """Crawl a single URL, catching errors gracefully."""
    try:
        content = await jina_client.read_url(url)
        if not content.strip():
            return CrawlResult(url=url, error="Empty content returned", success=False)
        return CrawlResult(url=url, content=content, success=True)
    except Exception as e:
        logger.error("crawl_failed", url=url, error=str(e))
        return CrawlResult(url=url, error=str(e), success=False)


async def crawl_urls(
    urls: list[str],
    max_concurrent: int = 5,
) -> list[CrawlResult]:
    """
    Crawl multiple URLs concurrently with a semaphore to avoid rate limits.
    Caps total URLs at MAX_PAGES_PER_RUN from settings.
    """
    urls = urls[: settings.max_pages_per_run]
    logger.info("crawl_start", total_urls=len(urls), max_concurrent=max_concurrent)

    semaphore = asyncio.Semaphore(max_concurrent)

    async def bounded_crawl(url: str) -> CrawlResult:
        async with semaphore:
            return await crawl_url(url)

    results = await asyncio.gather(*[bounded_crawl(u) for u in urls])

    success_count = sum(1 for r in results if r.success)
    logger.info("crawl_done", total=len(results), success=success_count)
    return list(results)
