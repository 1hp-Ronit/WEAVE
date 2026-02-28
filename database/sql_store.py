"""
SQL Store — SQLite-backed storage for structured records.

Schema is dynamic: each dataset gets its own table, columns are
auto-created from the JSON schema.
"""
import json
import sqlite3
import os
from datetime import datetime, timezone
from pathlib import Path
from config.settings import settings
from utils.logger import get_logger

logger = get_logger(__name__)


def _get_connection() -> sqlite3.Connection:
    db_path = Path(settings.sqlite_db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")  # Better concurrent reads
    return conn


class SQLStore:
    def __init__(self):
        self.conn = _get_connection()
        self._ensure_meta_tables()

    def _ensure_meta_tables(self):
        """Create the datasets registry table if it doesn't exist."""
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS _datasets (
                id          TEXT PRIMARY KEY,
                name        TEXT NOT NULL,
                description TEXT,
                prompt      TEXT NOT NULL,
                schema_json TEXT NOT NULL,
                source_urls TEXT NOT NULL DEFAULT '[]',
                record_count INTEGER NOT NULL DEFAULT 0,
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL
            )
        """)
        self.conn.commit()

    # ── Dataset registry ──────────────────────────────────────────────────────

    def register_dataset(self, dataset_id: str, name: str, description: str,
                         prompt: str, schema: dict) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute("""
            INSERT INTO _datasets
                (id, name, description, prompt, schema_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (dataset_id, name, description, prompt, json.dumps(schema), now, now))
        self.conn.commit()
        logger.info("dataset_registered", dataset_id=dataset_id, name=name)
        return self.get_dataset(dataset_id)

    def get_dataset(self, dataset_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM _datasets WHERE id = ?", (dataset_id,)
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["schema"] = json.loads(d.pop("schema_json"))
        d["source_urls"] = json.loads(d["source_urls"])
        return d

    def list_datasets(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM _datasets ORDER BY created_at DESC"
        ).fetchall()
        result = []
        for row in rows:
            d = dict(row)
            d["schema"] = json.loads(d.pop("schema_json"))
            d["source_urls"] = json.loads(d["source_urls"])
            result.append(d)
        return result

    def update_dataset_stats(self, dataset_id: str, record_count: int, source_urls: list[str]):
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute("""
            UPDATE _datasets
            SET record_count = ?, source_urls = ?, updated_at = ?
            WHERE id = ?
        """, (record_count, json.dumps(source_urls), now, dataset_id))
        self.conn.commit()

    # ── Records table (dynamic columns) ──────────────────────────────────────

    def _table_name(self, dataset_id: str) -> str:
        return f"ds_{dataset_id.replace('-', '_')}"

    def create_records_table(self, dataset_id: str, schema: dict):
        """Drop and recreate the records table so schema changes always take effect."""
        table = self._table_name(dataset_id)
        fields = schema.get("fields", [])

        # Fields to skip — handled explicitly below
        RESERVED = {"id", "source_url", "scraped_at"}

        col_defs = ['id TEXT PRIMARY KEY']
        for f in fields:
            name = f.get("name")
            if not name or name in RESERVED:
                continue
            sql_type = {
                "string": "TEXT",
                "number": "REAL",
                "boolean": "INTEGER",
                "date": "TEXT",
                "array": "TEXT",  # store as JSON string
            }.get(f.get("type", "string"), "TEXT")
            safe_name = "".join(c if c.isalnum() or c == "_" else "_" for c in name)
            col_defs.append(f"{safe_name} {sql_type}")

        col_defs.append("source_url TEXT")
        col_defs.append("scraped_at TEXT")

        # Always drop and recreate — ensures schema changes are applied
        # and stale tables from failed runs don't silently persist
        self.conn.execute(f"DROP TABLE IF EXISTS {table}")
        ddl = f"CREATE TABLE {table} ({', '.join(col_defs)})"
        self.conn.execute(ddl)
        self.conn.commit()
        logger.info("records_table_created", table=table, columns=len(col_defs))

    def _get_table_columns(self, table: str) -> set:
        """Return the set of column names that exist in a table."""
        try:
            rows = self.conn.execute(f"PRAGMA table_info({table})").fetchall()
            return {row["name"] for row in rows}
        except sqlite3.Error:
            return set()

    def insert_records(self, dataset_id: str, records: list[dict]) -> int:
        """Insert records, skipping duplicates (by id) and unknown columns."""
        if not records:
            return 0

        table = self._table_name(dataset_id)
        existing_cols = self._get_table_columns(table)
        inserted = 0

        for record in records:
            # Ensure ID is always a valid string
            import uuid as _uuid
            if not record.get("id") or not isinstance(record.get("id"), str):
                record = dict(record)
                record["id"] = str(_uuid.uuid4())

            # Only keep columns that exist in the table, serialize lists/dicts
            clean = {}
            for k, v in record.items():
                if k not in existing_cols:
                    continue   # skip columns the schema didn't create
                if isinstance(v, (list, dict)):
                    clean[k] = json.dumps(v)
                else:
                    clean[k] = v

            if not clean:
                continue

            columns = ", ".join(clean.keys())
            placeholders = ", ".join("?" for _ in clean)
            values = list(clean.values())

            try:
                self.conn.execute(
                    f"INSERT OR IGNORE INTO {table} ({columns}) VALUES ({placeholders})",
                    values,
                )
                inserted += 1
            except sqlite3.Error as e:
                logger.error("insert_failed", error=str(e), record_id=record.get("id"))

        self.conn.commit()
        logger.info("records_inserted", dataset_id=dataset_id, count=inserted)
        return inserted

    def get_records(
        self,
        dataset_id: str,
        limit: int = 50,
        offset: int = 0,
        filters: dict | None = None,
    ) -> list[dict]:
        table = self._table_name(dataset_id)
        query = f"SELECT * FROM {table}"
        params = []

        if filters:
            conditions = []
            for k, v in filters.items():
                conditions.append(f"{k} LIKE ?")
                params.append(f"%{v}%")
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY scraped_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        rows = self.conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def count_records(self, dataset_id: str) -> int:
        table = self._table_name(dataset_id)
        try:
            row = self.conn.execute(f"SELECT COUNT(*) as n FROM {table}").fetchone()
            return row["n"]
        except sqlite3.Error:
            return 0

    def delete_dataset(self, dataset_id: str):
        table = self._table_name(dataset_id)
        self.conn.execute(f"DROP TABLE IF EXISTS {table}")
        self.conn.execute("DELETE FROM _datasets WHERE id = ?", (dataset_id,))
        self.conn.commit()
        logger.info("dataset_deleted", dataset_id=dataset_id)


# Singleton
sql_store = SQLStore()