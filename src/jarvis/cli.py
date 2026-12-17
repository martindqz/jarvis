"""Point d'entrée de la commande `jarvis`.

On utilise `argparse`, de la bibliothèque standard : aucune dépendance de plus,
et il gère très bien les sous-commandes (`guard`, puis `index`, `search`, `ask`…).
"""

import argparse
from collections.abc import Sequence

from jarvis import __version__, guard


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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Lance la commande et renvoie son code de sortie.

    Sans sous-commande, affiche l'aide.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "guard":
        return guard.install_hooks() if args.install else guard.run_guard()
    parser.print_help()
    return 0
