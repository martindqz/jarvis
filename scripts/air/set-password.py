"""Demande le mot de passe de l'interface web et l'écrit dans `config.toml`.

Le mot de passe est tapé sans s'afficher et n'apparaît dans aucune commande.

    uv run python scripts/air/set-password.py
"""

import getpass
import json
import re
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[2] / "config.toml"


def main() -> None:
    password = getpass.getpass("Mot de passe de l'interface Jarvis : ")
    if len(password) < 8:
        raise SystemExit("Trop court : 8 caractères au moins.")
    if getpass.getpass("Encore une fois : ") != password:
        raise SystemExit("Les deux mots de passe sont différents.")
    text = CONFIG.read_text(encoding="utf-8")
    # json.dumps donne une chaîne entre guillemets valable aussi en TOML.
    line = f"web_password = {json.dumps(password, ensure_ascii=False)}"
    text, count = re.subn(r"^web_password = .*$", lambda _: line, text, flags=re.MULTILINE)
    if count != 1:
        raise SystemExit(f"Ligne web_password introuvable dans {CONFIG}.")
    CONFIG.write_text(text, encoding="utf-8")
    print(f"Mot de passe enregistré dans {CONFIG}.")


if __name__ == "__main__":
    main()
