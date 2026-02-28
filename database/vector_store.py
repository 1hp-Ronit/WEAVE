"""
Vector Store — ChromaDB-backed semantic search.

Each dataset gets its own ChromaDB collection.
Records are embedded using sentence-transformers (runs locally, no API needed).
"""
import json
from pathlib import Path
import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer
from config.settings import settings
from utils.logger import get_logger

logger = get_logger(__name__)

# Lightweight model — runs fast on CPU, good quality
EMBEDDING_MODEL = "all-MiniLM-L6-v2"


class VectorStore:
    def __init__(self):
        db_path = Path(settings.chroma_db_path)
        db_path.mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(
            path=str(db_path),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.embedder = SentenceTransformer(EMBEDDING_MODEL)
        logger.info("vector_store_init", model=EMBEDDING_MODEL)

    def _collection_name(self, dataset_id: str) -> str:
        # ChromaDB collection names: alphanumeric + dashes, 3-63 chars
        return f"ds{dataset_id.replace('-', '')}"[:63]

    def _get_or_create_collection(self, dataset_id: str):
        name = self._collection_name(dataset_id)
        return self.client.get_or_create_collection(
            name=name,
            metadata={"dataset_id": dataset_id},
        )

    def _record_to_text(self, record: dict) -> str:
        """
        Convert a record to a searchable text string.
        Concatenates all string values for embedding.
        """
        parts = []
        for k, v in record.items():
            if k in ("id", "source_url", "scraped_at"):
                continue
            if isinstance(v, str) and v:
                parts.append(f"{k}: {v}")
            elif isinstance(v, (int, float)) and v is not None:
                parts.append(f"{k}: {v}")
        return " | ".join(parts)

    def add_records(self, dataset_id: str, records: list[dict]) -> int:
        """Embed and store records in ChromaDB."""
        if not records:
            return 0

        collection = self._get_or_create_collection(dataset_id)

        # Always generate fresh UUIDs for ChromaDB — record IDs from the LLM
        # may be integers, duplicates, or None, all of which ChromaDB rejects.
        import uuid as _uuid
        valid_records = []
        for r in records:
            r = dict(r)
            if not r.get("id") or not isinstance(r.get("id"), str):
                r["id"] = str(_uuid.uuid4())
            valid_records.append(r)

        texts = [self._record_to_text(r) for r in valid_records]
        # Use fresh UUIDs for ChromaDB IDs to guarantee uniqueness
        ids = [str(_uuid.uuid4()) for _ in valid_records]

        # Build metadata (ChromaDB only supports str/int/float/bool)
        metadatas = []
        for r in valid_records:
            meta = {}
            for k, v in r.items():
                if isinstance(v, (str, int, float, bool)) and v is not None:
                    meta[k] = v
                elif isinstance(v, (list, dict)):
                    meta[k] = json.dumps(v)
            metadatas.append(meta)

        logger.info("embedding_records", dataset_id=dataset_id, count=len(valid_records))
        embeddings = self.embedder.encode(texts, show_progress_bar=False).tolist()

        # Upsert to handle re-runs gracefully
        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )

        logger.info("vector_store_upsert_done", dataset_id=dataset_id, count=len(records))
        return len(records)

    def search(
        self,
        dataset_id: str,
        query: str,
        n_results: int = 10,
    ) -> list[dict]:
        """
        Semantic search: embed query and find nearest records.
        Returns list of {record, score} dicts.
        """
        collection = self._get_or_create_collection(dataset_id)

        # Check collection has items
        if collection.count() == 0:
            return []

        query_embedding = self.embedder.encode([query]).tolist()

        results = collection.query(
            query_embeddings=query_embedding,
            n_results=min(n_results, collection.count()),
            include=["documents", "metadatas", "distances"],
        )

        output = []
        for i, meta in enumerate(results["metadatas"][0]):
            score = 1 - results["distances"][0][i]  # Convert distance to similarity
            output.append({
                "record": dict(meta),
                "score": round(score, 4),
                "text_preview": results["documents"][0][i][:200],
            })

        return output

    def delete_collection(self, dataset_id: str):
        name = self._collection_name(dataset_id)
        try:
            self.client.delete_collection(name)
            logger.info("vector_collection_deleted", dataset_id=dataset_id)
        except Exception as e:
            logger.warning("vector_delete_failed", error=str(e))

    def count(self, dataset_id: str) -> int:
        try:
            collection = self._get_or_create_collection(dataset_id)
            return collection.count()
        except Exception:
            return 0


# Singleton
vector_store = VectorStore()
