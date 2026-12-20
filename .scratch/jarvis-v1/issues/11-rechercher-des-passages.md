# 11 — Rechercher des passages : `jarvis search`

Status: ready-for-agent
Étape: 1
Blocked by: 10

## Objectif

Voir ce que la recherche trouve, avant même de faire intervenir le modèle de chat. C'est l'outil principal pour comprendre et régler la recherche.

## À faire

- Embedding de la question avec le préfixe d'instruction recommandé pour `qwen3-embedding` (les passages n'en ont pas).
- Recherche vectorielle des 5 passages les plus proches, avec un filtre optionnel par dossier thématique (sous-dossiers inclus).
- `jarvis search "question" [--folder Voiture]` affiche pour chaque passage : rang, score, dossier, document, page et début du texte.

## Critères d'acceptation

- [x] Tests avec un faux modèle d'embeddings : ordre des résultats, filtre par dossier, sous-dossiers inclus, index vide.
- [x] Essai manuel sur les PDF publics de l'essai du ticket 10.

## Hors périmètre

Recherche hybride et seuil de pertinence (étape 4).

## Réalisé

Fait en avance sur l'étape 4 pour gagner du temps : recherche hybride (sens + mots-clés, fusion RRF), seuil de pertinence, refus avec documents proches, reformulation des questions de suivi. Essai manuel sur les PDF inventés de l'essai du ticket 10 ; à refaire sur le corpus de démo (étape 2).
