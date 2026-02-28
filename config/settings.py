from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Jina AI
    jina_api_key: str = Field(..., description="Jina AI API key")

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"  # match whatever `ollama list` shows
    # Timeout in seconds for a single LLM call.
    # phi3:mini on CPU averages ~30-60s per response — 180s is plenty.
    ollama_timeout: float = 400.0

    # Database
    sqlite_db_path: str = "./data/prompt2dataset.db"
    chroma_db_path: str = "./data/chromadb"

    # Scheduler
    refresh_interval_hours: int = 24

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    log_level: str = "INFO"

    # Agent
    max_pages_per_run: int = 20
    max_scrape_retries: int = 3


# Singleton — import this everywhere
settings = Settings()
