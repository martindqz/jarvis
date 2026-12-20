"""Lecture d'un document avec Docling : une liste d'éléments, chacun avec sa page (ADR 0003).

Docling analyse la mise en page de chaque page et reconnaît des éléments :
titres, paragraphes, tableaux… On les ramène à trois types simples, avec le
numéro de page (à partir de 1) et le titre de la section en cours, dont le
découpeur aura besoin pour former les passages (ADR 0004).

Formats : PDF (texte ou scanné), PPTX (une diapo = une page) et images
(JPG, PNG, HEIC : une image = la page 1).
"""

import subprocess
import sys
import tempfile
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

from jarvis.pdf_pages import PdfPageError, page_count, render_page_png, text_stats

if TYPE_CHECKING:
    from docling.document_converter import DocumentConverter
    from docling_core.types.doc.document import DoclingDocument


class ElementKind(StrEnum):
    HEADING = "heading"
    """Titre du document ou d'une section."""
    PARAGRAPH = "paragraph"
    """Texte courant, élément de liste, légende, note…"""
    TABLE = "table"
    """Tableau, rendu en Markdown."""


@dataclass(frozen=True)
class Element:
    """Un morceau reconnu par Docling dans une page."""

    page: int
    kind: ElementKind
    text: str
    section: str | None
    """Titre de la section en cours (le dernier titre rencontré), ou `None` avant le premier."""


class ReadError(Exception):
    """Le document ne peut pas être lu."""


# Longueur maximale des détails techniques dans un message d'erreur.
MAX_ERROR_DETAILS = 120

# Étiquettes de Docling transformées en titres ; les tableaux sont traités à part.
_HEADING_LABELS = {"title", "section_header"}
# Étiquettes ignorées : en-têtes et pieds de page répétés, images sans texte, sommaire.
_IGNORED_LABELS = {"page_header", "page_footer", "picture", "chart", "document_index"}


def elements_from_docling(document: "DoclingDocument") -> list[Element]:
    """Transforme un document Docling en éléments, dans l'ordre de lecture."""
    from docling_core.types.doc.items.table.table import TableItem
    from docling_core.types.doc.items.text import ListItem, TextItem

    elements: list[Element] = []
    section: str | None = None
    # `traverse_pictures` : le texte reconnu dans une image (photo, scan) est gardé.
    for item, _level in document.iterate_items(traverse_pictures=True):
        if not isinstance(item, TextItem | TableItem):
            continue
        label = item.label.value
        if label in _IGNORED_LABELS:
            continue
        if not item.prov:  # élément sans position : impossible de citer sa page
            continue
        page = item.prov[0].page_no

        if isinstance(item, TableItem):
            text = item.export_to_markdown(doc=document).strip()
            kind = ElementKind.TABLE
        elif label in _HEADING_LABELS:
            text = item.text.strip()
            kind = ElementKind.HEADING
            if text:
                section = text
        else:
            text = item.text.strip()
            if isinstance(item, ListItem) and text:
                text = f"- {text}"
            kind = ElementKind.PARAGRAPH

        if text:
            elements.append(Element(page=page, kind=kind, text=text, section=section))
    return elements


SUPPORTED_EXTENSIONS = frozenset({".pdf", ".pptx", ".jpg", ".jpeg", ".png", ".heic"})


def ocr_available() -> bool:
    """L'OCR d'Apple (Vision, via `ocrmac`) n'existe que sur macOS."""
    return sys.platform == "darwin"


class DocumentReader:
    """Lit des documents avec Docling : PDF (texte ou scanné), PPTX et images.

    - **OCR** : sur macOS, les zones sans texte (pages scannées, photos) passent
      par l'OCR d'Apple, réglé sur le français. Ailleurs (CI sous Linux), pas d'OCR.
    - **PPTX** : une diapo = une page.
    - **Images** : une image = la page 1. Les HEIC (photos d'iPhone) sont d'abord
      converties en JPEG avec `sips`, l'outil d'images de macOS.

    Les modèles de Docling sont chargés au premier document puis gardés :
    réutiliser le même lecteur pour une série de documents évite de les recharger.
    """

    def __init__(self, *, ocr: bool | None = None) -> None:
        self._ocr = ocr_available() if ocr is None else ocr
        # Deux convertisseurs : OCR des seules zones sans texte (PDF ordinaires), ou OCR
        # de la page entière (scans et photos : en mode normal, Docling y perd des
        # paragraphes). Chacun est créé au premier besoin.
        self._converters: dict[bool, DocumentConverter] = {}

    def _get_converter(self, full_page_ocr: bool = False) -> "DocumentConverter":
        full_page_ocr = full_page_ocr and self._ocr
        if full_page_ocr not in self._converters:
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import (
                OcrMacOptions,
                OcrMode,
                PdfPipelineOptions,
            )
            from docling.document_converter import (
                DocumentConverter,
                ImageFormatOption,
                PdfFormatOption,
                PowerpointFormatOption,
            )

            options = PdfPipelineOptions(do_ocr=self._ocr)
            if self._ocr:
                mode = OcrMode.FULL_PAGE if full_page_ocr else OcrMode.DEFAULT
                options.ocr_options = OcrMacOptions(lang=["fr-FR"], mode=mode)
            self._converters[full_page_ocr] = DocumentConverter(
                allowed_formats=[InputFormat.PDF, InputFormat.PPTX, InputFormat.IMAGE],
                format_options={
                    InputFormat.PDF: PdfFormatOption(pipeline_options=options),
                    InputFormat.IMAGE: ImageFormatOption(pipeline_options=options),
                    InputFormat.PPTX: PowerpointFormatOption(),
                },
            )
        return self._converters[full_page_ocr]

    def read(self, path: Path) -> list[Element]:
        """Lit un document et renvoie ses éléments ; lève `ReadError` s'il est illisible."""
        if not path.is_file():
            raise ReadError(f"Document introuvable : {path}")
        suffix = path.suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise ReadError(f"Format non pris en charge : {path.name}")
        if suffix == ".heic":
            with tempfile.TemporaryDirectory() as tmp:
                return self._convert(_heic_to_jpeg(path, Path(tmp)), shown_name=path.name)
        return self._convert(path, shown_name=path.name)

    def _convert(self, path: Path, shown_name: str) -> list[Element]:

        suffix = path.suffix.lower()
        if suffix == ".pdf" and self._ocr and is_scanned_pdf(path):
            return self._read_scanned_pdf(path, shown_name)
        full_page_ocr = suffix in IMAGE_EXTENSIONS and self._ocr
        elements = self._convert_with(path, shown_name, full_page_ocr)
        if full_page_ocr and not elements:
            # L'OCR de la page entière revient parfois vide là où le mode normal lit
            # bien la page (et inversement) : on retente en mode normal.
            elements = self._convert_with(path, shown_name, full_page_ocr=False)
        if suffix in IMAGE_EXTENSIONS:
            # Une image n'a qu'une page, quelle que soit la numérotation de Docling.
            elements = [replace(e, page=1) for e in elements]
        return elements

    def _convert_with(self, path: Path, shown_name: str, full_page_ocr: bool) -> list[Element]:
        from docling.datamodel.base_models import ConversionStatus

        try:
            result = self._get_converter(full_page_ocr).convert(path, raises_on_error=False)
        except Exception as error:  # Docling peut lever des erreurs très variées
            raise ReadError(f"Impossible de lire {shown_name} : {_shorten(str(error))}") from error
        if result.status not in (ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS):
            details = "; ".join(e.error_message for e in result.errors) or "raison inconnue"
            raise ReadError(
                f"Impossible de lire {shown_name} (fichier abîmé ou protégé par un mot de passe ?)"
                f" : {_shorten(details)}"
            )
        return elements_from_docling(result.document)

    def _read_scanned_pdf(self, path: Path, shown_name: str) -> list[Element]:
        """Lit un PDF scanné page par page, chaque page comme une image.

        Sur un scan, Docling perd parfois des paragraphes quand il le lit comme un
        PDF ; lu comme une image (OCR de la page entière), il les garde.
        """
        elements: list[Element] = []
        with tempfile.TemporaryDirectory() as tmp:
            for page in range(1, page_count(path) + 1):
                page_image = Path(tmp) / f"page-{page}.png"
                page_image.write_bytes(render_page_png(path, page, SCAN_DPI))
                page_elements = self._convert(page_image, f"{shown_name} (page {page})")
                elements += [replace(e, page=page) for e in page_elements]
        return elements


IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".heic"})
SCAN_DPI = 200


MIN_TEXT_CHARS_PER_PAGE = 20


def is_scanned_pdf(path: Path) -> bool:
    """Un PDF scanné n'a (presque) pas de texte : ses pages ne sont que des images."""
    try:
        pages, chars = text_stats(path)
    except PdfPageError:
        return False  # Docling dira lui-même ce qui ne va pas
    return pages > 0 and chars < MIN_TEXT_CHARS_PER_PAGE * pages


def _shorten(details: str) -> str:
    """Les messages de Docling sont très longs : on n'en garde que le début."""
    return details if len(details) <= MAX_ERROR_DETAILS else details[:MAX_ERROR_DETAILS] + "…"


def _heic_to_jpeg(path: Path, directory: Path) -> Path:
    if not ocr_available():
        raise ReadError(f"Les photos HEIC ne sont lisibles que sur macOS : {path.name}")
    target = directory / (path.stem + ".jpg")
    try:
        subprocess.run(
            ["sips", "-s", "format", "jpeg", str(path), "--out", str(target)],
            check=True,
            capture_output=True,
        )
    except subprocess.CalledProcessError as error:
        raise ReadError(f"Impossible de convertir la photo {path.name}") from error
    return target
