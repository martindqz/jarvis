"""Point d'entrée de la commande `jarvis`.

On utilise `argparse`, de la bibliothèque standard : aucune dépendance de plus,
et il gère très bien les sous-commandes (`guard`, `bench`, `index`, puis `search`, `ask`…).
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from jarvis import __version__, guard
from jarvis.config import ConfigError, load_config
from jarvis.ollama_client import OllamaError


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

    commands.add_parser(
        "index",
        help="indexe les PDF du dossier des documents",
        description=(
            "Lit les PDF du dossier des documents (docs_dir), les découpe en passages et "
            "remplit l'index. Seuls les documents nouveaux ou modifiés sont relus ; les "
            "documents disparus sont retirés. Ollama doit être lancé."
        ),
    )
    return parser


def _index() -> int:
    # Imports tardifs : Docling et LanceDB sont lourds, inutile de les charger pour `--help`.
    from jarvis.indexer import INDEX_DIRNAME, REGISTRY_FILENAME, format_summary, index_folder
    from jarvis.ollama_client import OllamaClient
    from jarvis.reader import DocumentReader
    from jarvis.registry import DocumentRegistry
    from jarvis.store import ChunkStore

    def log(message: str) -> None:
        print(message, file=sys.stderr)

    try:
        config = load_config()
        client = OllamaClient(config.ollama_host)
        store = ChunkStore(config.data_dir / INDEX_DIRNAME)
        registry = DocumentRegistry(config.data_dir / REGISTRY_FILENAME)
        try:
            summary = index_folder(
                config.docs_dir,
                registry=registry,
                store=store,
                reader=DocumentReader(),
                embedder=lambda texts: client.embed(config.embedding_model, texts),
                target_tokens=config.chunk_target_tokens,
                log=log,
            )
        finally:
            registry.close()
    except (ConfigError, OllamaError, FileNotFoundError) as error:
        print(error, file=sys.stderr)
        return 1
    print(format_summary(summary, store.count()))
    return 1 if summary.errors else 0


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
        return _index()
    if args.command == "bench":
        return _bench(args.pdf_dir, args.runs, args.output)
    parser.print_help()
    return 0
