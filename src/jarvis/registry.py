"""Registre des documents, dans SQLite (ADR 0005).

Une ligne par document : son chemin (relatif au dossier des documents), son
empreinte, son état d'indexation, la date de sa dernière indexation et, en
cas d'erreur, le message. C'est grâce à l'empreinte qu'on sait si un document
a changé depuis la dernière fois.
"""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path


class IndexStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    INDEXED = "indexed"
    ERROR = "error"


@dataclass(frozen=True)
class DocumentRecord:
    path: str
    content_hash: str
    status: IndexStatus
    indexed_at: str | None
    error: str | None


_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    path TEXT PRIMARY KEY,
    content_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    indexed_at TEXT,
    error TEXT
)
"""


class DocumentRegistry:
    """Accès au registre des documents."""

    def __init__(self, database: Path) -> None:
        database.parent.mkdir(parents=True, exist_ok=True)
        # `autocommit=True` : chaque modification est enregistrée tout de suite.
        self._db = sqlite3.connect(database, autocommit=True)
        self._db.execute(_SCHEMA)

    def close(self) -> None:
        self._db.close()

    def get(self, path: str) -> DocumentRecord | None:
        row = self._db.execute(
            "SELECT path, content_hash, status, indexed_at, error FROM documents WHERE path = ?",
            (path,),
        ).fetchone()
        if row is None:
            return None
        return DocumentRecord(row[0], row[1], IndexStatus(row[2]), row[3], row[4])

    def all(self) -> list[DocumentRecord]:
        rows = self._db.execute(
            "SELECT path, content_hash, status, indexed_at, error FROM documents ORDER BY path"
        ).fetchall()
        return [DocumentRecord(r[0], r[1], IndexStatus(r[2]), r[3], r[4]) for r in rows]

    def set_status(
        self, path: str, content_hash: str, status: IndexStatus, error: str | None = None
    ) -> None:
        """Enregistre l'état d'un document (le crée s'il est nouveau)."""
        indexed_at = datetime.now(UTC).isoformat(timespec="seconds")
        self._db.execute(
            """
            INSERT INTO documents (path, content_hash, status, indexed_at, error)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (path) DO UPDATE SET
                content_hash = excluded.content_hash,
                status = excluded.status,
                indexed_at = CASE WHEN excluded.status = 'indexed'
                             THEN excluded.indexed_at ELSE documents.indexed_at END,
                error = excluded.error
            """,
            (
                path,
                content_hash,
                status.value,
                indexed_at if status is IndexStatus.INDEXED else None,
                error,
            ),
        )

    def remove(self, path: str) -> None:
        self._db.execute("DELETE FROM documents WHERE path = ?", (path,))
