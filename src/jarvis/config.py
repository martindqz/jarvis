"""Chargement de la configuration locale de Jarvis.

Chaque machine a son propre fichier `config.toml`, jamais commité
(voir `config.example.toml`). On le cherche, dans l'ordre :

1. au chemin donné par la variable d'environnement `JARVIS_CONFIG` ;
2. sinon, dans le dossier courant (`./config.toml`).

Toutes les erreurs sont levées sous forme de `ConfigError`, avec un message
en français qui dit quoi corriger.
"""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CONFIG_ENV_VAR = "JARVIS_CONFIG"
DEFAULT_CONFIG_FILENAME = "config.toml"

# Valeurs utilisées quand une clé est absente du fichier.
# `docs_dir` n'en a pas : il est obligatoire.
DEFAULTS: dict[str, str | int | float] = {
    "data_dir": "~/Library/Application Support/Jarvis",
    "ollama_host": "http://127.0.0.1:11434",
    "chat_model": "qwen3.5:9b",
    "embedding_model": "qwen3-embedding:0.6b",
    "num_ctx": 8192,
    "keep_alive": "30m",
    "chunk_target_tokens": 350,
    "private_terms_file": "~/.config/jarvis/termes-prives.txt",
    "relevance_threshold": 0.45,
    "web_host": "127.0.0.1",
    "web_port": 8000,
    "web_password": "",
}
REQUIRED_KEYS = ("docs_dir",)
KNOWN_KEYS = frozenset(DEFAULTS) | frozenset(REQUIRED_KEYS)


class ConfigError(Exception):
    """Configuration absente, illisible ou invalide."""


@dataclass(frozen=True)
class Config:
    """Réglages de Jarvis pour cette machine."""

    docs_dir: Path
    """Dossier des documents ; ses sous-dossiers sont les dossiers thématiques."""
    data_dir: Path
    """Dossier des données (index LanceDB, bases SQLite), hors du dépôt."""
    ollama_host: str
    """Adresse du serveur Ollama, sans barre oblique finale."""
    chat_model: str
    embedding_model: str
    num_ctx: int
    """Nombre de tokens que le modèle de chat lit d'un coup."""
    keep_alive: str
    """Durée de maintien du modèle de chat en mémoire, au format d'Ollama (`30m`, `1h`…)."""
    chunk_target_tokens: int
    """Taille visée d'un passage, en tokens."""
    private_terms_file: Path
    """Liste des termes privés du garde-fou, hors du dépôt."""
    relevance_threshold: float
    """Similarité minimale (0 à 1) du meilleur passage pour appeler le modèle (ADR 0006)."""
    web_host: str
    """Adresse d'écoute du serveur web : 127.0.0.1 (ce Mac seulement) ou 0.0.0.0 (réseau local)."""
    web_port: int
    web_password: str
    """Mot de passe de l'interface web ; vide = pas de mot de passe (ce Mac seulement)."""


def resolve_config_path() -> Path:
    """Renvoie le chemin du fichier de configuration à utiliser."""
    from_env = os.environ.get(CONFIG_ENV_VAR)
    if from_env:
        return Path(from_env).expanduser()
    return Path.cwd() / DEFAULT_CONFIG_FILENAME


def load_config(path: Path | None = None) -> Config:
    """Lit et valide la configuration.

    Sans chemin explicite, utilise `resolve_config_path()`.
    """
    source = path if path is not None else resolve_config_path()
    try:
        with source.open("rb") as file:
            raw = tomllib.load(file)
    except FileNotFoundError:
        raise ConfigError(
            f"Fichier de configuration introuvable : {source}\n"
            "Copie `config.example.toml` en `config.toml` et adapte-le, "
            f"ou indique un autre fichier avec la variable {CONFIG_ENV_VAR}."
        ) from None
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"Fichier de configuration illisible ({source}) : {error}") from None
    return parse_config(raw, source)


def parse_config(raw: dict[str, Any], source: Path) -> Config:
    """Valide le contenu d'un fichier de configuration déjà lu.

    Les chemins relatifs partent du dossier qui contient `source`.
    """
    unknown = sorted(set(raw) - KNOWN_KEYS)
    if unknown:
        keys = ", ".join(f"« {key} »" for key in unknown)
        raise ConfigError(f"Clé inconnue dans {source} : {keys}. Vérifie l'orthographe.")

    reader = _Reader(raw, source)
    return Config(
        docs_dir=reader.path("docs_dir"),
        data_dir=reader.path("data_dir"),
        ollama_host=reader.url("ollama_host"),
        chat_model=reader.text("chat_model"),
        embedding_model=reader.text("embedding_model"),
        num_ctx=reader.positive_int("num_ctx"),
        keep_alive=reader.text("keep_alive"),
        chunk_target_tokens=reader.positive_int("chunk_target_tokens"),
        private_terms_file=reader.path("private_terms_file"),
        relevance_threshold=reader.unit_float("relevance_threshold"),
        web_host=reader.text("web_host"),
        web_port=reader.positive_int("web_port"),
        web_password=reader.optional_text("web_password"),
    )


class _Reader:
    """Lit une clé, applique sa valeur par défaut et vérifie son type."""

    def __init__(self, raw: dict[str, Any], source: Path) -> None:
        self._raw = raw
        self._source = source

    def _value(self, key: str) -> object:
        if key in self._raw:
            return self._raw[key]
        if key in DEFAULTS:
            return DEFAULTS[key]
        raise ConfigError(f"Clé obligatoire manquante dans {self._source} : « {key} ».")

    def _invalid(self, key: str, expected: str, value: object) -> ConfigError:
        return ConfigError(
            f"Valeur invalide dans {self._source} : « {key} » doit être {expected} "
            f"(reçu : {value!r})."
        )

    def optional_text(self, key: str) -> str:
        value = self._value(key)
        if not isinstance(value, str):
            raise self._invalid(key, "un texte", value)
        return value

    def unit_float(self, key: str) -> float:
        value = self._value(key)
        if isinstance(value, bool) or not isinstance(value, int | float) or not 0 <= value <= 1:
            raise self._invalid(key, "un nombre entre 0 et 1", value)
        return float(value)

    def text(self, key: str) -> str:
        value = self._value(key)
        if not isinstance(value, str) or not value.strip():
            raise self._invalid(key, "un texte non vide", value)
        return value.strip()

    def path(self, key: str) -> Path:
        path = Path(self.text(key)).expanduser()
        if not path.is_absolute():
            path = self._source.parent / path
        return path

    def url(self, key: str) -> str:
        value = self.text(key)
        if not value.startswith(("http://", "https://")):
            raise self._invalid(key, "une adresse commençant par http:// ou https://", value)
        return value.rstrip("/")

    def positive_int(self, key: str) -> int:
        value = self._value(key)
        # `True` est un entier en Python : on l'exclut explicitement.
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise self._invalid(key, "un entier strictement positif", value)
        return value
