"""Conversations enregistrées dans SQLite (ADR 0006).

Une conversation est une suite d'échanges ; chaque échange garde la question,
la question reformulée, la réponse, les passages fournis au modèle et le
résultat des vérifications, pour pouvoir réafficher les sources plus tard.
"""

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jarvis.answer import Turn

_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    folders TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    standalone_question TEXT,
    answer TEXT NOT NULL,
    details TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""
TITLE_LENGTH = 60


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class ConversationSummary:
    id: int
    title: str
    updated_at: str


class ConversationStore:
    """Accès aux conversations. Une connexion par opération : utilisable depuis
    plusieurs fils d'exécution (le serveur web répond à plusieurs requêtes)."""

    def __init__(self, database: Path) -> None:
        database.parent.mkdir(parents=True, exist_ok=True)
        self._database = database
        with self._connect() as db:
            db.executescript(_SCHEMA)

    def _connect(self) -> closing[sqlite3.Connection]:
        """Une connexion neuve, refermée à la fin du bloc `with`."""
        db = sqlite3.connect(self._database, autocommit=True)
        db.execute("PRAGMA foreign_keys = ON")  # supprimer une conversation supprime ses échanges
        return closing(db)

    def create(self, first_question: str, folders: list[str]) -> int:
        title = " ".join(first_question.split())
        if len(title) > TITLE_LENGTH:
            title = title[:TITLE_LENGTH] + "…"
        now = _now()
        with self._connect() as db:
            cursor = db.execute(
                "INSERT INTO conversations (title, folders, created_at, updated_at) "
                "VALUES (?, ?, ?, ?)",
                (title, json.dumps(folders), now, now),
            )
            return int(cursor.lastrowid or 0)

    def exists(self, conversation_id: int) -> bool:
        with self._connect() as db:
            row = db.execute(
                "SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
        return row is not None

    def add_turn(
        self,
        conversation_id: int,
        *,
        question: str,
        standalone_question: str | None,
        answer: str,
        details: dict[str, Any],
        folders: list[str],
    ) -> None:
        now = _now()
        with self._connect() as db:
            db.execute(
                "INSERT INTO turns (conversation_id, question, standalone_question, answer, "
                "details, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    conversation_id,
                    question,
                    standalone_question,
                    answer,
                    json.dumps(details, ensure_ascii=False),
                    now,
                ),
            )
            db.execute(
                "UPDATE conversations SET updated_at = ?, folders = ? WHERE id = ?",
                (now, json.dumps(folders), conversation_id),
            )

    def all(self) -> list[ConversationSummary]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, title, updated_at FROM conversations ORDER BY updated_at DESC, id DESC"
            ).fetchall()
        return [ConversationSummary(int(r[0]), str(r[1]), str(r[2])) for r in rows]

    def get(self, conversation_id: int) -> dict[str, Any] | None:
        """Une conversation et tous ses échanges, prêts à être affichés."""
        with self._connect() as db:
            row = db.execute(
                "SELECT id, title, folders FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
            if row is None:
                return None
            turns = db.execute(
                "SELECT question, standalone_question, answer, details FROM turns "
                "WHERE conversation_id = ? ORDER BY id",
                (conversation_id,),
            ).fetchall()
        return {
            "id": int(row[0]),
            "title": str(row[1]),
            "folders": json.loads(row[2]),
            "turns": [
                {
                    "question": t[0],
                    "standalone_question": t[1],
                    "answer": t[2],
                    **json.loads(t[3]),
                }
                for t in turns
            ],
        }

    def history(self, conversation_id: int) -> list[Turn]:
        """Les échanges passés, pour la reformulation et le contexte du modèle."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT question, answer FROM turns WHERE conversation_id = ? ORDER BY id",
                (conversation_id,),
            ).fetchall()
        return [Turn(str(r[0]), str(r[1])) for r in rows]

    def delete(self, conversation_id: int) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
