"""Fabrique de petits PDF de test, avec reportlab (contenu inventé)."""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PARAGRAPH_PAGE_1 = (
    "Ce contrat couvre le véhicule désigné aux conditions particulières. "
    "La garantie prend effet à la date indiquée sur le certificat d'assurance."
)
PARAGRAPH_PAGE_2 = (
    "En cas de sinistre, la déclaration doit être faite dans un délai de cinq jours ouvrés."
)
PARAGRAPH_PAGE_3 = "La résiliation est possible chaque année, deux mois avant l'échéance."
TABLE_ROWS = [
    ["Garantie", "Franchise", "Plafond"],
    ["Bris de glace", "50 €", "1 500 €"],
    ["Vol", "300 €", "15 000 €"],
]


def make_contract_pdf(path: Path) -> Path:
    """Un contrat d'assurance fictif de 3 pages.

    - page 1 : titre, section « Objet du contrat », un paragraphe ;
    - page 2 : section « Garanties », un paragraphe, un tableau ;
    - page 3 : section « Résiliation », un paragraphe.
    """
    styles = getSampleStyleSheet()
    table = Table(TABLE_ROWS)
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
    story = [
        Paragraph("Contrat d'assurance automobile", styles["Title"]),
        Spacer(1, 36),  # bien séparer le titre de la section : sinon Docling peut les fusionner
        Paragraph("Objet du contrat", styles["Heading1"]),
        Paragraph(PARAGRAPH_PAGE_1, styles["BodyText"]),
        PageBreak(),
        Paragraph("Garanties", styles["Heading1"]),
        Paragraph(PARAGRAPH_PAGE_2, styles["BodyText"]),
        Spacer(1, 12),
        table,
        PageBreak(),
        Paragraph("Résiliation", styles["Heading1"]),
        Paragraph(PARAGRAPH_PAGE_3, styles["BodyText"]),
    ]
    # `invariant` : PDF identique d'un lancement à l'autre (pas de date de création).
    SimpleDocTemplate(str(path), pagesize=A4, invariant=1).build(story)
    return path
