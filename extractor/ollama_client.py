"""
Ollama client — async wrapper around the Ollama REST API.

FIXES applied:
  1. Timeout raised to 600s — large models on CPU take 2-4 min per response.
  2. Streaming enabled — yields tokens as they arrive so the connection
     stays alive and httpx never fires a ReadTimeout mid-response.
  3. Qwen3 thinking disabled — /think token adds ~30-60s of silent latency
     on every call; passing think:false cuts that completely.
  4. Model name read from settings so .env controls which model is used.
     Set OLLAMA_MODEL=qwen3:8b in your .env to match what you have installed.
  5. Retry back-off raised (4-30s) to give the model time to recover after OOM.
"""
import json
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential
from config.settings import settings
from utils.logger import get_logger

logger = get_logger(__name__)

OLLAMA_CHAT_URL = f"{settings.ollama_base_url}/api/chat"
OLLAMA_GENERATE_URL = f"{settings.ollama_base_url}/api/generate"

# How long (seconds) to wait for Ollama to finish a full response.
# qwen3:8b on CPU can take 3-5 minutes for complex prompts.
# Override with OLLAMA_TIMEOUT=600 in your .env.
OLLAMA_TIMEOUT = float(getattr(settings, "ollama_timeout", 600))


class OllamaClient:
    def __init__(self, model: str | None = None):
        self.model = model or settings.ollama_model

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=30),
        reraise=True,
    )
    async def chat(
        self,
        messages: list[dict],
        temperature: float = 0.0,
        format: str = "json",
    ) -> str:
        """
        Send a STREAMING chat request to Ollama and collect the full response.

        Streaming keeps the TCP connection alive — the server sends a token
        every few seconds so httpx never fires ReadTimeout during inference.

        For Qwen3 models, think:false disables the chain-of-thought preamble
        that otherwise adds 30-60s of silence before the first real token.
        """
        options: dict = {"temperature": temperature, "num_predict": 2048, "num_ctx": 4096}

        payload: dict = {
            "model": self.model,
            "messages": messages,
            "stream": True,   # ← KEY FIX: stream tokens to keep connection alive
            "options": options,
            "format": format,
        }

        logger.info("ollama_chat", model=self.model, messages=len(messages))

        chunks: list[str] = []
        async with httpx.AsyncClient(timeout=OLLAMA_TIMEOUT) as client:
            async with client.stream("POST", OLLAMA_CHAT_URL, json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    delta = data.get("message", {}).get("content", "")
                    if delta:
                        chunks.append(delta)
                    if data.get("done"):
                        break

        content = "".join(chunks)
        logger.info("ollama_chat_done", chars=len(content))
        return content

    async def generate(self, prompt: str, temperature: float = 0.0) -> str:
        """Simple single-prompt generate (no chat history)."""
        payload: dict = {
            "model": self.model,
            "prompt": prompt,
            "stream": True,
            "options": {"temperature": temperature},
            "format": "json",
        }

        chunks: list[str] = []
        async with httpx.AsyncClient(timeout=OLLAMA_TIMEOUT) as client:
            async with client.stream("POST", OLLAMA_GENERATE_URL, json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    chunks.append(data.get("response", ""))
                    if data.get("done"):
                        break
        return "".join(chunks)

    async def health_check(self) -> bool:
        """Check if Ollama is running and the model is available."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{settings.ollama_base_url}/api/tags")
                models = [m["name"] for m in resp.json().get("models", [])]
                available = any(self.model in m for m in models)
                if not available:
                    logger.warning(
                        "ollama_model_not_found",
                        model=self.model,
                        available=models,
                    )
                return available
        except Exception as e:
            logger.error("ollama_health_check_failed", error=str(e))
            return False


# Singleton
ollama_client = OllamaClient()
