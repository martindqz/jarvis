"""Tests des réponses avec citations, avec un faux modèle de chat (contenu inventé)."""

from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from jarvis.answer import (
    HISTORY_TURNS,
    REFUSAL,
    Done,
    Event,
    Message,
    Reformulated,
    Sources,
    Token,
    Turn,
    answer_question,
    build_messages,
    extract_citations,
    is_refusal,
)
from jarvis.chunker import Chunk
from jarvis.search import SearchResult
from jarvis.store import ChunkStore

THEMES = ["assurance", "vidange"]


def embedder(texts: list[str]) -> Sequence[Sequence[float]]:
    vectors: list[list[float]] = []
    for text in texts:
        # Un axe par thème, plus un axe « autre » pour les textes sans thème connu.
        vector = [1.0 if theme in text.lower() else 0.0 for theme in THEMES]
        vectors.append([*vector, 0.0] if any(vector) else [0.0] * len(THEMES) + [1.0])
    return vectors


class FakeChat:
    """Renvoie des réponses écrites à l'avance, mot à mot, et garde les messages reçus."""

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.calls: list[list[Message]] = []

    def __call__(self, messages: list[Message], max_tokens: int) -> Iterator[str]:
        self.calls.append(messages)
        answer = self.answers.pop(0)
        for word in answer.split(" "):
            yield word + " "


@pytest.fixture
def store(tmp_path: Path) -> ChunkStore:
    store = ChunkStore(tmp_path / "index")
    chunks = [
        Chunk("Voiture/assurance.pdf", "Voiture", 2, "Voiture > assurance.pdf", "Vol : 300 €."),
        Chunk("Voiture/entretien.pdf", "Voiture", 1, "Voiture > entretien.pdf", "Vidange."),
    ]
    store.add(chunks, embedder([c.text for c in chunks]), content_hash="x")
    store.rebuild_text_index()
    return store


def run(
    store: ChunkStore, chat: FakeChat, question: str, history: Sequence[Turn] = ()
) -> list[Event]:
    return list(
        answer_question(
            question,
            store=store,
            embedder=embedder,
            chat=chat,
            relevance_threshold=0.5,
            history=history,
        )
    )


# --- Citations ----------------------------------------------------------------


def test_extract_citations() -> None:
    assert extract_citations("A [1]. B [2, 3]. C [1][4]. D [3; 5].") == [1, 2, 3, 4, 5]
    assert extract_citations("Pas de citation.") == []


def test_is_refusal() -> None:
    assert is_refusal(REFUSAL)
    assert is_refusal("  je ne trouve pas cette information dans tes documents. ")
    assert not is_refusal("Je ne trouve pas la date, mais le montant est 300 € [1].")


# --- Consignes ----------------------------------------------------------------


def result(n: int, body: str) -> SearchResult:
    return SearchResult(
        n, f"d#{n}", "Voiture/a.pdf", "Voiture", n, "Voiture > a.pdf", body, 0.03, 0.8
    )


def test_build_messages_numbers_passages_and_keeps_last_turns() -> None:
    history = [Turn(f"question {i}", f"réponse {i}") for i in range(5)]
    messages = build_messages(
        "Et le plafond ?", [result(1, "Vol : 300 €"), result(2, "Bris : 50 €")], history
    )

    assert messages[0]["role"] == "system"
    assert REFUSAL in messages[0]["content"]
    assert "[1], [2]" in messages[0]["content"]
    # Les 3 derniers échanges seulement.
    contents = [m["content"] for m in messages[1:-1]]
    assert len(contents) == 2 * HISTORY_TURNS
    assert contents[0] == "question 2"
    last = messages[-1]["content"]
    assert "[1] Voiture > a.pdf (page 1)\nVol : 300 €" in last
    assert "[2] Voiture > a.pdf (page 2)\nBris : 50 €" in last
    assert last.endswith("Question : Et le plafond ?")


# --- Déroulé complet ----------------------------------------------------------


def test_answer_with_valid_citation(store: ChunkStore) -> None:
    chat = FakeChat("La franchise vol est de 300 € [1].")
    events = run(store, chat, "Quelle franchise pour l'assurance ?")

    sources = next(e for e in events if isinstance(e, Sources))
    assert sources.results[0].document_path == "Voiture/assurance.pdf"
    assert (
        "".join(e.text for e in events if isinstance(e, Token)).strip()
        == "La franchise vol est de 300 € [1]."
    )
    done = events[-1]
    assert isinstance(done, Done)
    assert not done.refused
    assert done.cited == [1]
    assert done.invalid == []


def test_no_relevant_passage_refuses_without_calling_the_model(store: ChunkStore) -> None:
    chat = FakeChat()
    events = run(store, chat, "Quelle est la capitale du Pérou ?")
    assert chat.calls == []
    assert len(events) == 1
    done = events[0]
    assert isinstance(done, Done)
    assert done.refused
    assert done.answer == REFUSAL
    assert done.nearest  # les documents les plus proches sont proposés


def test_invalid_citation_is_reported(store: ChunkStore) -> None:
    events = run(store, FakeChat("300 € [1], et aussi [7]."), "franchise assurance")
    done = events[-1]
    assert isinstance(done, Done)
    assert done.cited == [1]
    assert done.invalid == [7]
    assert not done.refused


def test_answer_without_valid_citation_is_a_refusal(store: ChunkStore) -> None:
    events = run(store, FakeChat("La franchise est de 300 € [9]."), "franchise assurance")
    done = events[-1]
    assert isinstance(done, Done)
    assert done.refused
    assert done.invalid == [9]
    assert done.nearest


def test_model_refusal_is_detected(store: ChunkStore) -> None:
    events = run(store, FakeChat(REFUSAL), "assurance des enfants ?")
    done = events[-1]
    assert isinstance(done, Done)
    assert done.refused


def test_follow_up_question_is_reformulated_before_search(store: ChunkStore) -> None:
    chat = FakeChat("Quel est le kilométrage de la vidange ?", "Tous les 15 000 km [1].")
    history = [Turn("Quelle franchise pour l'assurance ?", "300 € [1].")]
    events = run(store, chat, "Et pour l'entretien ?", history)

    assert events[0] == Reformulated("Quel est le kilométrage de la vidange ?")
    reformulation_prompt = chat.calls[0][-1]["content"]
    assert "Quelle franchise pour l'assurance ?" in reformulation_prompt
    assert reformulation_prompt.endswith("Nouvelle question : Et pour l'entretien ?")
    sources = next(e for e in events if isinstance(e, Sources))
    assert sources.results[0].document_path == "Voiture/entretien.pdf"
    # Le modèle voit l'échange précédent.
    assert chat.calls[1][1] == {"role": "user", "content": "Quelle franchise pour l'assurance ?"}


def test_first_question_is_not_reformulated(store: ChunkStore) -> None:
    chat = FakeChat("300 € [1].")
    events = run(store, chat, "franchise assurance")
    assert not any(isinstance(e, Reformulated) for e in events)
    assert len(chat.calls) == 1
