"""Point d'entrée de la commande `jarvis`.

On utilise `argparse`, de la bibliothèque standard : aucune dépendance de plus,
et il gère très bien les sous-commandes qui viendront (`index`, `search`, `ask`…).
"""

import argparse
from collections.abc import Sequence

from jarvis import __version__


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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Lance la commande et renvoie son code de sortie.

    Sans sous-commande, affiche l'aide.
    """
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0
