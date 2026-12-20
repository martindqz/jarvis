"""Petits outils sur les pages d'un PDF, avec `pypdfium2` (installé avec Docling).

Sert à reconnaître un PDF scanné, à lire un scan page par page, et à fabriquer
l'image d'une page pour le panneau des sources de l'interface web (ADR 0007).
"""

# pypdfium2 n'a pas d'annotations de types complètes : vérification simple ici.
# pyright: basic

import io
from pathlib import Path

import pypdfium2 as pdfium

POINTS_PER_INCH = 72


class PdfPageError(Exception):
    """Le PDF ou la page demandée est illisible."""


def _open(path: Path) -> pdfium.PdfDocument:
    try:
        return pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as error:
        raise PdfPageError(f"PDF illisible : {path.name}") from error


def text_stats(path: Path) -> tuple[int, int]:
    """Nombre de pages et nombre de caractères de texte (hors OCR) du PDF."""
    document = _open(path)
    try:
        pages = len(document)
        chars = sum(len(document[i].get_textpage().get_text_range().strip()) for i in range(pages))
    finally:
        document.close()
    return pages, chars


def page_count(path: Path) -> int:
    document = _open(path)
    try:
        return len(document)
    finally:
        document.close()


def render_page_png(path: Path, page: int, dpi: int) -> bytes:
    """L'image PNG d'une page (numérotée à partir de 1)."""
    document = _open(path)
    try:
        if not 1 <= page <= len(document):
            raise PdfPageError(f"Page {page} absente de {path.name}")
        scale: float = dpi / POINTS_PER_INCH
        image = document[page - 1].render(scale=scale).to_pil()  # pyright: ignore[reportArgumentType]
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()
    finally:
        document.close()
