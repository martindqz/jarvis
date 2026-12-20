# Jarvis

[![CI](https://github.com/mesrlne/jarvis/actions/workflows/ci.yml/badge.svg)](https://github.com/mesrlne/jarvis/actions/workflows/ci.yml)

Assistant documentaire **100 % local**, en français. Il répond à des questions à partir de tes documents (PDF, PowerPoint, scans, photos) en citant **le document et la page exacte**. Quand l'information n'y est pas, il dit « je ne trouve pas ». Il tourne sur un MacBook Air M1 avec Ollama et n'envoie rien sur Internet.

![L'interface de Jarvis : une question, la réponse citée et le panneau de la source avec l'image de la page](docs/images/interface.jpg)

*Capture faite sur des documents de test inventés.*

## Ce que fait Jarvis

- **Il lit les documents** : PDF texte ou scannés, PowerPoint, photos JPG, PNG et HEIC. L'OCR d'Apple reconnaît le texte des scans et des images, en français.
- **Il cherche** les 5 passages les plus utiles par **recherche hybride**. Elle combine le sens (embeddings) et les mots exacts (plein texte), utile par exemple pour un numéro de contrat.
- **Il répond** au fil de l'eau, avec une citation `[n]` après chaque fait. Un clic sur une citation montre le passage, l'image de la page et un lien vers le document original.
- **Il refuse plutôt que d'inventer**, grâce à trois protections :
  1. un seuil de pertinence avant d'appeler le modèle ;
  2. des consignes strictes ;
  3. la vérification des citations après la réponse.
- **Il comprend les questions de suivi**, comme « Et pour le vol ? ». Il les reformule avant la recherche et affiche la reformulation.
- **Il filtre par dossiers thématiques** : les sous-dossiers du dossier des documents, par exemple `Voiture/` ou `Cours/`.

## Comment ça marche

```mermaid
flowchart LR
    subgraph Indexation["Indexation (jarvis index)"]
        D[Documents<br>PDF, PPTX, images] --> R[Docling<br>+ OCR Apple]
        R --> C[Découpeur maison<br>1 passage = 1 page]
        C --> E[Embeddings<br>qwen3-embedding:0.6b]
        E --> L[(LanceDB<br>vecteurs + plein texte)]
    end
    subgraph Question["Question (interface web ou jarvis ask)"]
        Q[Question] --> F[Reformulation<br>si question de suivi]
        F --> H[Recherche hybride<br>fusion RRF]
        L --> H
        H --> S{Assez<br>pertinent ?}
        S -- non --> N[« Je ne trouve pas »<br>+ documents proches]
        S -- oui --> G[qwen3.5:9b<br>réponse citée]
        G --> V[Vérification<br>des citations]
    end
```

Le pipeline RAG est **écrit à la main**, sans LangChain ni LlamaIndex, pour que chaque étape reste lisible et testable. Les raisons de chaque choix sont dans les [décisions d'architecture](docs/adr/).

## Pile technique

| Rôle | Outil | Pourquoi |
|---|---|---|
| Modèles | [Ollama](https://ollama.com) (moteur MLX) | Tourne en local sur Apple Silicon |
| Modèle de réponse | `qwen3.5:9b` | Bon en français, tient dans 16 Go ([mesures](docs/mesures/)) |
| Embeddings | `qwen3-embedding:0.6b` | Multilingue, léger |
| Lecture des documents | [Docling](https://github.com/docling-project/docling) + OCR Apple (Vision) | PDF, PPTX, tableaux, scans |
| Index | [LanceDB](https://lancedb.com) | Vecteurs et plein texte (racinisation française) dans un seul fichier |
| Registre, conversations | SQLite | Simple, sans serveur |
| Web | FastAPI, puis HTML, CSS et JavaScript sans framework | Pas d'étape de compilation |
| Qualité | uv, ruff, pyright (strict), pytest, GitHub Actions | 142 tests, tous sans Ollama ni vrais documents |

## Mesures sur le MacBook Air M1 (16 Go)

| | |
|---|---|
| Génération | 11 tokens/s |
| Lecture des passages | 106 tokens/s |
| Question type (5 passages, réponse moyenne) | environ 49 s |
| Lecture d'une page avec OCR | 0,6 s |
| Swap pendant l'indexation, modèle chargé | 0 Mo |

Le détail est dans le [rapport de mesure](docs/mesures/2026-12-19-air-m1.md). Le même calcul prend environ 13 s sur un Mac M5.

## Utilisation

Prérequis : [uv](https://docs.astral.sh/uv/) et [Ollama](https://ollama.com), sur un Mac Apple Silicon (l'OCR utilise Vision, d'Apple).

```bash
ollama pull qwen3.5:9b
ollama pull qwen3-embedding:0.6b
uv sync
cp config.example.toml config.toml    # puis indique ton dossier de documents (docs_dir)
```

```bash
uv run jarvis index                   # indexe les documents nouveaux ou modifiés
uv run jarvis index --every 300       # …et recommence toutes les 5 minutes
uv run jarvis ask "Quelle est la franchise en cas de vol ?"
uv run jarvis serve                   # interface web sur http://127.0.0.1:8000
```

Pour ouvrir l'interface aux autres appareils du réseau local (par exemple un téléphone), choisis un mot de passe (`web_password`) et l'adresse `web_host = "0.0.0.0"` dans `config.toml`. Sans mot de passe, Jarvis refuse d'écouter ailleurs que sur ce Mac.

Tous les réglages sont expliqués dans [config.example.toml](config.example.toml). Pour utiliser un autre fichier de configuration, définis la variable `JARVIS_CONFIG`.

## Limites connues

- **Lent sur un M1** : compter environ 50 s par réponse. Le texte s'affiche mot à mot pour que l'attente se voie moins.
- **Seuil de pertinence provisoire** (0,45) : il sera réglé avec les questions-tests du corpus de démo.
- **Pas de surveillance en direct du dossier** : `jarvis index --every` le relit à intervalle régulier.
- **macOS seulement pour l'OCR** : ailleurs, les PDF texte et les PowerPoint restent lisibles.
- **Pas de mémoire entre conversations** : chaque conversation repart de zéro.

## Feuille de route

- [x] Socle, configuration, garde-fou, CI, mesures sur l'Air
- [x] Lecture (PDF, scans, PowerPoint, images), découpage, indexation
- [x] Recherche hybride, réponses citées, refus, questions de suivi
- [x] Interface web
- [ ] Corpus de démo public, questions-tests et `jarvis eval` (taux de bonnes pages, taux de refus justes)
- [ ] Mise en serveur de l'Air : services au démarrage, Syncthing, `jarvis.local`
- [ ] README en anglais, GIF de démonstration

## Développement

```bash
uv run pytest              # tests
uv run ruff check          # style et erreurs
uv run ruff format         # mise en forme
uv run pyright             # vérification des types
```

Documentation du projet :

- [Spec de la v1](.scratch/jarvis-v1/spec.md) : objectif, comportement attendu, architecture, avancement ;
- [Décisions d'architecture (ADR)](docs/adr/) : chaque choix technique, ses raisons et les options écartées ;
- [Glossaire](GLOSSARY.md) : le vocabulaire du projet.

### Garde-fou de confidentialité

Avant chaque commit, un garde-fou bloque :

- les documents hors de `demo/` ;
- `config.toml` et les données de Jarvis ;
- les fichiers de plus de 5 Mo ;
- tout terme privé : les noms des vrais documents (lus dans `docs_dir`) et les termes d'une liste privée.

```bash
uv run jarvis guard --install    # une fois par clone du dépôt
```

La liste de termes privés (nom, adresse, plaque…) va dans `~/.config/jarvis/termes-prives.txt`, une ligne par terme, hors du dépôt.

## Licence

[MIT](LICENSE)
