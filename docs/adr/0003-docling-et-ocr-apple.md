# 0003 — Lecture des fichiers avec Docling et l'OCR d'Apple

- Statut : accepté
- Date : 2026-12-17

## Contexte

Les papiers administratifs et les papiers de la voiture sont souvent des scans ou des photos de téléphone : le fichier ne contient qu'une image, sans texte. Sans OCR, Jarvis ne pourrait pas les lire. Chaque morceau de texte doit garder son numéro de page pour les citations.

## Décision

- **Formats de la v1** : PDF (texte ou scanné), PPTX (une diapo = une page), images JPG, PNG et HEIC (une image = la page 1). Les HEIC sont convertis automatiquement.
- **Docling** lit tous ces formats et fournit pour chaque élément (titre, paragraphe, tableau) son numéro de page et sa position.
- **OCR : celui d'Apple (Vision), via `ocrmac`**, réglé sur le français (`fr-FR`), appliqué automatiquement aux pages sans texte.

## Conséquences

- Docling est lourd (PyTorch) : environ 2,5 Go de mémoire pendant l'indexation, et lent sur le M1. C'est acceptable, car chaque fichier n'est indexé qu'une fois, en arrière-plan (voir ADR 0008).
- Les tableaux et les mises en page en colonnes (factures, avis d'imposition) sont bien reconnus.
- Docling installe aussi `pypdfium2`, réutilisé pour fabriquer l'image d'une page dans le panneau des sources (ADR 0007).
- **Word et Excel sont exclus de la v1** : un fichier Word n'a pas de pages fixes, donc on ne peut pas citer « la page exacte ». Contournement : l'exporter en PDF avant de le déposer.

## Options écartées

- **PyMuPDF + python-pptx + ocrmac** (assemblage léger) : rapide et transparent, mais il faut détecter soi-même les pages scannées, les tableaux sortent mal, et PyMuPDF est sous licence AGPL, qui s'imposerait à tout le dépôt.
- **Tesseract** : qualité française moins bonne que l'OCR d'Apple d'après les éléments trouvés, et un outil de plus à installer.
- **Le découpeur intégré de Docling** : voir ADR 0004.
