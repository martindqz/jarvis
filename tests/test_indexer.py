"""Tests de l'indexation, avec un faux lecteur et un faux modèle d'embeddings.

Les « PDF » du dossier temporaire sont de simples fichiers texte : le faux
lecteur en fait un paragraphe par ligne, la ligne n donnant la page n. Aucun
Docling ni Ollama n'est nécessaire.
"""

import hashlib
from collections.abc import Sequence
from pathlib import Path

import pytest

from jarvis.indexer import (
    IndexSummary,
    content_hash,
    find_documents,
    format_summary,
    index_folder,
)
from jarvis.ollama_client import OllamaError
from jarvis.reader import Element, ElementKind, ReadError
from jarvis.registry import DocumentRegistry, IndexStatus
from jarvis.store import ChunkStore

DIMENSION = 8


class FakeReader:
    """Une ligne = une page ; un fichier qui contient « ABÎMÉ » est illisible."""

    def __init__(self) -> None:
        self.read_paths: list[str] = []

    def read(self, path: Path) -> list[Element]:
        self.read_paths.append(path.name)
        text = path.read_text(encoding="utf-8")
        if "ABÎMÉ" in text:
            raise ReadError(f"Impossible de lire {path.name} : PDF abîmé")
        return [
            Element(page=n, kind=ElementKind.PARAGRAPH, text=line, section=None)
            for n, line in enumerate(text.splitlines(), start=1)
        ]


def fake_embedder(texts: list[str]) -> Sequence[Sequence[float]]:
    """Des vecteurs déterministes, tirés de l'empreinte de chaque texte."""
    return [[b / 255 for b in hashlib.sha256(t.encode()).digest()[:DIMENSION]] for t in texts]


class Setup:
    def __init__(self, tmp_path: Path) -> None:
        self.docs = tmp_path / "docs"
        self.docs.mkdir()
        self.registry = DocumentRegistry(tmp_path / "data" / "jarvis.sqlite3")
        self.store = ChunkStore(tmp_path / "data" / "index")
        self.reader = FakeReader()

    def write(self, relative: str, text: str) -> None:
        path = self.docs / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def index(self) -> IndexSummary:
        self.reader.read_paths.clear()
        return index_folder(
            self.docs,
            registry=self.registry,
            store=self.store,
            reader=self.reader,
            embedder=fake_embedder,
            target_tokens=350,
        )

    def chunks_of(self, relative: str) -> list[tuple[int, str]]:
        rows = [r for r in self.store.rows() if r["document_path"] == relative]
        return sorted((r["page"], r["body"]) for r in rows)


@pytest.fixture
def setup(tmp_path: Path) -> Setup:
    return Setup(tmp_path)


def test_first_index(setup: Setup) -> None:
    setup.write("Voiture/assurance.pdf", "Bris de glace couvert.\nFranchise de 50 €.")
    setup.write("note.pdf", "Une note.")
    summary = setup.index()

    assert summary.added == ["Voiture/assurance.pdf", "note.pdf"]
    assert summary.chunks == 3
    assert setup.chunks_of("Voiture/assurance.pdf") == [
        (1, "Bris de glace couvert."),
        (2, "Franchise de 50 €."),
    ]
    row = next(r for r in setup.store.rows() if r["document_path"] == "Voiture/assurance.pdf")
    assert row["folder"] == "Voiture"
    assert row["header"] == "Voiture > assurance.pdf"
    assert row["text"] == "Voiture > assurance.pdf\n\nBris de glace couvert."
    assert row["content_hash"] == content_hash(setup.docs / "Voiture/assurance.pdf")
    record = setup.registry.get("Voiture/assurance.pdf")
    assert record is not None
    assert record.status is IndexStatus.INDEXED
    assert record.indexed_at is not None


def test_rerun_without_change_reads_nothing(setup: Setup) -> None:
    setup.write("note.pdf", "Une note.")
    setup.index()
    summary = setup.index()
    assert summary.unchanged == ["note.pdf"]
    assert setup.reader.read_paths == []
    assert setup.store.count() == 1


def test_modified_document_replaces_its_chunks(setup: Setup) -> None:
    setup.write("note.pdf", "Ancienne version.\nPage deux.")
    setup.write("autre.pdf", "Autre document.")
    setup.index()
    setup.write("note.pdf", "Nouvelle version.")
    summary = setup.index()

    assert summary.updated == ["note.pdf"]
    assert summary.unchanged == ["autre.pdf"]
    assert setup.reader.read_paths == ["note.pdf"]
    assert setup.chunks_of("note.pdf") == [(1, "Nouvelle version.")]
    assert setup.chunks_of("autre.pdf") == [(1, "Autre document.")]


def test_deleted_document_is_removed(setup: Setup) -> None:
    setup.write("Voiture/assurance.pdf", "Bris de glace couvert.")
    setup.write("note.pdf", "Une note.")
    setup.index()
    (setup.docs / "Voiture/assurance.pdf").unlink()
    summary = setup.index()

    assert summary.removed == ["Voiture/assurance.pdf"]
    assert setup.chunks_of("Voiture/assurance.pdf") == []
    assert setup.registry.get("Voiture/assurance.pdf") is None
    assert setup.store.count() == 1


def test_document_in_error_does_not_stop_the_others(setup: Setup) -> None:
    setup.write("abime.pdf", "ABÎMÉ")
    setup.write("note.pdf", "Une note.")
    summary = setup.index()

    assert summary.errors == {"abime.pdf": "Impossible de lire abime.pdf : PDF abîmé"}
    assert summary.added == ["note.pdf"]
    record = setup.registry.get("abime.pdf")
    assert record is not None
    assert record.status is IndexStatus.ERROR
    assert record.error == "Impossible de lire abime.pdf : PDF abîmé"
    # Relancé sans changement, il n'est pas relu mais reste signalé ; réparé, il est indexé.
    summary = setup.index()
    assert setup.reader.read_paths == []
    assert summary.errors == {"abime.pdf": "Impossible de lire abime.pdf : PDF abîmé"}
    assert summary.unchanged == ["note.pdf"]
    setup.write("abime.pdf", "Réparé.")
    summary = setup.index()
    assert summary.updated == ["abime.pdf"]
    record = setup.registry.get("abime.pdf")
    assert record is not None
    assert record.status is IndexStatus.INDEXED
    assert record.error is None


def test_modified_document_that_becomes_unreadable_loses_its_chunks(setup: Setup) -> None:
    setup.write("note.pdf", "Une note.")
    setup.index()
    setup.write("note.pdf", "ABÎMÉ")
    setup.index()
    assert setup.chunks_of("note.pdf") == []


def test_unreachable_ollama_stops_indexing(setup: Setup) -> None:
    def broken(texts: list[str]) -> Sequence[Sequence[float]]:
        raise OllamaError("Ollama injoignable")

    setup.write("note.pdf", "Une note.")
    with pytest.raises(OllamaError):
        index_folder(
            setup.docs,
            registry=setup.registry,
            store=setup.store,
            reader=setup.reader,
            embedder=broken,
            target_tokens=350,
        )
    record = setup.registry.get("note.pdf")
    assert record is not None
    assert record.status is IndexStatus.PROCESSING  # sera repris à la prochaine indexation
    assert setup.index().added == []
    assert setup.index().unchanged == ["note.pdf"]


def test_find_documents_skips_hidden_and_unsupported_files(setup: Setup) -> None:
    for name in ("a.pdf", "Voiture/B.PDF", ".cache/c.pdf", "._d.pdf", ".e.pdf", "f.docx"):
        setup.write(name, "x")
    assert [relative for relative, _ in find_documents(setup.docs)] == ["Voiture/B.PDF", "a.pdf"]


def test_missing_docs_dir_raises(setup: Setup, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="introuvable"):
        index_folder(
            tmp_path / "absent",
            registry=setup.registry,
            store=setup.store,
            reader=setup.reader,
            embedder=fake_embedder,
            target_tokens=350,
        )


def test_store_rejects_vectors_of_another_size(setup: Setup) -> None:
    setup.write("note.pdf", "Une note.")
    setup.index()
    setup.write("autre.pdf", "Autre.")
    with pytest.raises(Exception, match="modèle d'embeddings a changé"):
        index_folder(
            setup.docs,
            registry=setup.registry,
            store=setup.store,
            reader=setup.reader,
            embedder=lambda texts: [[0.0] * 4 for _ in texts],
            target_tokens=350,
        )


def test_format_summary() -> None:
    summary = IndexSummary(added=["a.pdf"], errors={"b.pdf": "abîmé"}, chunks=3)
    text = format_summary(summary, total_chunks=10)
    assert "Nouveaux documents : 1" in text
    assert "Passages ajoutés : 3 (total dans l'index : 10)" in text
    assert "  - b.pdf : abîmé" in text
