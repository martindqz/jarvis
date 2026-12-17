# 01 — Initialiser le dépôt et l'outillage

Status: ready-for-agent
Étape: 0

## Objectif

Poser le squelette du projet Python, avec l'outillage qualité prêt dès le premier commit.

## À faire

- `git init` (branche `main`).
- Projet uv : `pyproject.toml`, `.python-version` à 3.13, paquet `src/jarvis/`.
- Une commande `jarvis` (point d'entrée) qui affiche son aide. Bibliothèque de ligne de commande légère au choix (Typer ou `argparse`), justifiée dans le message de commit.
- `ruff` (style et erreurs) et `pyright` (types, mode strict sur `src/`) configurés dans `pyproject.toml`.
- `pytest` avec un premier test trivial sur la commande `jarvis`.
- `.gitignore` : `.venv/`, `config.toml`, `data/`, `.DS_Store`, caches Python et outils.
- `LICENSE` (MIT).
- `README.md` minimal en français : une phrase de description, statut « en construction », lien vers `.scratch/jarvis-v1/spec.md` et `docs/adr/`.

## Critères d'acceptation

- [x] `uv sync` installe l'environnement en Python 3.13.
- [x] `uv run jarvis --help` affiche l'aide.
- [x] `uv run ruff check`, `uv run ruff format --check`, `uv run pyright` et `uv run pytest` passent.
- [x] Les fichiers existants (`AGENTS.md`, `CLAUDE.md`, `GLOSSARY.md`, `docs/`, `.scratch/`) sont dans le premier commit.

## Hors périmètre

Configuration (ticket 02), garde-fou (03), intégration continue (04).
