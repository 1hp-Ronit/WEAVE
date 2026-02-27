"""
Jina AI client — two APIs:
  1. Reader  (r.jina.ai/{url})   → converts any URL to clean markdown
  2. Search  (s.jina.ai/{query}) → finds relevant URLs for a query
"""
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential
from config.settings import settings
from utils.logger import get_logger

logger = get_logger(__name__)

READER_BASE = "https://r.jina.ai"
SEARCH_BASE = "https://s.jina.ai"


class JinaClient:
    def __init__(self):
        self.headers = {
            "Authorization": f"Bearer {settings.jina_api_key}",
            "Accept": "application/json",
            "X-Return-Format": "markdown",   # clean markdown output
        }

    @retry(
        stop=stop_after_attempt(settings.max_scrape_retries),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def read_url(self, url: str) -> str:
        """
        Fetch a URL through Jina Reader and return clean markdown.
        Works on HTML pages, PDFs, and JS-rendered sites.
        """
        logger.info("jina_read", url=url)
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(
                f"{READER_BASE}/{url}",
                headers=self.headers,
            )
            response.raise_for_status()
            # Jina returns JSON with a 'data.content' field
            data = response.json()
            content = data.get("data", {}).get("content", "")
            logger.info("jina_read_done", url=url, chars=len(content))
            return content

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def search(self, query: str, num_results: int = 10) -> list[dict]:
        """
        Use Jina Search to discover relevant URLs for a query.
        Returns list of {url, title, description} dicts.
        """
        logger.info("jina_search", query=query)
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{SEARCH_BASE}/{query}",
                headers={
                    **self.headers,
                    "X-With-Links-Summary": "true",
                },
                params={"count": num_results},
            )
            response.raise_for_status()
            data = response.json()
            results = data.get("data", [])
            logger.info("jina_search_done", query=query, results=len(results))
            return [
                {
                    "url": r.get("url", ""),
                    "title": r.get("title", ""),
                    "description": r.get("description", ""),
                }
                for r in results
                if r.get("url")
            ]


# Module-level singleton
jina_client = JinaClient()
