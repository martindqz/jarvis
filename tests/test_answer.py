"""Tests des réponses avec citations, avec un faux modèle de chat (contenu inventé)."""

from collections.abc import Iterator, Sequence
from datetime import date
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
    courtesy_reply,
    extract_citations,
    is_refusal,
    mark_dates,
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


# --- Date du jour et politesses -------------------------------------------------


def test_the_model_knows_today_date() -> None:
    messages = build_messages("Mon contrôle technique est-il valide ?", [], [], date(2026, 12, 21))
    assert "Nous sommes le 21 décembre 2026." in messages[0]["content"]


@pytest.mark.parametrize(
    ("question", "reply"),
    [
        ("Bonjour", "Bonjour ! Pose-moi une question sur tes documents."),
        ("Merci beaucoup !!", "Avec plaisir !"),
        ("merci Jarvis", "Avec plaisir !"),
        ("À bientôt", "À bientôt !"),
        ("Bonjour, quelle est la franchise vol ?", None),
        ("Merci de me dire la franchise vol", None),
    ],
)
def test_courtesy_reply(question: str, reply: str | None) -> None:
    assert courtesy_reply(question) == reply


def test_courtesy_answers_without_search_nor_model(store: ChunkStore) -> None:
    chat = FakeChat()
    events = run(store, chat, "Merci !")
    assert len(events) == 1
    done = events[0]
    assert isinstance(done, Done)
    assert (done.answer, done.refused, done.cited) == ("Avec plaisir !", False, [])
    assert chat.calls == []


def test_dates_are_marked_past_or_future() -> None:
    text = "Contrôle avant le 9 juin 2026, échéance au 1er avril 2027, payé le 21/12/2026."
    assert mark_dates(text, date(2026, 12, 21)) == (
        "Contrôle avant le 9 juin 2026 (passée), échéance au 1er avril 2027 (à venir), "
        "payé le 21/12/2026 (aujourd'hui)."
    )


def test_impossible_dates_are_left_alone() -> None:
    assert mark_dates("Le 31/02/2026.", date(2026, 12, 21)) == "Le 31/02/2026."
