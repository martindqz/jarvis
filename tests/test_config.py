"""Tests du chargement de la configuration."""

from pathlib import Path

import pytest

from jarvis.config import CONFIG_ENV_VAR, ConfigError, load_config, resolve_config_path

REPO_ROOT = Path(__file__).resolve().parent.parent


def write_config(directory: Path, content: str) -> Path:
    """Écrit un `config.toml` dans `directory` et renvoie son chemin."""
    path = directory / "config.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_minimal_config_uses_defaults(tmp_path: Path) -> None:
    """Seul `docs_dir` est obligatoire ; le reste prend sa valeur par défaut."""
    config = load_config(write_config(tmp_path, 'docs_dir = "/docs"'))

    assert config.docs_dir == Path("/docs")
    assert config.data_dir == Path.home() / "Library/Application Support/Jarvis"
    assert config.ollama_host == "http://127.0.0.1:11434"
    assert config.chat_model == "qwen3.5:9b"
    assert config.embedding_model == "qwen3-embedding:0.6b"
    assert config.num_ctx == 8192
    assert config.keep_alive == "30m"
    assert config.chunk_target_tokens == 350
    assert config.private_terms_file == Path.home() / ".config/jarvis/termes-prives.txt"


def test_full_config(tmp_path: Path) -> None:
    """Chaque clé fournie remplace sa valeur par défaut."""
    path = write_config(
        tmp_path,
        """
        docs_dir = "/docs"
        data_dir = "/data"
        ollama_host = "http://air.local:11434/"
        chat_model = "gemma4:12b"
        embedding_model = "embeddinggemma"
        num_ctx = 4096
        keep_alive = "1h"
        chunk_target_tokens = 300
        private_terms_file = "/secret/termes.txt"
        """,
    )
    config = load_config(path)

    assert config.data_dir == Path("/data")
    assert config.ollama_host == "http://air.local:11434"  # barre oblique finale retirée
    assert config.chat_model == "gemma4:12b"
    assert config.embedding_model == "embeddinggemma"
    assert config.num_ctx == 4096
    assert config.keep_alive == "1h"
    assert config.chunk_target_tokens == 300
    assert config.private_terms_file == Path("/secret/termes.txt")


def test_tilde_is_expanded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`~` désigne le dossier personnel."""
    monkeypatch.setenv("HOME", "/Users/demo")
    config = load_config(write_config(tmp_path, 'docs_dir = "~/JarvisDocs"'))
    assert config.docs_dir == Path("/Users/demo/JarvisDocs")


def test_relative_path_starts_from_config_directory(tmp_path: Path) -> None:
    """Un chemin relatif part du dossier qui contient le fichier de configuration."""
    config = load_config(write_config(tmp_path, 'docs_dir = "demo"'))
    assert config.docs_dir == tmp_path / "demo"


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="introuvable"):
        load_config(tmp_path / "config.toml")


def test_unreadable_toml(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="illisible"):
        load_config(write_config(tmp_path, "docs_dir = "))


def test_missing_docs_dir(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match=r"Clé obligatoire manquante.*docs_dir"):
        load_config(write_config(tmp_path, 'chat_model = "qwen3.5:9b"'))


def test_unknown_key_is_rejected(tmp_path: Path) -> None:
    """Une faute de frappe dans une clé est signalée au lieu d'être ignorée."""
    content = 'docs_dir = "/docs"\nchat_modle = "qwen3.5:9b"'
    with pytest.raises(ConfigError, match=r"Clé inconnue.*chat_modle"):
        load_config(write_config(tmp_path, content))


@pytest.mark.parametrize(
    ("line", "key"),
    [
        ("num_ctx = 0", "num_ctx"),
        ("num_ctx = -1", "num_ctx"),
        ('num_ctx = "8192"', "num_ctx"),
        ("num_ctx = true", "num_ctx"),
        ("chunk_target_tokens = 3.5", "chunk_target_tokens"),
        ('ollama_host = "127.0.0.1:11434"', "ollama_host"),
        ('chat_model = ""', "chat_model"),
        ('keep_alive = "   "', "keep_alive"),
        ("data_dir = 42", "data_dir"),
    ],
)
def test_invalid_value(tmp_path: Path, line: str, key: str) -> None:
    content = f'docs_dir = "/docs"\n{line}'
    with pytest.raises(ConfigError, match=rf"Valeur invalide.*« {key} »"):
        load_config(write_config(tmp_path, content))


def test_default_location_is_current_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(CONFIG_ENV_VAR, raising=False)
    monkeypatch.chdir(tmp_path)
    assert resolve_config_path() == tmp_path / "config.toml"


def test_env_var_takes_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`JARVIS_CONFIG` l'emporte sur le `config.toml` du dossier courant."""
    write_config(tmp_path, 'docs_dir = "/depuis-le-dossier-courant"')
    other_dir = tmp_path / "ailleurs"
    other_dir.mkdir()
    other_config = write_config(other_dir, 'docs_dir = "/depuis-la-variable"')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(CONFIG_ENV_VAR, str(other_config))

    assert load_config().docs_dir == Path("/depuis-la-variable")


def test_example_config_is_valid() -> None:
    """`config.example.toml` reste à jour avec le code."""
    config = load_config(REPO_ROOT / "config.example.toml")
    assert config.docs_dir == Path.home() / "JarvisDocs"
