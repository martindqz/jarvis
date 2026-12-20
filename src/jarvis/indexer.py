"""Indexation du dossier des documents : `jarvis index` (ADR 0005 et 0008).

Pour chaque document :
1. on calcule son empreinte (SHA-256 de son contenu) ;
2. si elle n'a pas changé depuis la dernière indexation, on passe au suivant ;
3. sinon : lecture (Docling), découpage en passages, calcul des vecteurs
   (Ollama), puis remplacement de ses anciens passages par les nouveaux.

Les documents disparus du dossier voient leurs passages retirés. Une erreur
sur un document le met en état « erreur » sans arrêter les autres ; en
revanche, si Ollama est injoignable, on s'arrête : tous les documents
échoueraient de la même façon.
"""

import hashlib
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Protocol

from jarvis.chunker import chunk_document
from jarvis.ollama_client import OllamaError
from jarvis.reader import Element
from jarvis.registry import DocumentRegistry, IndexStatus
from jarvis.store import ChunkStore

SUPPORTED_EXTENSIONS = {".pdf"}  # PPTX et images : étape 3
EMBEDDING_BATCH = 16


class Reader(Protocol):
    def read(self, path: Path) -> list[Element]: ...


Embedder = Callable[[list[str]], Sequence[Sequence[float]]]
"""Calcule les vecteurs d'une liste de textes (le modèle d'embeddings, ou un faux en test)."""


@dataclass
class IndexSummary:
    """Ce qu'a fait une indexation, document par document."""

    added: list[str] = field(default_factory=list[str])
    updated: list[str] = field(default_factory=list[str])
    unchanged: list[str] = field(default_factory=list[str])
    removed: list[str] = field(default_factory=list[str])
    errors: dict[str, str] = field(default_factory=dict[str, str])
    chunks: int = 0
    """Passages ajoutés pendant cette indexation."""


def content_hash(path: Path) -> str:
    """L'empreinte SHA-256 du contenu d'un fichier, lu par blocs."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def find_documents(docs_dir: Path) -> Iterator[tuple[str, Path]]:
    """Les documents pris en charge, sous-dossiers compris, hors fichiers cachés.

    Renvoie des couples (chemin relatif au format « Voiture/assurance.pdf », chemin complet).
    """
    for path in sorted(docs_dir.rglob("*")):
        relative = path.relative_to(docs_dir)
        if any(part.startswith(".") for part in relative.parts):
            continue  # .DS_Store, dossiers cachés…
        if path.name.startswith("._") or not path.is_file():
            continue
        if path.suffix.lower() in SUPPORTED_EXTENSIONS:
            yield relative.as_posix(), path


def _embed(embedder: Embedder, texts: list[str]) -> list[Sequence[float]]:
    vectors: list[Sequence[float]] = []
    for start in range(0, len(texts), EMBEDDING_BATCH):
        vectors.extend(embedder(texts[start : start + EMBEDDING_BATCH]))
    return vectors


def index_folder(
    docs_dir: Path,
    *,
    registry: DocumentRegistry,
    store: ChunkStore,
    reader: Reader,
    embedder: Embedder,
    target_tokens: int,
    log: Callable[[str], None] = lambda _: None,
) -> IndexSummary:
    """Met l'index en accord avec le contenu du dossier des documents."""
    if not docs_dir.is_dir():
        raise FileNotFoundError(f"Dossier des documents introuvable : {docs_dir}")
    summary = IndexSummary()
    present: set[str] = set()

    for relative, path in find_documents(docs_dir):
        present.add(relative)
        digest = content_hash(path)
        record = registry.get(relative)
        # Même contenu, déjà traité : rien à refaire. Un document illisible reste signalé.
        if record is not None and record.content_hash == digest:
            if record.status is IndexStatus.INDEXED:
                summary.unchanged.append(relative)
                continue
            if record.status is IndexStatus.ERROR:
                summary.errors[relative] = record.error or "erreur inconnue"
                continue

        log(f"Indexation de {relative}…")
        registry.set_status(relative, digest, IndexStatus.PROCESSING)
        try:
            chunks = chunk_document(reader.read(path), PurePosixPath(relative), target_tokens)
            vectors = _embed(embedder, [chunk.text for chunk in chunks])
        except OllamaError:
            raise  # Ollama injoignable : inutile d'essayer les documents suivants
        except Exception as error:
            message = str(error) or type(error).__name__
            log(f"  erreur : {message}")
            store.delete_document(relative)  # son ancien contenu n'est plus valable
            registry.set_status(relative, digest, IndexStatus.ERROR, message)
            summary.errors[relative] = message
            continue

        store.delete_document(relative)
        store.add(chunks, vectors, digest)
        registry.set_status(relative, digest, IndexStatus.INDEXED)
        summary.chunks += len(chunks)
        (summary.added if record is None else summary.updated).append(relative)

    for record in registry.all():
        if record.path not in present:
            store.delete_document(record.path)
            registry.remove(record.path)
            summary.removed.append(record.path)

    if summary.added or summary.updated or summary.removed:
        store.rebuild_text_index()
    return summary


def format_summary(summary: IndexSummary, total_chunks: int) -> str:
    """Le bilan d'une indexation, en français."""
    lines = [
        f"Nouveaux documents : {len(summary.added)}",
        f"Documents modifiés : {len(summary.updated)}",
        f"Documents inchangés : {len(summary.unchanged)}",
        f"Documents retirés : {len(summary.removed)}",
        f"Documents en erreur : {len(summary.errors)}",
        f"Passages ajoutés : {summary.chunks} (total dans l'index : {total_chunks})",
    ]
    lines += [f"  - {path} : {message}" for path, message in summary.errors.items()]
    return "\n".join(lines)
