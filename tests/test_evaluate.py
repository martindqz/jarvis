"""Tests de l'évaluation, avec de fausses recherches et de fausses réponses."""

from pathlib import Path

import pytest

from jarvis.answer import Done, Sources
from jarvis.evaluate import (
    QuestionsError,
    TestQuestion,
    evaluate_question,
    format_report,
    load_questions,
)
from jarvis.search import SearchResult


def result(rank: int, path: str, page: int, similarity: float | None = 0.7) -> SearchResult:
    return SearchResult(rank, f"{path}#{page}", path, "Voiture", page, "", "", 0.1, similarity)


RESULTS = [result(1, "Voiture/contrat.pdf", 2), result(2, "Voiture/facture.pdf", 1, 0.5)]


def answering(text: str, cited: list[int], refused: bool = False):
    def answer(question: str) -> list[object]:
        return [Sources(RESULTS), Done(text, refused=refused, cited=cited)]

    return answer


def search(question: str) -> list[SearchResult]:
    return RESULTS


def test_load_questions(tmp_path: Path) -> None:
    path = tmp_path / "q.toml"
    path.write_text(
        '[[questions]]\nquestion = "Franchise vol ?"\ndocument = "Voiture/contrat.pdf"\n'
        'page = 2\ncontains = ["250", ["2 jours", "deux jours"]]\n'
        '[[questions]]\nquestion = "Taxe d\'habitation ?"\nrefusal = true\n'
    )
    first, second = load_questions(path)
    assert first.contains == (("250",), ("2 jours", "deux jours"))
    assert not first.refusal
    assert second.refusal


def test_load_questions_rejects_incomplete_questions(tmp_path: Path) -> None:
    path = tmp_path / "q.toml"
    path.write_text('[[questions]]\nquestion = "Sans page ?"\ndocument = "a.pdf"\n')
    with pytest.raises(QuestionsError, match="document et page"):
        load_questions(path)


def test_correct_answer_with_the_right_page() -> None:
    test = TestQuestion("Franchise vol ?", "Voiture/contrat.pdf", 2, (("250",),))
    outcome = evaluate_question(test, search, answering("Elle est de 250\u202f€ [1].", [1]))
    assert outcome.rank == 1
    assert outcome.best_similarity == 0.7
    assert outcome.correct
    assert outcome.cited_expected_page


def test_any_wording_is_accepted() -> None:
    test = TestQuestion("Délai ?", "Voiture/contrat.pdf", 2, (("2 jours", "deux jours"),))
    assert evaluate_question(test, search, answering("Deux jours ouvrés [1].", [1])).correct


def test_wrong_page_and_wrong_answer() -> None:
    test = TestQuestion("Kilométrage ?", "Voiture/facture.pdf", 3, (("98 450",),))
    outcome = evaluate_question(test, search, answering("Environ 90 000 km [2].", [2]))
    assert outcome.rank is None
    assert not outcome.correct
    assert not outcome.cited_expected_page


def test_refusals() -> None:
    refusal = TestQuestion("Taxe d'habitation ?")
    refused = answering("Je ne trouve pas cette information dans tes documents.", [], True)
    assert evaluate_question(refusal, search, refused).correct
    assert not evaluate_question(refusal, search, answering("Elle est de 300 € [1].", [1])).correct
    answerable = TestQuestion("Franchise vol ?", "Voiture/contrat.pdf", 2, (("250",),))
    assert not evaluate_question(answerable, search, refused).correct


def test_report() -> None:
    test = TestQuestion("Franchise | vol ?", "Voiture/contrat.pdf", 2, (("250",),))
    outcome = evaluate_question(test, search, answering("250 € | [1]", [1]))
    report = format_report([outcome], title="Essai", threshold=0.45)
    assert "| Réponse juste | 1/1 (100 %) |" in report
    assert "| Refus justes (réponse absente des documents) | aucune |" in report
    assert "250 € \\| [1]" in report
