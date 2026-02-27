"""
FastAPI app — entrypoint for the Prompt2Dataset REST API.
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routes import datasets, query
from scheduler.refresh_agent import start_scheduler, stop_scheduler
from extractor.ollama_client import ollama_client
from config.settings import settings
from utils.logger import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    # Startup
    logger.info("app_startup")

    # Check Ollama is reachable
    healthy = await ollama_client.health_check()
    if not healthy:
        logger.warning(
            "ollama_not_ready",
            hint=f"Run: ollama pull {settings.ollama_model}",
        )

    # Start background scheduler
    start_scheduler()
    logger.info("app_ready", port=settings.api_port)

    yield

    # Shutdown
    stop_scheduler()
    logger.info("app_shutdown")


app = FastAPI(
    title="Prompt2Dataset",
    description=(
        "Turn a single prompt into a live, queryable, self-updating dataset. "
        "Powered by Jina AI + Ollama/Qwen + ChromaDB + SQLite."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow all origins for development; restrict in production
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(datasets.router)
app.include_router(query.router)


@app.get("/", tags=["health"])
async def root():
    return {
        "service": "Prompt2Dataset",
        "version": "1.0.0",
        "docs": "/docs",
        "status": "running",
    }


@app.get("/health", tags=["health"])
async def health():
    ollama_ok = await ollama_client.health_check()
    return {
        "api": "ok",
        "ollama": "ok" if ollama_ok else "unavailable",
        "model": settings.ollama_model,
    }
