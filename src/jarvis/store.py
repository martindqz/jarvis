"""Stockage des passages dans LanceDB (ADR 0005).

LanceDB est une base de données dans un dossier, sans serveur : chaque passage
y est rangé avec son vecteur (son « sens », calculé par le modèle
d'embeddings), son texte et de quoi le citer (document, dossier, page).
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import lancedb
import pyarrow as pa

from jarvis.chunker import Chunk

TABLE_NAME = "chunks"


def _quote(value: str) -> str:
    """Met une valeur entre apostrophes pour un filtre LanceDB (« l'a » → 'l''a')."""
    return "'" + value.replace("'", "''") + "'"


def _schema(dimension: int) -> pa.Schema:
    return pa.schema(
        [
            pa.field("vector", pa.list_(pa.float32(), dimension)),
            pa.field("text", pa.string()),  # contexte + contenu : ce qui est indexé
            pa.field("header", pa.string()),
            pa.field("body", pa.string()),
            pa.field("document_path", pa.string()),
            pa.field("folder", pa.string()),
            pa.field("page", pa.int32()),
            pa.field("content_hash", pa.string()),
        ]
    )


class ChunkStore:
    """La table des passages.

    La taille des vecteurs dépend du modèle d'embeddings : la table est créée
    au premier ajout, avec la taille des premiers vecteurs.
    """

    def __init__(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self._db = lancedb.connect(directory)
        self._table: Any = (
            self._db.open_table(TABLE_NAME) if self._db.table_exists([TABLE_NAME]) else None
        )

    def add(
        self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]], content_hash: str
    ) -> None:
        """Ajoute les passages d'un document avec leurs vecteurs."""
        if len(chunks) != len(vectors):
            raise ValueError("Il faut exactement un vecteur par passage.")
        if not chunks:
            return
        dimension = len(vectors[0])
        if self._table is None:
            # L'annotation de `create_table` dans LanceDB est incomplète (`dict` sans types).
            self._table = self._db.create_table(  # pyright: ignore[reportUnknownMemberType]
                TABLE_NAME, schema=_schema(dimension), exist_ok=True
            )
        expected = self._table.schema.field("vector").type.list_size
        if dimension != expected:
            raise ValueError(
                f"Vecteurs de taille {dimension} au lieu de {expected} : le modèle "
                "d'embeddings a changé ? Il faut alors tout réindexer (supprimer l'index)."
            )
        self._table.add(
            [
                {
                    "vector": list(vector),
                    "text": chunk.text,
                    "header": chunk.header,
                    "body": chunk.body,
                    "document_path": chunk.document_path,
                    "folder": chunk.folder,
                    "page": chunk.page,
                    "content_hash": content_hash,
                }
                for chunk, vector in zip(chunks, vectors, strict=True)
            ]
        )

    def delete_document(self, document_path: str) -> None:
        """Retire tous les passages d'un document."""
        if self._table is not None:
            self._table.delete(f"document_path = {_quote(document_path)}")

    def count(self) -> int:
        return 0 if self._table is None else int(self._table.count_rows())

    def rows(self) -> list[dict[str, Any]]:
        """Tous les passages, sans les vecteurs (pour les tests et le diagnostic)."""
        if self._table is None:
            return []
        rows: list[dict[str, Any]] = self._table.to_arrow().drop_columns(["vector"]).to_pylist()
        return rows
