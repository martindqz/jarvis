"""Point d'entrée de la commande `jarvis`.

On utilise `argparse`, de la bibliothèque standard : aucune dépendance de plus,
et il gère très bien les sous-commandes (`guard`, `bench`, `index`, `search`, `ask`, `serve`).
"""

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from jarvis import __version__, guard
from jarvis.config import ConfigError, load_config
from jarvis.ollama_client import OllamaError

if TYPE_CHECKING:
    from jarvis.answer import Done


def build_parser() -> argparse.ArgumentParser:
    """Construit l'analyseur de la ligne de commande."""
    parser = argparse.ArgumentParser(
        prog="jarvis",
        description=(
            "Assistant documentaire 100 % local : répond à partir de tes documents "
            "en citant le document et la page."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", title="commandes")

    guard_parser = commands.add_parser(
        "guard",
        help="vérifie que le commit en préparation ne contient aucune donnée personnelle",
        description=(
            "Garde-fou de confidentialité, lancé automatiquement avant chaque commit. "
            "Bloque les documents hors de demo/, config.toml, les données de Jarvis, "
            "les fichiers de plus de 5 Mo et les termes privés."
        ),
    )
    guard_parser.add_argument(
        "--install",
        action="store_true",
        help="installe le garde-fou dans Git (à faire une fois par clone du dépôt)",
    )

    bench_parser = commands.add_parser(
        "bench",
        help="mesure la vitesse des modèles et de Docling sur cette machine",
        description=(
            "Mesure le modèle de chat, le modèle d'embeddings et Docling, puis affiche "
            "un rapport en Markdown. Ollama doit être lancé et les modèles téléchargés."
        ),
    )
    bench_parser.add_argument(
        "--pdf-dir",
        type=Path,
        help="dossier de PDF publics pour mesurer Docling (inclure un PDF scanné)",
    )
    bench_parser.add_argument(
        "--runs", type=int, default=3, help="nombre d'essais du modèle de chat (défaut : 3)"
    )
    bench_parser.add_argument(
        "--output", type=Path, help="enregistre aussi le rapport dans ce fichier"
    )

    index_parser = commands.add_parser(
        "index",
        help="indexe les documents (PDF, PPTX, images) du dossier des documents",
        description=(
            "Lit les documents du dossier des documents (docs_dir), les découpe en passages et "
            "remplit l'index. Seuls les documents nouveaux ou modifiés sont relus ; les "
            "documents disparus sont retirés. Ollama doit être lancé."
        ),
    )
    index_parser.add_argument(
        "--every",
        type=int,
        metavar="SECONDES",
        help="recommence toutes les SECONDES secondes, sans s'arrêter (indexeur en service)",
    )

    search_parser = commands.add_parser(
        "search",
        help="montre les passages trouvés pour une question, sans le modèle de chat",
        description="Recherche hybride (sens + mots-clés) des 5 passages les plus pertinents.",
    )
    search_parser.add_argument("question")
    search_parser.add_argument(
        "--folder",
        action="append",
        dest="folders",
        help="ne chercher que dans ce dossier thématique (sous-dossiers compris) ; répétable",
    )

    ask_parser = commands.add_parser(
        "ask",
        help="pose une question : réponse en français avec les sources citées",
        description="Cherche les passages pertinents puis fait répondre le modèle de chat.",
    )
    ask_parser.add_argument("question")
    ask_parser.add_argument(
        "--folder",
        action="append",
        dest="folders",
        help="ne chercher que dans ce dossier thématique (sous-dossiers compris) ; répétable",
    )

    eval_parser = commands.add_parser(
        "eval",
        help="mesure la qualité des réponses avec des questions-tests",
        description=(
            "Pose chaque question-test et vérifie la page trouvée, la réponse et les refus. "
            "Ollama doit être lancé et les documents indexés."
        ),
    )
    eval_parser.add_argument(
        "--questions",
        type=Path,
        default=Path("demo/questions.toml"),
        help="fichier des questions-tests (par défaut : demo/questions.toml)",
    )
    eval_parser.add_argument("--output", type=Path, help="écrit aussi le rapport dans ce fichier")
    eval_parser.add_argument(
        "--chat-model", help="modèle de réponse à évaluer, à la place de celui du config.toml"
    )
    eval_parser.add_argument(
        "--threshold", type=float, help="seuil de pertinence à évaluer (entre 0 et 1)"
    )

    commands.add_parser(
        "serve",
        help="lance l'interface web",
        description=(
            "Lance le serveur web (adresse et port : web_host et web_port dans config.toml). "
            "Ollama doit être lancé."
        ),
    )
    return parser


def _eval(
    questions_path: Path, output: Path | None, chat_model: str | None, threshold: float | None
) -> int:
    import dataclasses
    from functools import partial

    from jarvis.answer import answer_question
    from jarvis.evaluate import (
        Outcome,
        QuestionsError,
        evaluate_question,
        format_report,
        load_questions,
    )
    from jarvis.search import hybrid_search
    from jarvis.services import open_services

    try:
        questions = load_questions(questions_path)
        config = load_config()
    except (QuestionsError, ConfigError) as error:
        print(error, file=sys.stderr)
        return 1
    if chat_model:
        config = dataclasses.replace(config, chat_model=chat_model)
    if threshold is not None:
        config = dataclasses.replace(config, relevance_threshold=threshold)
    services = open_services(config)
    search = partial(hybrid_search, services.store, services.embedder)
    answer = partial(
        answer_question,
        store=services.store,
        embedder=services.embedder,
        chat=services.chat,
        relevance_threshold=config.relevance_threshold,
    )
    outcomes: list[Outcome] = []
    try:
        for n, test in enumerate(questions, start=1):
            outcome = evaluate_question(test, search, answer)
            _log(f"[{n}/{len(questions)}] {'✅' if outcome.correct else '❌'} {test.question}")
            outcomes.append(outcome)
    except OllamaError as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        services.registry.close()
    report = format_report(
        outcomes,
        title=f"Évaluation de {config.chat_model}",
        threshold=config.relevance_threshold,
    )
    print(report)
    if output:
        output.write_text(report, encoding="utf-8")
    return 0


def _serve() -> int:
    import uvicorn

    from jarvis.services import open_services
    from jarvis.web import check_listen_address, create_app

    try:
        config = load_config()
        check_listen_address(config.web_host, config.web_password)
    except (ConfigError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    _log(f"Jarvis : http://{config.web_host}:{config.web_port}")
    uvicorn.run(create_app(open_services(config)), host=config.web_host, port=config.web_port)
    return 0


def _log(message: str) -> None:
    print(message, file=sys.stderr)


def _index(every: int | None) -> int:
    # Imports tardifs : Docling et LanceDB sont lourds, inutile de les charger pour `--help`.
    from jarvis.indexer import format_summary, index_folder
    from jarvis.reader import DocumentReader
    from jarvis.services import open_services

    try:
        services = open_services(load_config())
    except ConfigError as error:
        print(error, file=sys.stderr)
        return 1
    reader = DocumentReader()  # gardé d'un passage à l'autre : Docling n'est chargé qu'une fois
    while True:
        try:
            summary = index_folder(
                services.config.docs_dir,
                registry=services.registry,
                store=services.store,
                reader=reader,
                embedder=services.embedder,
                target_tokens=services.config.chunk_target_tokens,
                log=_log,
            )
        except (OllamaError, FileNotFoundError) as error:
            print(error, file=sys.stderr)
            if every is None:
                return 1
        else:
            changed = summary.added or summary.updated or summary.removed or summary.errors
            if every is None or changed:
                print(format_summary(summary, services.store.count()), flush=True)
            if every is None:
                return 1 if summary.errors else 0
        # Indexeur en service : on revérifie le dossier régulièrement. Un document
        # inchangé ne coûte que le calcul de son empreinte.
        time.sleep(every)


def _search(question: str, folders: list[str] | None) -> int:
    from jarvis.search import format_results, hybrid_search
    from jarvis.services import open_services

    try:
        services = open_services(load_config())
        results = hybrid_search(services.store, services.embedder, question, folders=folders)
    except (ConfigError, OllamaError) as error:
        print(error, file=sys.stderr)
        return 1
    print(format_results(results))
    return 0


def _ask(question: str, folders: list[str] | None) -> int:
    from jarvis.answer import Done, Reformulated, Sources, Token, answer_question
    from jarvis.services import open_services

    try:
        services = open_services(load_config())
        sources: list[str] = []
        for event in answer_question(
            question,
            store=services.store,
            embedder=services.embedder,
            chat=services.chat,
            relevance_threshold=services.config.relevance_threshold,
            folders=folders,
        ):
            match event:
                case Reformulated(question=standalone):
                    _log(f"(question reformulée : {standalone})")
                case Sources(results=results):
                    sources = [f"{r.document_path}, page {r.page}" for r in results]
                case Token(text=text):
                    print(text, end="", flush=True)
                case Done() as done:
                    _print_done(done, sources)
    except (ConfigError, OllamaError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


def _print_done(done: "Done", sources: list[str]) -> None:
    if done.refused:
        if not sources:  # refus avant le modèle : rien n'a encore été affiché
            print(done.answer)
        else:
            print("\n\n(Aucune citation valide : réponse traitée comme « je ne trouve pas ».)")
        if done.nearest:
            print("\nDocuments les plus proches :")
            for path in done.nearest:
                print(f"  - {path}")
    else:
        print("\n\nSources :")
        for number in done.cited:
            print(f"  [{number}] {sources[number - 1]}")
    if done.invalid:
        numbers = ", ".join(f"[{n}]" for n in done.invalid)
        print(f"Citations invalides ignorées : {numbers}")
    sys.stdout.flush()  # la sortie standard passe avant les temps, écrits sur stderr
    _log(f"(recherche : {done.search_seconds:.1f} s, réponse : {done.answer_seconds:.1f} s)")


def _bench(pdf_dir: Path | None, runs: int, output: Path | None) -> int:
    from jarvis.bench import render_report, run_bench  # import tardif : Docling est lourd

    try:
        config = load_config()
        report = run_bench(
            config, pdf_dir=pdf_dir, runs=runs, log=lambda m: print(m, file=sys.stderr)
        )
    except (ConfigError, OllamaError) as error:
        print(error, file=sys.stderr)
        return 1
    text = render_report(report)
    print(text)
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8")
        print(f"Rapport enregistré dans {output}", file=sys.stderr)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Lance la commande et renvoie son code de sortie.

    Sans sous-commande, affiche l'aide.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "guard":
        return guard.install_hooks() if args.install else guard.run_guard()
    if args.command == "index":
        return _index(args.every)
    if args.command == "serve":
        return _serve()
    if args.command == "eval":
        return _eval(args.questions, args.output, args.chat_model, args.threshold)
    if args.command == "search":
        return _search(args.question, args.folders)
    if args.command == "ask":
        return _ask(args.question, args.folders)
    if args.command == "bench":
        return _bench(args.pdf_dir, args.runs, args.output)
    parser.print_help()
    return 0
