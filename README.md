# Jarvis

[![CI](https://github.com/mesrlne/jarvis/actions/workflows/ci.yml/badge.svg)](https://github.com/mesrlne/jarvis/actions/workflows/ci.yml)

Assistant documentaire **100 % local**, en français : il répond à des questions à partir de tes documents (PDF, PowerPoint, scans, photos) en citant **le document et la page exacte**, et dit « je ne trouve pas » quand l'information n'y est pas. Il tourne sur un MacBook Air M1 avec Ollama, sans rien envoyer sur Internet.

> **Statut : en construction.** Le socle du projet est en place ; le pipeline RAG arrive étape par étape.

## Documentation

- [Spec de la v1](.scratch/jarvis-v1/spec.md) : objectif, comportement attendu, architecture, ordre de construction.
- [Décisions d'architecture (ADR)](docs/adr/) : chaque choix technique, ses raisons et les options écartées.
- [Glossaire](GLOSSARY.md) : le vocabulaire du projet.

## Développement

Prérequis : [uv](https://docs.astral.sh/uv/).

```bash
uv sync                    # installe Python 3.13 et les dépendances
uv run jarvis --help       # lance la commande
uv run pytest              # tests
uv run ruff check          # style et erreurs
uv run ruff format         # mise en forme
uv run pyright             # vérification des types
```

## Configuration

Chaque machine a son propre `config.toml`, jamais commité :

```bash
cp config.example.toml config.toml   # puis adapte docs_dir à ta machine
```

Tous les réglages sont expliqués dans [config.example.toml](config.example.toml). Pour utiliser un autre fichier, définis la variable `JARVIS_CONFIG`.

## Garde-fou de confidentialité

Avant chaque commit, un garde-fou bloque les documents hors de `demo/`, `config.toml`, les données de Jarvis, les fichiers de plus de 5 Mo, et tout terme privé : les noms de tes vrais documents (lus dans `docs_dir`) et les termes de ta liste privée.

```bash
uv run jarvis guard --install    # une fois par clone du dépôt
```

Ta liste de termes privés (nom, adresse, plaque…) va dans `~/.config/jarvis/termes-prives.txt`, une ligne par terme, hors du dépôt.

## Licence

[MIT](LICENSE)
