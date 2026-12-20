"""Garde-fou de confidentialité, lancé avant chaque commit (ADR 0011).

Il examine les fichiers ajoutés au commit et le bloque si l'un d'eux :

1. est un document (PDF, PPTX, image…) hors de `demo/` ;
2. est une configuration locale (`config.toml`) ou une donnée de Jarvis ;
3. dépasse 5 Mo ;
4. contient, dans son nom ou son contenu, un **terme privé** : le nom d'un de
   tes vrais documents (lu dans `docs_dir`) ou une ligne de ta liste de termes
   privés (`private_terms_file`).

La comparaison ignore les majuscules, les accents et la ponctuation :
« Carte-Grise_Dupont » et « carte grise dupont » sont identiques.

Pour contourner exceptionnellement le garde-fou : `git commit --no-verify`.
"""

import re
import subprocess
import sys
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from jarvis.config import DEFAULTS, ConfigError, load_config

DOCUMENT_EXTENSIONS = frozenset(
    {".pdf", ".pptx", ".ppt", ".jpg", ".jpeg", ".png", ".heic", ".docx", ".xlsx"}
)
DEMO_DIR = "demo"
FIXTURES_DIR = "tests/fixtures"
FIXTURE_MAX_BYTES = 1_000_000
# Illustrations du README (captures d'écran faites sur le corpus de démo ou de test).
IMAGES_DIR = "docs/images"
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg"})
MAX_FILE_BYTES = 5_000_000
# Un nom de document plus court (« scan », « devis ») est trop banal pour servir
# de terme privé : il bloquerait des commits sans raison.
MIN_DOCUMENT_TERM_LENGTH = 6
HOOKS_DIR = "scripts/hooks"


@dataclass(frozen=True)
class StagedFile:
    """Un fichier tel qu'il sera enregistré par le commit."""

    path: str
    """Chemin relatif à la racine du dépôt, avec des `/`."""
    content: bytes


@dataclass(frozen=True)
class Violation:
    """Une raison de bloquer le commit."""

    path: str
    rule: str
    detail: str


def normalize(text: str) -> str:
    """Met un texte sous une forme comparable.

    Minuscules, sans accents, et toute suite de caractères qui ne sont ni
    lettres ni chiffres devient une seule espace.
    """
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"[^0-9a-z]+", " ", without_accents).strip()


def document_terms(docs_dir: Path) -> set[str]:
    """Renvoie les noms (sans extension) des documents de `docs_dir`, normalisés."""
    terms: set[str] = set()
    for path in docs_dir.rglob("*"):
        if path.is_file() and not path.name.startswith("."):
            term = normalize(path.stem)
            if len(term) >= MIN_DOCUMENT_TERM_LENGTH:
                terms.add(term)
    return terms


def private_terms(terms_file: Path) -> set[str]:
    """Lit la liste des termes privés : une ligne par terme, `#` pour un commentaire."""
    terms: set[str] = set()
    for line in terms_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            term = normalize(line)
            if term:
                terms.add(term)
    return terms


def find_term(text: str, terms: Iterable[str]) -> str | None:
    """Renvoie le premier terme présent dans `text` (mots entiers), ou `None`."""
    padded = f" {normalize(text)} "
    for term in sorted(terms):
        if f" {term} " in padded:
            return term
    return None


def is_binary(content: bytes) -> bool:
    """Un fichier qui contient un octet nul au début est considéré comme binaire."""
    return b"\x00" in content[:8192]


def check_file(
    staged: StagedFile, terms: set[str], data_prefixes: Iterable[str]
) -> list[Violation]:
    """Applique les quatre règles à un fichier."""
    violations: list[Violation] = []
    path = PurePosixPath(staged.path)
    size = len(staged.content)
    in_demo = path.parts[0] == DEMO_DIR
    in_fixtures = staged.path.startswith(f"{FIXTURES_DIR}/")

    in_images = staged.path.startswith(f"{IMAGES_DIR}/") and path.suffix.lower() in IMAGE_EXTENSIONS

    if in_images and size > FIXTURE_MAX_BYTES:
        violations.append(
            Violation(
                staged.path,
                "illustration trop grosse",
                f"{size / 1e6:.1f} Mo (maximum {FIXTURE_MAX_BYTES / 1e6:.0f} Mo "
                f"dans {IMAGES_DIR}/)",
            )
        )
    elif path.suffix.lower() in DOCUMENT_EXTENSIONS and not in_demo and not in_images:
        if not in_fixtures:
            violations.append(
                Violation(
                    staged.path, "document hors de demo/", "seul demo/ peut contenir des documents"
                )
            )
        elif size > FIXTURE_MAX_BYTES:
            violations.append(
                Violation(
                    staged.path,
                    "fichier de test trop gros",
                    f"{size / 1e6:.1f} Mo (maximum {FIXTURE_MAX_BYTES / 1e6:.0f} Mo "
                    f"dans {FIXTURES_DIR}/)",
                )
            )

    if path.name == "config.toml":
        violations.append(
            Violation(
                staged.path, "configuration locale", "config.toml ne quitte jamais ta machine"
            )
        )
    if any(
        staged.path == prefix or staged.path.startswith(f"{prefix}/") for prefix in data_prefixes
    ):
        violations.append(
            Violation(staged.path, "données de Jarvis", "le dossier de données reste hors du dépôt")
        )

    if size > MAX_FILE_BYTES:
        violations.append(
            Violation(
                staged.path,
                "fichier trop gros",
                f"{size / 1e6:.1f} Mo (maximum {MAX_FILE_BYTES / 1e6:.0f} Mo)",
            )
        )

    term = find_term(staged.path, terms)
    if term is not None:
        violations.append(Violation(staged.path, "terme privé dans le nom", f"« {term} »"))
    elif not is_binary(staged.content):
        term = find_term(staged.content.decode("utf-8", errors="ignore"), terms)
        if term is not None:
            violations.append(Violation(staged.path, "terme privé dans le contenu", f"« {term} »"))

    return violations


def check_files(
    files: Iterable[StagedFile], terms: set[str], data_prefixes: Iterable[str] = ("data",)
) -> list[Violation]:
    """Applique les règles à tous les fichiers du commit."""
    prefixes = tuple(data_prefixes)
    return [violation for staged in files for violation in check_file(staged, terms, prefixes)]


def _git(repo_root: Path, *args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=repo_root, check=True, capture_output=True).stdout


def repo_root(start: Path | None = None) -> Path:
    """Renvoie la racine du dépôt Git qui contient `start` (le dossier courant par défaut)."""
    output = _git(start or Path.cwd(), "rev-parse", "--show-toplevel")
    return Path(output.decode().strip())


def read_staged_files(root: Path) -> list[StagedFile]:
    """Lit les fichiers ajoutés ou modifiés dans le commit en préparation."""
    names = _git(root, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    paths = [name for name in names.decode().split("\0") if name]
    return [StagedFile(path, _git(root, "show", f":{path}")) for path in paths]


def collect_terms(root: Path) -> tuple[set[str], list[Path], list[str]]:
    """Rassemble les termes privés et les dossiers de données d'après la configuration.

    Renvoie `(termes, dossiers_de_données, avertissements)`.
    Une configuration absente donne un avertissement ; une configuration invalide
    lève `ConfigError`, car le garde-fou ne doit pas tourner à moitié en silence.
    """
    warnings: list[str] = []
    docs_dir: Path | None = None
    data_dirs: list[Path] = []
    terms_file = Path(str(DEFAULTS["private_terms_file"])).expanduser()
    try:
        config = load_config()
    except ConfigError as error:
        if "introuvable" not in str(error):
            raise
        warnings.append(
            "config.toml introuvable : les noms de tes vrais documents ne sont pas vérifiés."
        )
    else:
        docs_dir = config.docs_dir
        data_dirs.append(config.data_dir)
        terms_file = config.private_terms_file

    terms: set[str] = set()
    if docs_dir is not None:
        if docs_dir.is_dir():
            terms |= document_terms(docs_dir)
        else:
            warnings.append(
                f"Dossier des documents introuvable ({docs_dir}) : "
                "les noms de tes vrais documents ne sont pas vérifiés."
            )
    if terms_file.is_file():
        terms |= private_terms(terms_file)
    else:
        warnings.append(
            f"Liste de termes privés introuvable ({terms_file}) : "
            "ton nom, ton adresse, etc. ne sont pas vérifiés."
        )
    return terms, data_dirs, warnings


def data_prefixes(root: Path, data_dirs: Iterable[Path]) -> list[str]:
    """Chemins à bloquer, relatifs au dépôt.

    `data/`, plus le dossier de données de la configuration s'il est dans le dépôt.
    """
    prefixes = ["data"]
    for data_dir in data_dirs:
        if data_dir.resolve().is_relative_to(root.resolve()):
            prefixes.append(data_dir.resolve().relative_to(root.resolve()).as_posix())
    return prefixes


def run_guard() -> int:
    """Vérifie le commit en préparation. Renvoie 0 s'il peut passer, 1 sinon."""
    root = repo_root()
    try:
        terms, data_dirs, warnings = collect_terms(root)
    except ConfigError as error:
        print(f"Garde-fou : configuration invalide, commit bloqué.\n{error}", file=sys.stderr)
        return 1
    for warning in warnings:
        print(f"Garde-fou — avertissement : {warning}", file=sys.stderr)

    violations = check_files(read_staged_files(root), terms, data_prefixes(root, data_dirs))
    if not violations:
        return 0
    print("Garde-fou : commit bloqué.", file=sys.stderr)
    for violation in violations:
        print(f"  ✗ {violation.path} : {violation.rule} ({violation.detail})", file=sys.stderr)
    print(
        "Retire ces fichiers du commit (git restore --staged <fichier>) ou corrige-les.",
        file=sys.stderr,
    )
    return 1


def install_hooks() -> int:
    """Fait utiliser à Git les hooks versionnés dans `scripts/hooks/`."""
    root = repo_root()
    hook = root / HOOKS_DIR / "pre-commit"
    if not hook.is_file():
        print(f"Hook introuvable : {hook}", file=sys.stderr)
        return 1
    _git(root, "config", "core.hooksPath", HOOKS_DIR)
    print(f"Garde-fou installé : Git utilise maintenant {HOOKS_DIR}/ pour ses hooks.")
    return 0
