"""Découpeur : transforme les éléments d'un document en passages (ADR 0004).

Règles :
- un passage regroupe des éléments consécutifs d'**une seule page**, pour que la
  page citée soit toujours exacte ;
- il vise `target_tokens` (350 par défaut) et ne dépasse pas environ 400 tokens ;
- un paragraphe trop long est coupé entre deux phrases ;
- un tableau reste entier ; s'il est vraiment trop gros, il est coupé par
  lignes en répétant son en-tête ;
- chaque passage commence par son contexte : « Dossier > Fichier > Section ».

C'est une fonction pure : ni Docling, ni Ollama, ni fichier. On la teste donc
avec des éléments construits à la main.
"""

import math
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import groupby
from pathlib import PurePosixPath

from jarvis.reader import Element, ElementKind

# Nombre moyen de caractères par token, mesuré avec Qwen sur du français
# (`jarvis bench`, ADR 0002) : on compte les caractères au lieu d'appeler le
# tokenizer du modèle. C'est une approximation, suffisante pour viser une taille.
CHARS_PER_TOKEN = 5.4
# Un passage peut dépasser la cible de 15 % (350 → 402 tokens).
MAX_OVERSHOOT = 1.15
# Un tableau reste entier jusqu'à 3 fois la cible ; au-delà, il est coupé par lignes.
MAX_TABLE_FACTOR = 3

_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")


@dataclass(frozen=True)
class Chunk:
    """Un passage : ce qu'on cherche et ce qu'on cite."""

    document_path: str
    """Chemin du document, relatif au dossier des documents (« Voiture/assurance.pdf »)."""
    folder: str
    """Dossier thématique : le dossier du document (« Voiture »), vide à la racine."""
    page: int
    header: str
    """Contexte du passage : « Voiture > assurance.pdf > Garanties »."""
    body: str
    """Le texte des éléments, sans le contexte."""

    @property
    def text(self) -> str:
        """Le texte complet, contexte en tête : c'est lui qu'on indexe."""
        return f"{self.header}\n\n{self.body}"


def estimate_tokens(text: str) -> int:
    """Estime le nombre de tokens d'un texte à partir de son nombre de caractères."""
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def chunk_header(document_path: PurePosixPath, section: str | None) -> str:
    """Construit le contexte « Dossier > Sous-dossier > Fichier > Section »."""
    parts = [*document_path.parent.parts, document_path.name]
    if section:
        parts.append(section)
    return " > ".join(parts)


@dataclass(frozen=True)
class _Piece:
    """Un morceau prêt à être rangé dans un passage : jamais coupé ensuite."""

    text: str
    kind: ElementKind
    section: str | None

    @property
    def tokens(self) -> int:
        return estimate_tokens(self.text)


def _split_long_text(text: str, max_tokens: int) -> list[str]:
    """Coupe un texte entre deux phrases, en morceaux d'au plus `max_tokens`."""
    pieces: list[str] = []
    current = ""
    for sentence in _SENTENCE_END.split(text):
        # Une phrase plus longue que la limite (rare) est coupée entre deux mots.
        for part in _split_by_words(sentence, max_tokens):
            candidate = f"{current} {part}" if current else part
            if current and estimate_tokens(candidate) > max_tokens:
                pieces.append(current)
                current = part
            else:
                current = candidate
    if current:
        pieces.append(current)
    return pieces


def _split_by_words(text: str, max_tokens: int) -> Iterator[str]:
    if estimate_tokens(text) <= max_tokens:
        yield text
        return
    current = ""
    for word in text.split():
        candidate = f"{current} {word}" if current else word
        if current and estimate_tokens(candidate) > max_tokens:
            yield current
            current = word
        else:
            current = candidate
    if current:
        yield current


def _split_table(markdown: str, max_tokens: int) -> list[str]:
    """Coupe un tableau Markdown par lignes, en répétant l'en-tête dans chaque morceau."""
    lines = markdown.splitlines()
    if len(lines) <= 3:  # en-tête, séparateur, une seule ligne : rien à couper
        return [markdown]
    header, rows = lines[:2], lines[2:]
    pieces: list[str] = []
    current: list[str] = []
    for row in rows:
        if current and estimate_tokens("\n".join([*header, *current, row])) > max_tokens:
            pieces.append("\n".join([*header, *current]))
            current = []
        current.append(row)
    pieces.append("\n".join([*header, *current]))
    return pieces


def _pieces(elements: Iterable[Element], target_tokens: int) -> Iterator[_Piece]:
    """Transforme les éléments d'une page en morceaux qui tiennent dans un passage."""
    max_tokens = int(target_tokens * MAX_OVERSHOOT)
    for element in elements:
        text = element.text.strip()
        if not text:
            continue
        if element.kind is ElementKind.TABLE:
            if estimate_tokens(text) <= target_tokens * MAX_TABLE_FACTOR:
                parts = [text]
            else:
                parts = _split_table(text, max_tokens)
        elif element.kind is ElementKind.PARAGRAPH and estimate_tokens(text) > max_tokens:
            parts = _split_long_text(text, target_tokens)
        else:
            parts = [text]
        for part in parts:
            yield _Piece(part, element.kind, element.section)


def _group_pieces(pieces: list[_Piece], target_tokens: int) -> Iterator[list[_Piece]]:
    """Range les morceaux d'une page dans des passages d'environ `target_tokens`."""
    max_tokens = int(target_tokens * MAX_OVERSHOOT)
    current: list[_Piece] = []
    size = 0
    for piece in pieces:
        if current and size + piece.tokens > max_tokens:
            # Un titre ne reste pas seul en fin de passage : il part avec la suite.
            carried: list[_Piece] = []
            while current and current[-1].kind is ElementKind.HEADING:
                carried.insert(0, current.pop())
            if current:
                yield current
            current = carried
            size = sum(p.tokens for p in current)
        current.append(piece)
        size += piece.tokens
    if current:
        yield current


def chunk_document(
    elements: Iterable[Element],
    document_path: PurePosixPath,
    target_tokens: int = 350,
) -> list[Chunk]:
    """Découpe les éléments d'un document en passages d'une seule page.

    `document_path` est le chemin du document relatif au dossier des documents :
    son dossier devient le dossier thématique et apparaît dans le contexte.
    """
    folder = document_path.parent.as_posix()
    folder = "" if folder == "." else folder
    chunks: list[Chunk] = []
    # `groupby` regroupe les éléments consécutifs d'une même page.
    for page, page_elements in groupby(elements, key=lambda e: e.page):
        pieces = list(_pieces(page_elements, target_tokens))
        for group in _group_pieces(pieces, target_tokens):
            chunks.append(
                Chunk(
                    document_path=document_path.as_posix(),
                    folder=folder,
                    page=page,
                    header=chunk_header(document_path, group[0].section),
                    body="\n\n".join(p.text for p in group),
                )
            )
    return chunks
