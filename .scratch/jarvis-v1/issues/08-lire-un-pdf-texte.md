# 08 — Lire un PDF texte page par page

Status: ready-for-agent
Étape: 1
Blocked by: 01

## Objectif

Transformer un PDF qui contient du texte en une liste d'éléments, chacun avec son numéro de page (ADR 0003).

## À faire

- Un module de lecture qui utilise Docling **sans OCR** pour l'instant.
- Il renvoie une liste d'éléments : page (à partir de 1), type (titre, paragraphe, tableau), texte, titre de section courant.
- Les tableaux sont rendus en texte lisible (Markdown).
- Un PDF qui ne peut pas être lu lève une erreur claire, en français.

## Critères d'acceptation

- [ ] Tests sur un petit PDF de test de 2 ou 3 pages, dans `tests/fixtures/` (généré par le test ou document public), avec un titre, des paragraphes et un tableau.
- [ ] Les numéros de page sont exacts.

## Hors périmètre

OCR, PPTX, images (étape 3).
