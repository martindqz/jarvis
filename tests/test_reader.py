"""Tests de la lecture des documents.

Deux familles :
- des tests rapides sur des documents Docling construits à la main (aucun modèle) ;
- des tests qui font tourner le vrai Docling sur un petit PDF inventé, fabriqué
  par le test. Ils chargent les modèles de mise en page de Docling (téléchargés
  au premier lancement), d'où le marqueur `docling`.
"""

import subprocess
from pathlib import Path

import pytest
from docling_core.types.doc.base import BoundingBox, Size
from docling_core.types.doc.common.reference import ProvenanceItem
from docling_core.types.doc.document import DoclingDocument
from docling_core.types.doc.items.table.table_data import TableCell, TableData
from docling_core.types.doc.labels import DocItemLabel

from jarvis.pdf_pages import render_page_png
from jarvis.reader import (
    DocumentReader,
    Element,
    ElementKind,
    ReadError,
    elements_from_docling,
    is_scanned_pdf,
    ocr_available,
)
from tests.pdf_factory import (
    PARAGRAPH_PAGE_1,
    PARAGRAPH_PAGE_2,
    PARAGRAPH_PAGE_3,
    make_contract_pdf,
    make_scanned_pdf,
    make_slides,
)

# --- Documents Docling construits à la main ---------------------------------


def prov(page: int) -> ProvenanceItem:
    return ProvenanceItem(page_no=page, bbox=BoundingBox(l=0, t=0, r=1, b=1), charspan=(0, 0))


def make_document() -> DoclingDocument:
    document = DoclingDocument(name="exemple")
    for page in (1, 2):
        document.add_page(page_no=page, size=Size(width=595, height=842))
    document.add_text(DocItemLabel.TEXT, "Avant tout titre.", prov=prov(1))
    document.add_title("Carnet d'entretien", prov=prov(1))
    document.add_text(DocItemLabel.PAGE_HEADER, "En-tête répété", prov=prov(1))
    document.add_heading("Révisions", prov=prov(1))
    document.add_text(DocItemLabel.TEXT, "  Vidange tous les 15 000 km.  ", prov=prov(1))
    document.add_list_item(
        "Filtre à huile", prov=prov(1), parent=document.add_list_group(name="liste")
    )
    document.add_text(DocItemLabel.TEXT, "Texte sans page.")
    document.add_text(DocItemLabel.TEXT, "   ", prov=prov(1))
    cells = [
        TableCell(text=text, start_row_offset_idx=row, end_row_offset_idx=row + 1,
                  start_col_offset_idx=col, end_col_offset_idx=col + 1)
        for row, values in enumerate([["Date", "Km"], ["2026-03-01", "45 000"]])
        for col, text in enumerate(values)
    ]  # fmt: skip
    document.add_table(TableData(num_rows=2, num_cols=2, table_cells=cells), prov=prov(2))
    document.add_text(DocItemLabel.PAGE_FOOTER, "Page 2", prov=prov(2))
    return document


def test_elements_keep_order_page_and_section() -> None:
    elements = elements_from_docling(make_document())
    assert [(e.page, e.kind, e.section) for e in elements] == [
        (1, ElementKind.PARAGRAPH, None),
        (1, ElementKind.HEADING, "Carnet d'entretien"),
        (1, ElementKind.HEADING, "Révisions"),
        (1, ElementKind.PARAGRAPH, "Révisions"),
        (1, ElementKind.PARAGRAPH, "Révisions"),
        (2, ElementKind.TABLE, "Révisions"),
    ]


def test_texts_are_cleaned_and_lists_marked() -> None:
    texts = [e.text for e in elements_from_docling(make_document())]
    assert "Vidange tous les 15 000 km." in texts
    assert "- Filtre à huile" in texts


def test_headers_footers_empty_and_unplaced_items_are_skipped() -> None:
    texts = " ".join(e.text for e in elements_from_docling(make_document()))
    assert "En-tête répété" not in texts
    assert "Page 2" not in texts
    assert "Texte sans page" not in texts


def test_table_is_rendered_as_markdown() -> None:
    table = elements_from_docling(make_document())[-1]
    lines = table.text.splitlines()
    assert lines[0].split("|")[1:3] == [" Date       ", " Km     "]
    assert set(lines[1]) <= {"|", "-"}
    assert "2026-03-01" in lines[2]


# --- Erreurs, sans Docling ----------------------------------------------------


def test_missing_document_raises(tmp_path: Path) -> None:
    with pytest.raises(ReadError, match="introuvable"):
        DocumentReader().read(tmp_path / "absent.pdf")


def test_unsupported_format_raises(tmp_path: Path) -> None:
    path = tmp_path / "note.docx"
    path.write_bytes(b"x")
    with pytest.raises(ReadError, match="non pris en charge"):
        DocumentReader().read(path)


# --- Vrai Docling sur un PDF inventé ------------------------------------------


@pytest.fixture(scope="module")
def reader() -> DocumentReader:
    return DocumentReader()  # partagé : les modèles ne sont chargés qu'une fois


@pytest.fixture(scope="module")
def contract_elements(
    reader: DocumentReader, tmp_path_factory: pytest.TempPathFactory
) -> list[Element]:
    pdf = make_contract_pdf(tmp_path_factory.mktemp("pdf") / "contrat.pdf")
    return reader.read(pdf)


@pytest.mark.docling
def test_pdf_pages_are_exact(contract_elements: list[Element]) -> None:
    page_of = {e.text: e.page for e in contract_elements}
    assert page_of[PARAGRAPH_PAGE_1] == 1
    assert page_of[PARAGRAPH_PAGE_2] == 2
    assert page_of[PARAGRAPH_PAGE_3] == 3


@pytest.mark.docling
def test_pdf_headings_and_sections(contract_elements: list[Element]) -> None:
    headings = [e.text for e in contract_elements if e.kind is ElementKind.HEADING]
    # Selon la machine, le modèle de mise en page peut coller le titre du document et la
    # première section en un seul titre : on vérifie seulement que chaque section est là.
    assert headings[-2:] == ["Garanties", "Résiliation"]
    assert any(h.endswith("Objet du contrat") for h in headings)
    section_of = {e.text: e.section for e in contract_elements}
    assert section_of[PARAGRAPH_PAGE_2] == "Garanties"


@pytest.mark.docling
def test_pdf_table_is_kept_whole(contract_elements: list[Element]) -> None:
    tables = [e for e in contract_elements if e.kind is ElementKind.TABLE]
    assert len(tables) == 1
    assert tables[0].page == 2
    for value in ("Bris de glace", "50 €", "Vol", "15 000 €"):
        assert value in tables[0].text


@pytest.mark.docling
def test_damaged_pdf_raises(reader: DocumentReader, tmp_path: Path) -> None:
    path = tmp_path / "abime.pdf"
    path.write_bytes(b"ceci n'est pas un PDF")
    with pytest.raises(ReadError, match=r"Impossible de lire abime\.pdf"):
        reader.read(path)


# --- Autres formats -----------------------------------------------------------

macos_only = pytest.mark.skipif(not ocr_available(), reason="l'OCR d'Apple n'existe que sur macOS")


@pytest.mark.docling
def test_pptx_one_slide_is_one_page(reader: DocumentReader, tmp_path: Path) -> None:
    elements = reader.read(make_slides(tmp_path / "cours.pptx"))
    assert [(e.page, e.kind, e.text) for e in elements] == [
        (1, ElementKind.HEADING, "Chapitre 1 : les contrats"),
        (1, ElementKind.PARAGRAPH, "- Un contrat lie deux parties."),
        (2, ElementKind.HEADING, "Chapitre 2 : la franchise"),
        (2, ElementKind.PARAGRAPH, "- La franchise reste à la charge de l'assuré."),
    ]


@pytest.fixture(scope="module")
def scanned_pdf(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("scan")
    return make_scanned_pdf(make_contract_pdf(directory / "contrat.pdf"), directory / "scan.pdf")


def test_scanned_pdf_is_detected(scanned_pdf: Path, tmp_path: Path) -> None:
    assert is_scanned_pdf(scanned_pdf)
    assert not is_scanned_pdf(make_contract_pdf(tmp_path / "texte.pdf"))
    damaged = tmp_path / "abime.pdf"
    damaged.write_bytes(b"pas un pdf")
    assert not is_scanned_pdf(damaged)


@macos_only
@pytest.mark.docling
def test_scanned_pdf_is_read_with_ocr(reader: DocumentReader, scanned_pdf: Path) -> None:
    elements = reader.read(scanned_pdf)
    page_of = {e.text: e.page for e in elements}
    assert page_of[PARAGRAPH_PAGE_1] == 1
    assert page_of[PARAGRAPH_PAGE_2] == 2
    assert page_of[PARAGRAPH_PAGE_3] == 3
    table = next(e for e in elements if e.kind is ElementKind.TABLE)
    assert table.page == 2
    assert "15 000 €" in table.text


@macos_only
@pytest.mark.docling
def test_image_and_heic_photo_are_page_one(
    reader: DocumentReader, scanned_pdf: Path, tmp_path: Path
) -> None:
    png = tmp_path / "page2.png"
    png.write_bytes(render_page_png(scanned_pdf, 2, 200))
    heic = tmp_path / "photo.heic"
    subprocess.run(
        ["sips", "-s", "format", "heic", str(png), "--out", str(heic)],
        check=True,
        capture_output=True,
    )
    for path in (png, heic):
        elements = reader.read(path)
        assert {e.page for e in elements} == {1}
        assert PARAGRAPH_PAGE_2 in [e.text for e in elements]
