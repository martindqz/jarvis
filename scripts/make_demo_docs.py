"""Fabrique le corpus de démo de Jarvis dans `demo/docs/`.

Tous les documents sont **fictifs** : personnes, adresses, numéros, montants et
entreprises sont inventés. Ils imitent les papiers qu'on garde chez soi (voiture,
impôts, cours) avec des formats variés : PDF texte, PDF scanné, photo, PowerPoint.

Les faits sont choisis pour que chaque question-test ait une seule bonne réponse,
à une page précise (voir `demo/questions.toml`).

    uv run python scripts/make_demo_docs.py
"""

import io
import sys
from pathlib import Path

from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    Flowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from jarvis.pdf_pages import page_count, render_page_png

ROOT = Path(__file__).resolve().parent.parent / "demo" / "docs"
FICTIF = "Document fictif créé pour la démonstration de Jarvis."

STYLES = getSampleStyleSheet()
TITLE = STYLES["Title"]
H1 = STYLES["Heading1"]
H2 = STYLES["Heading2"]
BODY = STYLES["BodyText"]
SMALL = STYLES["Italic"]


def table(rows: list[list[str]]) -> Table:
    result = Table(rows, hAlign="LEFT")
    result.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ]
        )
    )
    return result


def p(text: str) -> Paragraph:
    return Paragraph(text, BODY)


def build_pdf(path: Path, story: list[Flowable]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    # `invariant` : PDF identique d'un lancement à l'autre (pas de date de création).
    SimpleDocTemplate(str(path), pagesize=A4, invariant=1).build(story)
    return path


def page_images(pdf: Path, dpi: int) -> list[Image.Image]:
    return [
        Image.open(io.BytesIO(render_page_png(pdf, page, dpi))).convert("RGB")
        for page in range(1, page_count(pdf) + 1)
    ]


def as_scan(source: Path, path: Path) -> None:
    """Un PDF « scanné » : chaque page devient une image légèrement grise, sans texte."""
    images = [
        image.point(lambda v: int(v * 0.93 + 8)).rotate(0.4, fillcolor="white")
        for image in page_images(source, 150)
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    images[0].save(path, save_all=True, append_images=images[1:], resolution=150)


def as_photo(source: Path, path: Path) -> None:
    """Une « photo » de la première page : penchée, sur fond gris, un peu floue."""
    page = page_images(source, 130)[0].rotate(-2.5, expand=True, fillcolor=(120, 120, 115))
    page = page.filter(ImageFilter.GaussianBlur(0.6))
    path.parent.mkdir(parents=True, exist_ok=True)
    page.save(path, quality=82)


# --- Voiture -----------------------------------------------------------------


def garage_invoice(path: Path) -> None:
    build_pdf(
        path,
        [
            Paragraph("Garage des Tilleuls", TITLE),
            Paragraph(FICTIF, SMALL),
            p("8 avenue des Lilas, 44300 Nantes · SIRET 000 000 000 00000"),
            Spacer(1, 12),
            Paragraph("Facture n° F-2025-0318", H1),
            p("Date : 14 mars 2025 · Client : Camille Durand"),
            p(
                "Véhicule : Peugeot 208 1.2 PureTech 110 · Immatriculation AB-123-CD · "
                "Kilométrage au compteur : 98 450 km"
            ),
            Spacer(1, 12),
            table(
                [
                    ["Désignation", "Quantité", "Prix HT"],
                    ["Kit de distribution (courroie, galets, pompe à eau)", "1", "312,00 €"],
                    ["Huile moteur 0W20, 4 litres", "1", "54,00 €"],
                    ["Filtre à huile", "1", "14,50 €"],
                    ["Filtre à air", "1", "22,00 €"],
                    ["Main-d'œuvre (taux horaire 68 €)", "4,5 h", "306,00 €"],
                    ["Total HT", "", "708,50 €"],
                    ["TVA 20 %", "", "141,70 €"],
                    ["Total TTC", "", "850,20 €"],
                ]
            ),
            Spacer(1, 12),
            Paragraph("Travaux réalisés", H2),
            p(
                "Remplacement de la courroie de distribution, des galets tendeur et enrouleur "
                "et de la pompe à eau, conformément au plan d'entretien du constructeur. "
                "Vidange du moteur avec remplacement des filtres à huile et à air."
            ),
            Paragraph("Recommandations", H2),
            p(
                "Prochaine vidange conseillée à 113 450 km ou au plus tard en mars 2026. "
                "Plaquettes de frein avant usées à 70 % : à remplacer lors de la prochaine "
                "visite. Facture payée par carte bancaire le 14 mars 2025."
            ),
        ],
    )


def insurance_contract(path: Path) -> None:
    build_pdf(
        path,
        [
            Paragraph("Contrat d'assurance automobile", TITLE),
            Paragraph(FICTIF, SMALL),
            Spacer(1, 24),
            Paragraph("Conditions particulières", H1),
            p("Assureur : Mutuelle Atlantique (société fictive)"),
            p("Contrat n° AUT-2024-58213 · Assurée : Camille Durand"),
            p("Véhicule assuré : Peugeot 208, immatriculée AB-123-CD."),
            p(
                "Formule : Tous risques. Date d'effet : 1er avril 2024. Le contrat est conclu "
                "pour un an et se renouvelle automatiquement chaque 1er avril."
            ),
            p(
                "Coefficient de réduction-majoration (bonus-malus) au 1er avril 2024 : 0,68. "
                "Conducteur principal : Camille Durand. Conducteur secondaire déclaré : aucun."
            ),
            p("Cotisation annuelle toutes taxes comprises : 642,80 €."),
            PageBreak(),
            Paragraph("Garanties et franchises", H1),
            p(
                "Le tableau ci-dessous indique, pour chaque garantie, la somme qui reste à "
                "votre charge en cas de sinistre (franchise) et le plafond d'indemnisation."
            ),
            Spacer(1, 12),
            table(
                [
                    ["Garantie", "Franchise", "Plafond"],
                    ["Responsabilité civile", "aucune", "illimité (dommages corporels)"],
                    ["Bris de glace (réparation)", "0 €", "frais réels"],
                    ["Bris de glace (remplacement)", "75 €", "frais réels"],
                    ["Vol et tentative de vol", "250 €", "valeur à dire d'expert"],
                    ["Incendie", "250 €", "valeur à dire d'expert"],
                    ["Dommages tous accidents", "400 €", "valeur à dire d'expert"],
                    ["Catastrophes naturelles", "380 € (légale)", "valeur à dire d'expert"],
                ]
            ),
            Spacer(1, 12),
            p(
                "Assistance : dépannage et remorquage dès 0 km du domicile, 24 h sur 24. "
                "Véhicule de remplacement de catégorie A pendant 7 jours au plus en cas de "
                "panne, 30 jours au plus en cas de vol."
            ),
            PageBreak(),
            Paragraph("En cas de sinistre", H1),
            p(
                "Déclarez le sinistre dans les 5 jours ouvrés qui suivent le moment où vous "
                "en avez eu connaissance. Ce délai est réduit à 2 jours ouvrés en cas de vol : "
                "joignez alors le récépissé du dépôt de plainte."
            ),
            p(
                "Déclaration au 02 00 00 00 00 (numéro fictif) ou dans votre espace adhérent. "
                "En cas d'accident avec un autre véhicule, remplissez un constat amiable."
            ),
            PageBreak(),
            Paragraph("Résiliation", H1),
            p(
                "Après un an d'engagement, vous pouvez résilier le contrat à tout moment, sans "
                "frais ni pénalité. La résiliation prend effet un mois après que l'assureur "
                "a reçu votre demande."
            ),
            p(
                "Vous pouvez aussi résilier en cas de vente du véhicule : le contrat prend fin "
                "le lendemain de la vente, à zéro heure."
            ),
        ],
    )


def insurance_notice(source: Path) -> None:
    build_pdf(
        source,
        [
            Paragraph("Avis d'échéance 2026", TITLE),
            Paragraph(FICTIF, SMALL),
            p("Mutuelle Atlantique · Contrat automobile n° AUT-2024-58213"),
            p("Camille Durand · Peugeot 208 AB-123-CD"),
            Spacer(1, 12),
            p("Période couverte : du 1er avril 2026 au 31 mars 2027."),
            p("Nouveau coefficient bonus-malus : 0,62."),
            Spacer(1, 12),
            table(
                [
                    ["Détail", "Montant"],
                    ["Cotisation annuelle TTC", "658,40 €"],
                    ["Paiement", "12 prélèvements mensuels"],
                    ["Montant de chaque prélèvement", "54,87 €"],
                    ["Premier prélèvement", "5 avril 2026"],
                ]
            ),
            Spacer(1, 12),
            p("Pour toute question, contactez votre conseiller."),
        ],
    )


def technical_inspection(source: Path) -> None:
    build_pdf(
        source,
        [
            Paragraph("Procès-verbal de contrôle technique", TITLE),
            Paragraph(FICTIF, SMALL),
            p("Centre de contrôle Auto Sécurité Rezé (fictif) · Agrément S000X000"),
            p("Date du contrôle : 10 juin 2024 · Kilométrage relevé : 92 300 km"),
            p("Véhicule : Peugeot 208 · Immatriculation AB-123-CD"),
            Spacer(1, 12),
            Paragraph("Résultat : FAVORABLE", H1),
            p("Date limite du prochain contrôle : 9 juin 2026."),
            Spacer(1, 12),
            Paragraph("Défaillances mineures (à corriger, sans contre-visite)", H2),
            table(
                [
                    ["Code", "Défaillance"],
                    ["5.2.3.e.1", "Pneumatique avant gauche : usure irrégulière"],
                    ["4.7.1.b.1", "Éclairage de la plaque arrière : fonctionnement défectueux"],
                ]
            ),
            Spacer(1, 12),
            p("Aucune défaillance majeure ni critique n'a été relevée."),
        ],
    )


# --- Administratif -----------------------------------------------------------


def income_tax_notice(path: Path) -> None:
    build_pdf(
        path,
        [
            Paragraph("Avis d'impôt 2025 sur les revenus de 2024", TITLE),
            Paragraph(FICTIF, SMALL),
            p("Contribuable : Camille Durand · Numéro fiscal : 00 00 000 000 000 (fictif)"),
            p("Adresse : 12 rue des Tilleuls, 44000 Nantes"),
            Spacer(1, 12),
            Paragraph("Vos références", H1),
            table(
                [
                    ["Élément", "Valeur"],
                    ["Revenu fiscal de référence", "31 420 €"],
                    ["Nombre de parts", "1"],
                    ["Situation de famille", "célibataire"],
                ]
            ),
            PageBreak(),
            Paragraph("Calcul de l'impôt", H1),
            table(
                [
                    ["Ligne", "Montant"],
                    ["Salaires déclarés", "34 900 €"],
                    ["Déduction forfaitaire de 10 %", "3 490 €"],
                    ["Revenu net imposable", "31 410 €"],
                    ["Impôt sur le revenu net", "2 143 €"],
                    ["Déjà prélevé à la source en 2024", "1 980 €"],
                    ["Reste à payer", "163 €"],
                ]
            ),
            Spacer(1, 12),
            p(
                "Le reste à payer de 163 € sera prélevé sur votre compte bancaire le "
                "25 septembre 2025."
            ),
            PageBreak(),
            Paragraph("Prélèvement à la source", H1),
            p(
                "Votre taux de prélèvement à la source est de 6,1 %. Il s'applique à vos "
                "salaires à partir de septembre 2025."
            ),
            p(
                "Vous pouvez choisir un taux individualisé ou signaler un changement de "
                "situation dans votre espace particulier sur impots.gouv.fr."
            ),
        ],
    )


def property_tax(source: Path) -> None:
    build_pdf(
        source,
        [
            Paragraph("Avis de taxe foncière 2025", TITLE),
            Paragraph(FICTIF, SMALL),
            p("Propriétaire : Camille Durand"),
            p("Bien : appartement, 12 rue des Tilleuls, 44000 Nantes"),
            Spacer(1, 12),
            table(
                [
                    ["Collectivité", "Montant"],
                    ["Commune", "912 €"],
                    ["Intercommunalité", "148 €"],
                    ["Taxe d'enlèvement des ordures ménagères", "124 €"],
                    ["Total à payer", "1 184 €"],
                ]
            ),
            Spacer(1, 12),
            p("Date limite de paiement : 15 octobre 2025."),
            p("Paiement en ligne possible jusqu'au 20 octobre 2025."),
        ],
    )


# --- Cours -------------------------------------------------------------------


SLIDES = [
    (
        "L'assurance auto : les bases",
        ["Cours d'éducation financière (support fictif)", "Durée : 1 heure"],
    ),
    (
        "Les trois formules",
        [
            "Au tiers : seulement les dommages causés aux autres (obligatoire)",
            "Tiers étendu : ajoute souvent vol, incendie et bris de glace",
            "Tous risques : couvre aussi vos propres dommages, même responsable",
        ],
    ),
    (
        "La franchise",
        [
            "Somme qui reste à la charge de l'assuré après un sinistre",
            "Fixe (par exemple 300 €) ou proportionnelle au dommage",
            "Plus la franchise est élevée, plus la cotisation est basse",
        ],
    ),
    (
        "Le bonus-malus",
        [
            "Coefficient de départ : 1,00",
            "Chaque année sans accident responsable : coefficient multiplié par 0,95",
            "Coefficient minimum : 0,50, atteint après 13 ans sans accident",
            "Accident responsable : coefficient multiplié par 1,25",
        ],
    ),
    (
        "Le constat amiable",
        [
            "Rempli et signé par les deux conducteurs sur place",
            "Ne jamais signer un constat avec lequel on n'est pas d'accord",
            "Envoyer son exemplaire à l'assureur dans les 5 jours ouvrés",
        ],
    ),
]


def course_slides(path: Path) -> None:
    from pptx import Presentation

    presentation = Presentation()
    for title, bullets in SLIDES:
        slide = presentation.slides.add_slide(presentation.slide_layouts[1])
        slide.shapes.title.text = title  # type: ignore[union-attr]
        body = slide.placeholders[1].text_frame  # type: ignore[attr-defined]
        body.text = bullets[0]
        for bullet in bullets[1:]:
            body.add_paragraph().text = bullet
    path.parent.mkdir(parents=True, exist_ok=True)
    presentation.save(str(path))


def main() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        garage_invoice(ROOT / "Voiture" / "facture-garage-2025-03.pdf")
        insurance_contract(ROOT / "Voiture" / "contrat-assurance-auto.pdf")
        insurance_notice(work / "echeance.pdf")
        as_photo(work / "echeance.pdf", ROOT / "Voiture" / "avis-echeance-assurance-2026.jpg")
        technical_inspection(work / "ct.pdf")
        as_scan(work / "ct.pdf", ROOT / "Voiture" / "controle-technique-2024.pdf")
        income_tax_notice(ROOT / "Administratif" / "Impots" / "avis-impot-2025.pdf")
        property_tax(work / "tf.pdf")
        as_scan(work / "tf.pdf", ROOT / "Administratif" / "Impots" / "taxe-fonciere-2025.pdf")
        course_slides(ROOT / "Cours" / "assurance-auto-les-bases.pptx")

    for file in sorted(ROOT.rglob("*.*")):
        print(f"{file.relative_to(ROOT)}  ({file.stat().st_size / 1000:.0f} ko)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
