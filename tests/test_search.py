"""Tests de la recherche hybride, sur une vraie table LanceDB temporaire.

Le faux modèle d'embeddings place chaque texte sur un axe selon le thème qu'il
contient : on sait ainsi exactement quels passages sont « proches » d'une question.
"""

from collections.abc import Sequence
from pathlib import Path, PurePosixPath

import pytest

from jarvis.chunker import Chunk
from jarvis.search import (
    QUERY_INSTRUCTION,
    SearchResult,
    format_results,
    fuse,
    hybrid_search,
    nearest_documents,
)
from jarvis.store import ChunkStore, folder_filter

THEMES = ["assurance", "vidange", "examen", "impôt"]


def theme_embedder(texts: list[str]) -> Sequence[Sequence[float]]:
    """Un axe par thème ; un texte sans thème connu reçoit un vecteur neutre."""
    vectors: list[list[float]] = []
    for text in texts:
        vector = [1.0 if theme in text.lower() else 0.0 for theme in THEMES]
        vectors.append(vector if any(vector) else [0.1] * len(THEMES))
    return vectors


def make_chunk(path: str, page: int, body: str) -> Chunk:
    pure = PurePosixPath(path)
    folder = "" if str(pure.parent) == "." else pure.parent.as_posix()
    return Chunk(path, folder, page, f"{path}", body)


@pytest.fixture
def store(tmp_path: Path) -> ChunkStore:
    store = ChunkStore(tmp_path / "index")
    documents = {
        "Voiture/assurance.pdf": [
            "Le contrat assurance couvre le bris de glace.",
            "Plaque AB-123-CD.",
        ],
        "Voiture/Clio/entretien.pdf": ["La vidange est faite tous les 15 000 km."],
        "Cours/maths.pdf": ["L'examen de mathématiques a lieu en juin."],
        "Administratif/impots.pdf": ["Avis d'impôt sur le revenu."],
    }
    for path, pages in documents.items():
        chunks = [make_chunk(path, n, body) for n, body in enumerate(pages, start=1)]
        store.add(chunks, theme_embedder([c.text for c in chunks]), content_hash="x")
    store.rebuild_text_index()
    return store


def test_best_passage_comes_first(store: ChunkStore) -> None:
    results = hybrid_search(store, theme_embedder, "Quand faire la vidange ?")
    assert results[0].document_path == "Voiture/Clio/entretien.pdf"
    assert results[0].rank == 1
    assert results[0].similarity == pytest.approx(1.0)
    assert len(results) == 5
    assert [r.rank for r in results] == [1, 2, 3, 4, 5]


def test_keywords_find_exact_strings(store: ChunkStore) -> None:
    results = hybrid_search(store, theme_embedder, "AB-123-CD")
    assert (results[0].document_path, results[0].page) == ("Voiture/assurance.pdf", 2)


def test_question_receives_the_instruction_prefix(store: ChunkStore) -> None:
    seen: list[str] = []

    def spy(texts: list[str]) -> Sequence[Sequence[float]]:
        seen.extend(texts)
        return theme_embedder(texts)

    hybrid_search(store, spy, "vidange")
    assert seen == [QUERY_INSTRUCTION + "vidange"]


def test_folder_filter_includes_subfolders(store: ChunkStore) -> None:
    results = hybrid_search(store, theme_embedder, "vidange assurance", folders=["Voiture"])
    assert {r.document_path for r in results} == {
        "Voiture/assurance.pdf",
        "Voiture/Clio/entretien.pdf",
    }
    only_clio = hybrid_search(store, theme_embedder, "assurance", folders=["Voiture/Clio"])
    assert {r.document_path for r in only_clio} == {"Voiture/Clio/entretien.pdf"}


def test_folder_filter_does_not_match_a_prefix_of_another_name() -> None:
    assert folder_filter(None) is None
    where = folder_filter(["Voiture"])
    assert where == "folder = 'Voiture' OR starts_with(folder, 'Voiture/')"
    assert folder_filter(["L'école"]) == "folder = 'L''école' OR starts_with(folder, 'L''école/')"


def test_several_folders(store: ChunkStore) -> None:
    results = hybrid_search(
        store, theme_embedder, "examen impôt", folders=["Cours", "Administratif"]
    )
    assert {r.folder for r in results} == {"Cours", "Administratif"}


def test_empty_index(tmp_path: Path) -> None:
    empty = ChunkStore(tmp_path / "vide")
    assert hybrid_search(empty, theme_embedder, "vidange") == []
    assert nearest_documents(empty, theme_embedder, "vidange") == []
    assert empty.folders() == []


def test_folders_lists_subfolders(store: ChunkStore) -> None:
    assert store.folders() == ["Administratif", "Cours", "Voiture", "Voiture/Clio"]


def test_nearest_documents_are_distinct(store: ChunkStore) -> None:
    nearest = nearest_documents(store, theme_embedder, "assurance")
    assert nearest[0] == "Voiture/assurance.pdf"
    assert len(nearest) == len(set(nearest)) == 3


def test_fuse_rewards_passages_found_by_both_searches() -> None:
    a, b, c = ({"chunk_id": key} for key in "abc")
    fused = fuse([[a, b], [c, b]], limit=3)
    assert fused[0][0]["chunk_id"] == "b"
    assert fused[0][1] == pytest.approx(1 / 62 + 1 / 62)


def test_format_results() -> None:
    result = SearchResult(1, "x#0", "Voiture/a.pdf", "Voiture", 2, "h", "texte " * 50, 0.03, 0.5)
    text = format_results([result])
    assert text.startswith("1. Voiture/a.pdf, page 2 (similarité 0.50, score 0.0300)")
    assert text.endswith("…")
    assert "index est-il vide" in format_results([])
