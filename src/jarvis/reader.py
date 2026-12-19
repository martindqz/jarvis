"""Lecture d'un document avec Docling : une liste d'éléments, chacun avec sa page (ADR 0003).

Docling analyse la mise en page de chaque page et reconnaît des éléments :
titres, paragraphes, tableaux… On les ramène à trois types simples, avec le
numéro de page (à partir de 1) et le titre de la section en cours, dont le
découpeur aura besoin pour former les passages (ADR 0004).

Pour l'instant : PDF contenant du texte, sans OCR. L'OCR, les PPTX et les
images arrivent à l'étape 3.
"""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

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
    for item, _level in document.iterate_items():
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


class DocumentReader:
    """Lit des documents avec Docling.

    Les modèles de Docling sont chargés au premier document puis gardés :
    réutiliser le même lecteur pour une série de documents évite de les recharger.
    """

    def __init__(self) -> None:
        self._converter: DocumentConverter | None = None

    def _get_converter(self) -> "DocumentConverter":
        if self._converter is None:
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption

            options = PdfPipelineOptions(do_ocr=False)
            self._converter = DocumentConverter(
                allowed_formats=[InputFormat.PDF],
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)},
            )
        return self._converter

    def read(self, path: Path) -> list[Element]:
        """Lit un PDF et renvoie ses éléments ; lève `ReadError` s'il est illisible."""
        if not path.is_file():
            raise ReadError(f"Document introuvable : {path}")
        if path.suffix.lower() != ".pdf":
            raise ReadError(f"Format non pris en charge pour l'instant : {path.name}")

        from docling.datamodel.base_models import ConversionStatus

        try:
            result = self._get_converter().convert(path, raises_on_error=False)
        except Exception as error:  # Docling peut lever des erreurs très variées
            raise ReadError(f"Impossible de lire {path.name} : {error}") from error
        if result.status not in (ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS):
            details = "; ".join(e.error_message for e in result.errors) or "raison inconnue"
            if len(details) > MAX_ERROR_DETAILS:  # les messages de Docling sont très longs
                details = details[:MAX_ERROR_DETAILS] + "…"
            raise ReadError(
                f"Impossible de lire {path.name} (PDF abîmé ou protégé par un mot de passe ?) : "
                f"{details}"
            )
        return elements_from_docling(result.document)
