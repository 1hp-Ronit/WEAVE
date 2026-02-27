"""
DB Manager — unified interface over SQL + Vector stores.
The rest of the app only talks to this, never directly to sql_store or vector_store.
"""
from database.sql_store import sql_store
from database.vector_store import vector_store
from utils.logger import get_logger

logger = get_logger(__name__)


class DBManager:
    # ── Dataset lifecycle ─────────────────────────────────────────────────────

    def create_dataset(self, dataset_id: str, name: str, description: str,
                       prompt: str, schema: dict) -> dict:
        """Register dataset metadata and create its SQL table."""
        dataset = sql_store.register_dataset(
            dataset_id, name, description, prompt, schema
        )
        sql_store.create_records_table(dataset_id, schema)
        return dataset

    def get_dataset(self, dataset_id: str) -> dict | None:
        return sql_store.get_dataset(dataset_id)

    def list_datasets(self) -> list[dict]:
        return sql_store.list_datasets()

    def delete_dataset(self, dataset_id: str):
        sql_store.delete_dataset(dataset_id)
        vector_store.delete_collection(dataset_id)

    # ── Record ingestion ──────────────────────────────────────────────────────

    def store_records(self, dataset_id: str, records: list[dict]) -> dict:
        """Store records in both SQL (structured) and ChromaDB (semantic)."""
        if not records:
            return {"sql_inserted": 0, "vector_inserted": 0}

        sql_count = sql_store.insert_records(dataset_id, records)
        vec_count = vector_store.add_records(dataset_id, records)

        # Update dataset stats
        total = sql_store.count_records(dataset_id)
        dataset = sql_store.get_dataset(dataset_id)
        existing_urls = dataset.get("source_urls", []) if dataset else []
        new_urls = list({r.get("source_url", "") for r in records} - set(existing_urls))
        sql_store.update_dataset_stats(dataset_id, total, existing_urls + new_urls)

        logger.info("records_stored", dataset_id=dataset_id, sql=sql_count, vector=vec_count)
        return {"sql_inserted": sql_count, "vector_inserted": vec_count}

    # ── Querying ──────────────────────────────────────────────────────────────

    def get_records(self, dataset_id: str, limit: int = 50,
                    offset: int = 0, filters: dict | None = None) -> list[dict]:
        """SQL-based structured retrieval with optional filters."""
        return sql_store.get_records(dataset_id, limit, offset, filters)

    def semantic_search(self, dataset_id: str, query: str,
                        n_results: int = 10) -> list[dict]:
        """Semantic similarity search via ChromaDB embeddings."""
        return vector_store.search(dataset_id, query, n_results)

    def count_records(self, dataset_id: str) -> int:
        return sql_store.count_records(dataset_id)


# Singleton
db_manager = DBManager()
