"""Tests du garde-fou de confidentialité.

Tous les documents et termes sont inventés et créés dans des dossiers temporaires.
"""

import subprocess
from pathlib import Path

import pytest

from jarvis.config import CONFIG_ENV_VAR
from jarvis.guard import (
    MAX_FILE_BYTES,
    StagedFile,
    check_files,
    document_terms,
    find_term,
    normalize,
    private_terms,
    read_staged_files,
    run_guard,
)


def rules(files: list[StagedFile], terms: set[str] | None = None) -> list[str]:
    """Renvoie les règles enfreintes, dans l'ordre."""
    return [violation.rule for violation in check_files(files, terms or set())]


# --- Normalisation et recherche des termes ----------------------------------


def test_normalize_ignores_case_accents_and_punctuation() -> None:
    assert normalize("Carte-Grise_DUPONT.été") == "carte grise dupont ete"


def test_find_term_matches_whole_words_only() -> None:
    assert find_term("Rendez-vous chez Mme DUPONT demain", {"dupont"}) == "dupont"
    assert find_term("le film de Dupontel", {"dupont"}) is None


def test_find_term_matches_across_separators() -> None:
    assert find_term("voir carte_grise-Dupont.pdf", {"carte grise dupont"}) == "carte grise dupont"


def test_document_terms_from_file_names(tmp_path: Path) -> None:
    """Les noms des documents, sous-dossiers compris, deviennent des termes.

    Les noms trop banals et les fichiers cachés sont ignorés.
    """
    (tmp_path / "Voiture").mkdir()
    (tmp_path / "Voiture" / "Carte grise Dupont.pdf").touch()
    (tmp_path / "devis.pdf").touch()  # trop court pour être un terme
    (tmp_path / ".DS_Store").touch()
    assert document_terms(tmp_path) == {"carte grise dupont"}


def test_private_terms_skip_comments_and_blank_lines(tmp_path: Path) -> None:
    terms_file = tmp_path / "termes.txt"
    terms_file.write_text("# mes termes\n\nJean Dupont\n  12 rue des Lilas  \n", encoding="utf-8")
    assert private_terms(terms_file) == {"jean dupont", "12 rue des lilas"}


# --- Règle 1 : documents hors de demo/ ---------------------------------------


@pytest.mark.parametrize("name", ["scan.pdf", "slides.PPTX", "photo.heic", "a/b/facture.jpeg"])
def test_document_outside_demo_is_blocked(name: str) -> None:
    assert rules([StagedFile(name, b"%PDF")]) == ["document hors de demo/"]


def test_document_in_demo_is_allowed() -> None:
    assert rules([StagedFile("demo/Voiture/notice.pdf", b"%PDF")]) == []


def test_small_fixture_is_allowed_but_big_one_is_blocked() -> None:
    assert rules([StagedFile("tests/fixtures/court.pdf", b"x" * 1000)]) == []
    assert rules([StagedFile("tests/fixtures/gros.pdf", b"x" * 2_000_000)]) == [
        "fichier de test trop gros"
    ]


# --- Règle 2 : configuration locale et données -------------------------------


def test_local_config_is_blocked() -> None:
    assert rules([StagedFile("config.toml", b"")]) == ["configuration locale"]
    assert rules([StagedFile("config.example.toml", b"")]) == []


def test_data_directory_is_blocked() -> None:
    assert rules([StagedFile("data/index.lance", b"")]) == ["données de Jarvis"]
    assert rules([StagedFile("src/jarvis/data.py", b"")]) == []


def test_configured_data_directory_inside_repo_is_blocked() -> None:
    files = [StagedFile("var/jarvis/db.sqlite", b"")]
    violations = check_files(files, set(), data_prefixes=["data", "var/jarvis"])
    assert [violation.rule for violation in violations] == ["données de Jarvis"]


# --- Règle 3 : taille ---------------------------------------------------------


def test_file_over_size_limit_is_blocked() -> None:
    assert rules([StagedFile("gros.bin", b"\x00" * (MAX_FILE_BYTES + 1))]) == ["fichier trop gros"]


# --- Règle 4 : termes privés --------------------------------------------------


def test_private_term_in_content_is_blocked() -> None:
    staged = StagedFile("notes.md", b"Contrat au nom de Jean DUPONT.")
    assert rules([staged], {"jean dupont"}) == ["terme privé dans le contenu"]


def test_private_term_in_name_is_blocked() -> None:
    assert rules([StagedFile("tests/jean_dupont.py", b"")], {"jean dupont"}) == [
        "terme privé dans le nom"
    ]


def test_binary_content_is_not_scanned_for_terms() -> None:
    staged = StagedFile("demo/notice.pdf", b"\x00\x01jean dupont")
    assert rules([staged], {"jean dupont"}) == []


def test_clean_file_passes() -> None:
    assert rules([StagedFile("src/jarvis/cli.py", b"print('ok')")], {"jean dupont"}) == []


# --- De bout en bout, dans un vrai dépôt Git temporaire ----------------------


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Un dépôt Git vide."""
    repo = tmp_path / "depot"
    repo.mkdir()
    git(repo, "init", "-q")
    return repo


def test_read_staged_files(repo: Path) -> None:
    """Seuls les fichiers ajoutés au commit sont lus, avec leur contenu indexé."""
    (repo / "ajoute.txt").write_text("bonjour", encoding="utf-8")
    (repo / "pas-ajoute.txt").write_text("ignoré", encoding="utf-8")
    git(repo, "add", "ajoute.txt")
    assert read_staged_files(repo) == [StagedFile("ajoute.txt", b"bonjour")]


def test_run_guard_blocks_and_passes(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Le garde-fou lit la configuration, trouve les termes et bloque le commit."""
    docs = tmp_path / "docs"
    (docs / "Administratif").mkdir(parents=True)
    (docs / "Administratif" / "avis impots dupont.pdf").touch()
    terms_file = tmp_path / "termes.txt"
    terms_file.write_text("12 rue des Lilas\n", encoding="utf-8")
    config = tmp_path / "config.toml"
    config.write_text(
        f'docs_dir = "{docs}"\nprivate_terms_file = "{terms_file}"\n', encoding="utf-8"
    )
    monkeypatch.setenv(CONFIG_ENV_VAR, str(config))
    monkeypatch.chdir(repo)

    (repo / "propre.md").write_text("Rien de personnel ici.", encoding="utf-8")
    git(repo, "add", "propre.md")
    assert run_guard() == 0

    (repo / "ticket.md").write_text(
        "Voir l'avis-impots-Dupont, 12 rue des lilas.", encoding="utf-8"
    )
    git(repo, "add", "ticket.md")
    assert run_guard() == 1
    err = capsys.readouterr().err
    assert "commit bloqué" in err
    assert "ticket.md" in err


def test_run_guard_warns_without_config(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Sans configuration, le garde-fou prévient mais applique quand même les autres règles."""
    monkeypatch.setenv(CONFIG_ENV_VAR, str(tmp_path / "absent.toml"))
    monkeypatch.setenv("HOME", str(tmp_path))  # aucune liste de termes privés
    monkeypatch.chdir(repo)
    (repo / "scan.pdf").write_bytes(b"%PDF")
    git(repo, "add", "scan.pdf")

    assert run_guard() == 1
    err = capsys.readouterr().err
    assert "config.toml introuvable" in err
    assert "document hors de demo/" in err


def test_run_guard_blocks_on_invalid_config(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "config.toml"
    config.write_text('docs_dir = "/docs"\nnum_ctx = 0\n', encoding="utf-8")
    monkeypatch.setenv(CONFIG_ENV_VAR, str(config))
    monkeypatch.chdir(repo)
    assert run_guard() == 1


def test_readme_images_are_allowed_but_small() -> None:
    ok = StagedFile("docs/images/interface.jpg", b"x" * 1000)
    assert check_files([ok], set()) == []
    big = StagedFile("docs/images/interface.png", b"x" * 2_000_000)
    assert [v.rule for v in check_files([big], set())] == ["illustration trop grosse"]
    pdf = StagedFile("docs/images/scan.pdf", b"x")
    assert [v.rule for v in check_files([pdf], set())] == ["document hors de demo/"]
