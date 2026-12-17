# 04 — Intégration continue GitHub Actions

Status: ready-for-agent
Étape: 0
Blocked by: 01

## Objectif

À chaque envoi sur GitHub, vérifier automatiquement le style, les types et les tests.

## À faire

- `.github/workflows/ci.yml` : installe uv et Python 3.13, puis lance `ruff check`, `ruff format --check`, `pyright` et `pytest`.
- Aucun test ne doit avoir besoin d'Ollama ni de vrais documents.
- Badge CI dans le README.

## Critères d'acceptation

- [x] Le workflow est valide (vérifié localement, par exemple avec `actionlint` si disponible).
- [x] Il passe sur GitHub une fois le dépôt créé (ticket 05).
