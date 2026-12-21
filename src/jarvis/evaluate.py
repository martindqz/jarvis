"""Évaluation : `jarvis eval` pose les questions-tests et mesure la qualité de Jarvis.

Pour chaque question, on mesure séparément les deux étapes du RAG :

- **la recherche** : la page attendue fait-elle partie des 5 passages trouvés ?
  À quel rang ? Quelle est la meilleure similarité (utile pour régler le seuil) ?
- **la réponse** : contient-elle les fragments attendus, cite-t-elle la bonne page,
  ou refuse-t-elle quand il le faut ?

Séparer les deux dit où chercher quand ça rate : un passage introuvable se corrige
dans la lecture, le découpage ou la recherche ; une mauvaise réponse avec le bon
passage se corrige dans les consignes ou le choix du modèle.
"""

import tomllib
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from jarvis.answer import Done, Sources
from jarvis.search import SearchResult

MAX_SHOWN_ANSWER = 160


class QuestionsError(Exception):
    """Fichier de questions-tests illisible ou mal rempli."""


@dataclass(frozen=True)
class TestQuestion:
    __test__ = False  # pour pytest : ce n'est pas une classe de tests malgré son nom
    question: str
    document: str | None = None
    page: int | None = None
    contains: tuple[tuple[str, ...], ...] = ()
    """Fragments attendus ; chacun a une ou plusieurs formulations : « 2 jours », « deux jours »."""

    @property
    def refusal(self) -> bool:
        return self.document is None


@dataclass(frozen=True)
class Outcome:
    """Ce que Jarvis a fait pour une question-test."""

    test: TestQuestion
    rank: int | None  # rang de la page attendue parmi les passages trouvés (1 = premier)
    best_similarity: float
    answer: str
    refused: bool
    cited_pages: list[tuple[str, int]] = field(default_factory=list[tuple[str, int]])
    seconds: float = 0.0

    @property
    def found(self) -> bool:
        return self.rank is not None

    @property
    def correct(self) -> bool:
        if self.test.refusal:
            return self.refused
        if self.refused:
            return False
        answer = _normalize(self.answer)
        return all(
            any(_normalize(variant) in answer for variant in part) for part in self.test.contains
        )

    @property
    def cited_expected_page(self) -> bool:
        return (self.test.document, self.test.page) in self.cited_pages


def _normalize(text: str) -> str:
    # Les nombres français s'écrivent avec des espaces de toutes sortes : 31 420, 31 420…
    return " ".join(text.replace("\u202f", " ").replace("\xa0", " ").lower().split())


def load_questions(path: Path) -> list[TestQuestion]:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise QuestionsError(f"Questions-tests illisibles ({path}) : {error}") from error
    questions: list[TestQuestion] = []
    for n, raw in enumerate(data.get("questions", []), start=1):
        if not isinstance(raw, dict):
            raise QuestionsError(f"Question n° {n} : format inattendu.")
        item = cast(dict[str, Any], raw)
        if not isinstance(item.get("question"), str):
            raise QuestionsError(f"Question n° {n} : il manque le texte de la question.")
        if item.get("refusal") is True:
            questions.append(TestQuestion(item["question"]))
            continue
        document, page = item.get("document"), item.get("page")
        if not isinstance(document, str) or not isinstance(page, int):
            raise QuestionsError(f"Question n° {n} : indique document et page, ou refusal = true.")
        contains = tuple(
            tuple(str(v) for v in cast(list[Any], part)) if isinstance(part, list) else (str(part),)
            for part in cast(list[Any], item.get("contains", []))
        )
        questions.append(TestQuestion(item["question"], document, page, contains))
    if not questions:
        raise QuestionsError(f"Aucune question dans {path}.")
    return questions


Search = Callable[[str], Sequence[SearchResult]]
"""Les passages trouvés pour une question, sans filtre de pertinence."""
Answer = Callable[[str], Iterable[object]]
"""Les événements de `answer_question` pour une question."""


def evaluate_question(test: TestQuestion, search: Search, answer: Answer) -> Outcome:
    results = search(test.question)
    rank = next(
        (r.rank for r in results if (r.document_path, r.page) == (test.document, test.page)),
        None,
    )
    best = max((r.similarity for r in results if r.similarity is not None), default=0.0)
    sources: Sequence[SearchResult] = []
    done: Done | None = None
    for event in answer(test.question):
        if isinstance(event, Sources):
            sources = event.results
        elif isinstance(event, Done):
            done = event
    if done is None:
        raise RuntimeError("La réponse s'est arrêtée sans événement de fin.")
    cited = [
        (sources[n - 1].document_path, sources[n - 1].page) for n in done.cited if n <= len(sources)
    ]
    return Outcome(
        test=test,
        rank=rank,
        best_similarity=best,
        answer=done.answer,
        refused=done.refused,
        cited_pages=cited,
        seconds=done.search_seconds + done.answer_seconds,
    )


def _percent(part: int, total: int) -> str:
    return f"{part}/{total} ({100 * part / total:.0f} %)" if total else "aucune"


def format_report(outcomes: Sequence[Outcome], *, title: str, threshold: float) -> str:
    """Le rapport en Markdown : le bilan, puis le détail de chaque question."""
    answerable = [o for o in outcomes if not o.test.refusal]
    refusals = [o for o in outcomes if o.test.refusal]
    total_seconds = sum(o.seconds for o in outcomes)
    lines = [
        f"# {title}",
        "",
        "## Bilan",
        "",
        "| Mesure | Résultat |",
        "|---|---|",
        f"| Bonne page parmi les 5 passages trouvés | {_percent(sum(o.found for o in answerable), len(answerable))} |",  # noqa: E501
        f"| Bonne page en 1re position | {_percent(sum(o.rank == 1 for o in answerable), len(answerable))} |",  # noqa: E501
        f"| Réponse juste | {_percent(sum(o.correct for o in answerable), len(answerable))} |",
        f"| Bonne page citée | {_percent(sum(o.cited_expected_page for o in answerable), len(answerable))} |",  # noqa: E501
        f"| Refus justes (réponse absente des documents) | {_percent(sum(o.correct for o in refusals), len(refusals))} |",  # noqa: E501
        f"| Refus à tort (la réponse existait) | {sum(o.refused for o in answerable)} |",
        f"| Temps moyen par question | {total_seconds / max(len(outcomes), 1):.1f} s |",
        "",
        f"Seuil de pertinence : {threshold}.",
        "",
        "## Détail",
        "",
        "| # | Question | Attendu | Rang | Similarité max | Verdict | Réponse |",
        "|---|---|---|---|---|---|---|",
    ]
    for n, o in enumerate(outcomes, start=1):
        expected = "refus" if o.test.refusal else f"{o.test.document} p. {o.test.page}"
        rank = "—" if o.test.refusal else (str(o.rank) if o.rank else "absent")
        verdict = "✅" if o.correct else "❌"
        shown = " ".join(o.answer.split())
        if len(shown) > MAX_SHOWN_ANSWER:
            shown = shown[: MAX_SHOWN_ANSWER - 1] + "…"
        shown = shown.replace("|", "\\|")
        lines.append(
            f"| {n} | {o.test.question} | {expected} | {rank} | "
            f"{o.best_similarity:.2f} | {verdict} | {shown} |"
        )
    return "\n".join(lines) + "\n"
