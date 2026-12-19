"""Tests du découpeur, sur des éléments construits à la main (contenu inventé)."""

from pathlib import PurePosixPath

from jarvis.chunker import (
    CHARS_PER_TOKEN,
    MAX_OVERSHOOT,
    Chunk,
    chunk_document,
    chunk_header,
    estimate_tokens,
)
from jarvis.reader import Element, ElementKind

PATH = PurePosixPath("Voiture/assurance-2024.pdf")
TARGET = 350
MAX_TOKENS = int(TARGET * MAX_OVERSHOOT)


def para(page: int, text: str, section: str | None = "Garanties") -> Element:
    return Element(page=page, kind=ElementKind.PARAGRAPH, text=text, section=section)


def heading(page: int, text: str) -> Element:
    return Element(page=page, kind=ElementKind.HEADING, text=text, section=text)


def table(page: int, rows: int, section: str | None = "Garanties") -> Element:
    lines = ["| Garantie | Franchise |", "|---|---|"]
    lines += [f"| Garantie numéro {i} | {i * 10} € |" for i in range(rows)]
    return Element(page=page, kind=ElementKind.TABLE, text="\n".join(lines), section=section)


def words(chunks: list[Chunk]) -> list[str]:
    """Tous les mots des passages, dans l'ordre (les morceaux d'un même passage sont
    séparés par une ligne vide, d'où la comparaison mot à mot)."""
    return " ".join(c.body for c in chunks).split()


def sentences(count: int, start: int = 0) -> str:
    """Des phrases inventées, numérotées, d'environ 12 tokens chacune."""
    return " ".join(
        f"Phrase {i} : la franchise s'applique au contrat." for i in range(start, start + count)
    )


# --- Estimation et contexte -------------------------------------------------


def test_estimate_tokens_uses_measured_ratio() -> None:
    assert estimate_tokens("a" * 54) == 10
    assert estimate_tokens("a" * 55) == 11
    assert CHARS_PER_TOKEN == 5.4


def test_chunk_header() -> None:
    assert chunk_header(PATH, "Garanties") == "Voiture > assurance-2024.pdf > Garanties"
    assert chunk_header(PurePosixPath("a/b/c.pdf"), None) == "a > b > c.pdf"
    assert chunk_header(PurePosixPath("c.pdf"), "S") == "c.pdf > S"


# --- Pages ------------------------------------------------------------------


def test_never_two_pages_in_a_chunk() -> None:
    elements = [
        para(1, "Page un."),
        para(2, "Page deux."),
        para(2, "Encore deux."),
        para(3, "Trois."),
    ]
    chunks = chunk_document(elements, PATH)
    assert [(c.page, c.body) for c in chunks] == [
        (1, "Page un."),
        (2, "Page deux.\n\nEncore deux."),
        (3, "Trois."),
    ]


def test_empty_page_is_ignored() -> None:
    elements = [para(1, "Page un."), para(2, "   "), para(2, ""), para(3, "Trois.")]
    assert [c.page for c in chunk_document(elements, PATH)] == [1, 3]


def test_no_elements_gives_no_chunk() -> None:
    assert chunk_document([], PATH) == []


# --- Taille -----------------------------------------------------------------


def test_small_elements_of_a_page_are_grouped_up_to_the_target() -> None:
    elements = [
        para(1, sentences(10, start=10 * i)) for i in range(8)
    ]  # 8 paragraphes de ~120 tokens
    chunks = chunk_document(elements, PATH, TARGET)
    assert len(chunks) > 1
    for chunk in chunks:
        assert estimate_tokens(chunk.body) <= MAX_TOKENS
    assert estimate_tokens(chunks[0].body) >= 300
    # Rien n'est perdu ni dupliqué.
    assert "\n\n".join(c.body for c in chunks) == "\n\n".join(e.text for e in elements)


def test_long_paragraph_is_split_between_sentences() -> None:
    text = sentences(100)  # ~1 000 tokens
    chunks = chunk_document([para(1, text)], PATH, TARGET)
    assert len(chunks) >= 3
    for chunk in chunks:
        assert estimate_tokens(chunk.body) <= MAX_TOKENS
        assert chunk.body.startswith("Phrase ")
        assert chunk.body.endswith("contrat.")
    assert words(chunks) == text.split()


def test_sentence_longer_than_the_limit_is_split_between_words() -> None:
    text = " ".join(["mot"] * 1000)  # aucune fin de phrase
    chunks = chunk_document([para(1, text)], PATH, TARGET)
    assert len(chunks) > 1
    assert all(estimate_tokens(c.body) <= MAX_TOKENS for c in chunks)
    assert words(chunks) == text.split()


def test_heading_is_not_left_alone_at_the_end_of_a_chunk() -> None:
    # ~360 tokens, puis un titre qui tient encore, puis un paragraphe qui ne tient plus.
    elements = [para(1, sentences(40)), heading(1, "Exclusions"), para(1, sentences(10, 50))]
    chunks = chunk_document(elements, PATH, TARGET)
    assert len(chunks) == 2
    assert not chunks[0].body.endswith("Exclusions")
    assert chunks[1].body.startswith("Exclusions\n\n")


# --- Tableaux ---------------------------------------------------------------


def test_table_is_kept_whole() -> None:
    elements = [para(1, sentences(20)), table(1, rows=40)]  # tableau ~450 tokens
    chunks = chunk_document(elements, PATH, TARGET)
    tables = [c for c in chunks if "| Garantie |" in c.body]
    assert len(tables) == 1
    assert tables[0].body == elements[1].text


def test_huge_table_is_split_by_rows_with_header_repeated() -> None:
    big = table(1, rows=200)  # ~2 000 tokens, plus de 3 fois la cible
    chunks = chunk_document([big], PATH, TARGET)
    assert len(chunks) > 3
    rows_seen: list[str] = []
    for chunk in chunks:
        lines = chunk.body.splitlines()
        assert lines[:2] == ["| Garantie | Franchise |", "|---|---|"]
        assert estimate_tokens(chunk.body) <= MAX_TOKENS
        rows_seen += lines[2:]
    assert rows_seen == big.text.splitlines()[2:]  # toutes les lignes, dans l'ordre


# --- Contexte et métadonnées ------------------------------------------------


def test_chunk_keeps_path_folder_page_and_context() -> None:
    elements = [heading(2, "Garanties"), para(2, "Le bris de glace est couvert.")]
    [chunk] = chunk_document(elements, PATH)
    assert chunk.document_path == "Voiture/assurance-2024.pdf"
    assert chunk.folder == "Voiture"
    assert chunk.page == 2
    assert chunk.header == "Voiture > assurance-2024.pdf > Garanties"
    assert chunk.text == (
        "Voiture > assurance-2024.pdf > Garanties\n\nGaranties\n\nLe bris de glace est couvert."
    )


def test_context_follows_the_section_of_the_first_element() -> None:
    elements = [
        para(1, "Avant tout titre.", section=None),
        para(2, "Suite des garanties.", section="Garanties"),
        heading(3, "Résiliation"),
        para(3, "Deux mois avant l'échéance.", section="Résiliation"),
    ]
    headers = [c.header for c in chunk_document(elements, PATH)]
    assert headers == [
        "Voiture > assurance-2024.pdf",
        "Voiture > assurance-2024.pdf > Garanties",
        "Voiture > assurance-2024.pdf > Résiliation",
    ]


def test_document_at_root_has_empty_folder_and_subfolders_are_kept() -> None:
    [root] = chunk_document([para(1, "x")], PurePosixPath("note.pdf"))
    assert root.folder == ""
    assert root.header == "note.pdf > Garanties"
    [deep] = chunk_document([para(1, "x")], PurePosixPath("Voiture/Clio/facture.pdf"))
    assert deep.folder == "Voiture/Clio"
    assert deep.header == "Voiture > Clio > facture.pdf > Garanties"
