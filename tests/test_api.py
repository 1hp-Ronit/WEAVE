"""Integration tests for the FastAPI endpoints."""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient


# We patch before importing the app to avoid real DB/Ollama connections
@pytest.fixture
def client():
    with patch("scheduler.refresh_agent.start_scheduler"), \
         patch("scheduler.refresh_agent.stop_scheduler"), \
         patch("extractor.ollama_client.OllamaClient.health_check", return_value=True):
        from api.main import app
        with TestClient(app) as c:
            yield c


def test_root(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.json()["service"] == "Prompt2Dataset"


def test_health(client):
    with patch("api.main.ollama_client.health_check", return_value=True):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert "api" in data
        assert "ollama" in data


def test_list_datasets_empty(client):
    with patch("api.routes.datasets.db_manager.list_datasets", return_value=[]):
        resp = client.get("/datasets")
        assert resp.status_code == 200
        assert resp.json() == []


def test_create_dataset(client):
    mock_dataset = {
        "id": "test-123",
        "name": "test",
        "description": "test",
        "prompt": "test prompt",
        "record_count": 0,
        "source_urls": [],
        "created_at": "2025-01-01T00:00:00+00:00",
        "updated_at": "2025-01-01T00:00:00+00:00",
    }

    with patch("api.routes.datasets.db_manager.create_dataset", return_value=mock_dataset), \
         patch("api.routes.datasets._run_pipeline_background", new_callable=AsyncMock):

        resp = client.post(
            "/datasets/create",
            json={"prompt": "Build a jobs dataset from government sites"}
        )
        assert resp.status_code == 202
        data = resp.json()
        assert "dataset_id" in data
        assert data["status"] == "queued"


def test_create_dataset_short_prompt(client):
    resp = client.post("/datasets/create", json={"prompt": "short"})
    assert resp.status_code == 422  # Validation error


def test_get_dataset_not_found(client):
    with patch("api.routes.datasets.db_manager.get_dataset", return_value=None):
        resp = client.get("/datasets/nonexistent-id")
        assert resp.status_code == 404


def test_search_records(client):
    mock_results = [
        {"record": {"title": "Engineer"}, "score": 0.95, "text_preview": "..."}
    ]

    with patch("api.routes.query.db_manager.get_dataset", return_value={"id": "test-123"}), \
         patch("api.routes.query.db_manager.semantic_search", return_value=mock_results):

        resp = client.get("/datasets/test-123/search?q=engineer")
        assert resp.status_code == 200
        data = resp.json()
        assert "results" in data
        assert len(data["results"]) == 1


def test_get_records_with_filter(client):
    mock_records = [{"id": "1", "title": "Software Engineer", "location": "DC"}]

    with patch("api.routes.query.db_manager.get_dataset", return_value={"id": "test-123"}), \
         patch("api.routes.query.db_manager.get_records", return_value=mock_records), \
         patch("api.routes.query.db_manager.count_records", return_value=1):

        resp = client.get('/datasets/test-123/records?filter={"location":"DC"}')
        assert resp.status_code == 200
        assert len(resp.json()["records"]) == 1
