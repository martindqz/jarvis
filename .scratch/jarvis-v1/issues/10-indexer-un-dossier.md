# 10 — Indexer un dossier : embeddings, LanceDB et registre

Status: ready-for-agent
Étape: 1
Blocked by: 02, 09

## Objectif

`jarvis index` lit les PDF du dossier des documents et remplit l'index (ADR 0005).

## À faire

- Embeddings des passages via Ollama (`embedding_model`), par lots.
- Table LanceDB des passages : vecteur, texte, contexte, chemin du document, dossier thématique, page, empreinte du document.
- Registre des documents dans SQLite : chemin, empreinte (SHA-256), état, date d'indexation, message d'erreur.
- `jarvis index` parcourt `docs_dir` (PDF seulement pour l'instant) : un document dont l'empreinte n'a pas changé est sauté ; un document modifié voit ses anciens passages remplacés ; un document disparu voit ses passages retirés.
- Le dossier thématique est le chemin du sous-dossier relatif à `docs_dir`.
- Une erreur sur un document le passe en état « erreur » et n'arrête pas les autres.
- Toutes les données vont dans `data_dir`, jamais dans le dépôt.

## Critères d'acceptation

- [x] Tests avec un faux modèle d'embeddings (vecteurs déterministes) et un dossier temporaire : premier index, relance sans changement, document modifié, document supprimé, document en erreur.
- [x] Essai manuel avec le vrai modèle (PDF inventés : contrat de test et PDF de `jarvis bench`). À refaire sur des PDF publics avec le corpus de démo (étape 2).

## Hors périmètre

Recherche plein texte (étape 4), surveillance en direct (étape 6).
