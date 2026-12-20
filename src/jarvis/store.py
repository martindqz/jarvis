"""Stockage des passages dans LanceDB (ADR 0005).

LanceDB est une base de données dans un dossier, sans serveur : chaque passage
y est rangé avec son vecteur (son « sens », calculé par le modèle
d'embeddings), son texte et de quoi le citer (document, dossier, page).

Deux façons d'y chercher :
- par le **sens** : les vecteurs les plus proches de celui de la question ;
- par **mots-clés** : un index plein texte qui connaît le français (racines des
  mots, mots vides comme « le » ou « de », accents ignorés).
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import lancedb
import pyarrow as pa
from lancedb.index import FTS

from jarvis.chunker import Chunk

TABLE_NAME = "chunks"
Row = dict[str, Any]


def _quote(value: str) -> str:
    """Met une valeur entre apostrophes pour un filtre LanceDB (« l'a » → 'l''a')."""
    return "'" + value.replace("'", "''") + "'"


def folder_filter(folders: Sequence[str] | None) -> str | None:
    """Filtre SQL : passages des dossiers thématiques choisis, sous-dossiers compris."""
    if not folders:
        return None
    clauses: list[str] = []
    for folder in folders:
        clauses.append(f"folder = {_quote(folder)}")
        clauses.append(f"starts_with(folder, {_quote(folder + '/')})")
    return " OR ".join(clauses)


def _schema(dimension: int) -> pa.Schema:
    return pa.schema(
        [
            pa.field("chunk_id", pa.string()),
            pa.field("vector", pa.list_(pa.float32(), dimension)),
            pa.field("text", pa.string()),  # contexte + contenu : ce qui est cherché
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
                    "chunk_id": f"{chunk.document_path}#{number}",
                    "vector": list(vector),
                    "text": chunk.text,
                    "header": chunk.header,
                    "body": chunk.body,
                    "document_path": chunk.document_path,
                    "folder": chunk.folder,
                    "page": chunk.page,
                    "content_hash": content_hash,
                }
                for number, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
            ]
        )

    def delete_document(self, document_path: str) -> None:
        """Retire tous les passages d'un document."""
        if self._table is not None:
            self._table.delete(f"document_path = {_quote(document_path)}")

    def rebuild_text_index(self) -> None:
        """(Re)construit l'index plein texte en français, après une indexation.

        Les passages ajoutés depuis la dernière construction restent trouvables
        (LanceDB les parcourt un par un), mais plus lentement.
        """
        if self._table is None or self.count() == 0:
            return
        config = FTS(language="French", stem=True, remove_stop_words=True, ascii_folding=True)
        self._table.create_index("text", config=config, replace=True)

    def count(self) -> int:
        return 0 if self._table is None else int(self._table.count_rows())

    def vector_search(
        self, vector: Sequence[float], limit: int, folders: Sequence[str] | None = None
    ) -> list[Row]:
        """Les passages au sens le plus proche, avec leur similarité (1 = identique)."""
        if self._table is None:
            return []
        query = self._table.search(list(vector)).distance_type("cosine").limit(limit)
        where = folder_filter(folders)
        if where:
            query = query.where(where, prefilter=True)
        rows: list[Row] = query.to_list()
        for row in rows:
            # LanceDB donne une distance cosinus (0 = identique) : on la change en similarité.
            row["similarity"] = 1.0 - float(row.pop("_distance"))
            row.pop("vector", None)
        return rows

    def text_search(self, text: str, limit: int, folders: Sequence[str] | None = None) -> list[Row]:
        """Les passages qui contiennent le plus les mots de `text`."""
        if self._table is None or not text.strip():
            return []
        query = self._table.search(text, query_type="fts").limit(limit)
        where = folder_filter(folders)
        if where:
            query = query.where(where, prefilter=True)
        try:
            rows: list[Row] = query.to_list()
        except (ValueError, RuntimeError):
            return []  # question que l'analyseur plein texte ne sait pas lire
        for row in rows:
            row.pop("vector", None)
        return rows

    def folders(self) -> list[str]:
        """Les dossiers thématiques présents dans l'index, sous-dossiers compris."""
        names: set[str] = set()
        for row in self.rows(columns=["folder"]):
            parts = str(row["folder"]).split("/") if row["folder"] else []
            names.update("/".join(parts[: i + 1]) for i in range(len(parts)))
        return sorted(names)

    def rows(self, columns: list[str] | None = None) -> list[Row]:
        """Tous les passages, sans les vecteurs (pour les tests et le diagnostic)."""
        if self._table is None:
            return []
        table = self._table.to_arrow().drop_columns(["vector"])
        if columns:
            table = table.select(columns)
        rows: list[Row] = table.to_pylist()
        return rows
