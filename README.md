# Jarvis

[![CI](https://github.com/martindqz/jarvis/actions/workflows/ci.yml/badge.svg)](https://github.com/martindqz/jarvis/actions/workflows/ci.yml)

**Jarvis est un projet personnel d'expérimentation autour de l'IA locale et du RAG.**

L'objectif était d'explorer le fonctionnement des modèles de langage exécutés en local, de comprendre les différentes étapes d'un pipeline RAG et de mettre ces notions en pratique à travers un outil que j'utiliserais.

Le résultat : un assistant documentaire qui exploite mes propres documents (PDF, PowerPoint, scans, photos) pour répondre à des questions en français, en citant systématiquement le document et la page d'origine. Le tout fonctionne localement, sans envoyer de données vers un service cloud.

![Démo de Jarvis : une question sur le contrôle technique, la réponse citée, puis la page scannée du document](docs/images/demo.gif)

*Capture réalisée à partir de documents de test fictifs.*

[**Essayer Jarvis avec le corpus de démonstration**](#essayer-avec-le-corpus-de-démo)

---

## Fonctionnalités

- **Lecture de documents** : PDF textuels ou scannés, PowerPoint, photos JPG, PNG et HEIC. L'OCR d'Apple Vision permet également de reconnaître le texte des scans et des images.
- **Recherche hybride** : combine recherche sémantique (embeddings) et recherche plein texte pour retrouver les passages les plus pertinents.
- **Réponses sourcées** : chaque information est accompagnée d'une citation. Un clic permet de consulter le passage, l'image de la page et le document original.
- **Limitation des hallucinations** : Jarvis peut refuser de répondre lorsqu'il ne trouve pas suffisamment d'informations pertinentes dans les documents.
- **Questions de suivi** : comprend le contexte d'une conversation et reformule les questions courtes avant de lancer une nouvelle recherche.
- **Organisation thématique** : possibilité de filtrer les recherches par sous-dossier, par exemple `Voiture/` ou `Cours/`.

## Architecture

Jarvis repose sur un pipeline RAG développé sans LangChain ni LlamaIndex. Chaque étape est implémentée séparément afin de garder le fonctionnement du système lisible, maîtrisable et testable.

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

Le système s'articule autour de deux grandes étapes :

1. **L'indexation** : les documents sont lus, découpés en passages, transformés en embeddings puis enregistrés dans une base de données locale.
2. **La recherche et la génération** : une question déclenche une recherche hybride. Les passages pertinents sont transmis au modèle, qui construit une réponse accompagnée de citations vérifiées.

Les détails des choix techniques et les alternatives étudiées sont disponibles dans les [décisions d'architecture (ADR)](docs/adr/).

## Stack technique

| Rôle                  | Technologie                                                          | Utilisation                                 |
| --------------------- | -------------------------------------------------------------------- | ------------------------------------------- |
| Exécution des modèles | [Ollama](https://ollama.com) (moteur MLX)                            | Inférence locale sur Apple Silicon          |
| Modèle de langage     | `qwen3.5:9b`                                                         | Génération des réponses en français         |
| Embeddings            | `qwen3-embedding:0.6b`                                               | Recherche sémantique multilingue            |
| Lecture des documents | [Docling](https://github.com/docling-project/docling) + Apple Vision | Extraction de texte et OCR                  |
| Base de données       | [LanceDB](https://lancedb.com)                                       | Stockage vectoriel et recherche plein texte |
| Données applicatives  | SQLite                                                               | Conversations et registre                   |
| Backend               | FastAPI                                                              | API et logique applicative                  |
| Interface             | HTML, CSS et JavaScript                                              | Interface web sans framework                |
| Qualité               | uv, Ruff, Pyright, Pytest, GitHub Actions                            | Tests, typage et intégration continue       |

## Évaluation

Pour évaluer le fonctionnement du pipeline, j'ai créé un corpus de démonstration accompagné de 15 questions de test.

Il contient différents types de documents (PDF textuels, scans, photo et PowerPoint), ainsi que des situations destinées à mettre la recherche à l'épreuve : informations contradictoires, formulations différentes ou données similaires à plusieurs endroits.

Les résultats sont obtenus avec `jarvis eval` :

| Indicateur                                       | Résultat |
| ------------------------------------------------ | -------: |
| Bonne page parmi les 5 passages retrouvés        |    12/12 |
| Bonne page en première position                  |    10/12 |
| Réponse correcte                                 |    12/12 |
| Bonne page citée                                 |    12/12 |
| Refus corrects lorsque l'information est absente |      3/3 |
| Refus injustifiés                                |        0 |

[Consulter le rapport d'évaluation complet](docs/evaluations/2026-12-21-demo-qwen3.5-9b.md).

J'ai aussi testé `ministral-3:8b`, un modèle de Mistral de taille comparable : il obtient les mêmes résultats, mais un peu plus lentement (3,5 s par question contre 2,8 s sur mon MacBook Air M5), car Ollama ne le fait pas tourner avec MLX, le moteur optimisé pour les puces Apple. [Voir son rapport](docs/evaluations/2026-12-21-demo-ministral-3-8b.md).

Ces résultats restent à nuancer : le corpus est volontairement réduit et constitué de documents fictifs. Des documents réels, des scans de mauvaise qualité ou des tableaux complexes représentent des cas plus difficiles.

L'objectif de cette évaluation est avant tout de vérifier le fonctionnement du pipeline de bout en bout et de pouvoir comparer différents réglages et modèles.

## Performances

Mesures réalisées sur un **MacBook Air M1 (16 Go de RAM)** :

| Mesure                                    |     Résultat |
| ----------------------------------------- | -----------: |
| Génération                                |  11 tokens/s |
| Lecture des passages                      | 106 tokens/s |
| Temps d'une question type                 |       \~49 s |
| Temps moyen sur les 15 questions-tests    |       \~12 s |
| Lecture d'une page avec OCR               |        0,6 s |
| Swap pendant l'indexation (modèle chargé) |         0 Mo |

Le même calcul prend environ 13 secondes sur mon MacBook Air M5.

[Consulter le rapport de mesure complet](docs/mesures/2026-12-19-air-m1.md).

## Installation et utilisation

### Prérequis

- macOS sur Apple Silicon (l'OCR utilise Apple Vision), avec 16 Go de RAM.
- [Ollama](https://ollama.com).
- [uv](https://docs.astral.sh/uv/).

### Installation

Récupérer le projet et installer les dépendances :

```bash
git clone https://github.com/martindqz/jarvis.git
cd jarvis

ollama pull qwen3.5:9b
ollama pull qwen3-embedding:0.6b

uv sync
cp config.example.toml config.toml
```

Configurer ensuite le chemin vers le dossier de documents (`docs_dir`) dans `config.toml`.

### Lancer Jarvis

```bash
# Indexer les documents nouveaux ou modifiés
uv run jarvis index

# Relancer automatiquement l'indexation toutes les 5 minutes
uv run jarvis index --every 300

# Poser une question depuis le terminal
uv run jarvis ask "Quelle est la franchise en cas de vol ?"

# Lancer l'interface web
uv run jarvis serve
```

L'interface est ensuite accessible à l'adresse [http://127.0.0.1:8000](http://127.0.0.1:8000).

### Essayer avec le corpus de démo

Un corpus fictif est fourni pour découvrir Jarvis sans utiliser de documents personnels.

```bash
# Générer les documents de démonstration
uv run python scripts/make_demo_docs.py

# Indexer le corpus
JARVIS_CONFIG=demo/config.demo.toml uv run jarvis index

# Lancer l'interface
JARVIS_CONFIG=demo/config.demo.toml uv run jarvis serve

# Lancer l'évaluation sur les 15 questions de test
JARVIS_CONFIG=demo/config.demo.toml uv run jarvis eval
```

### Accéder à Jarvis depuis d'autres appareils

L'interface peut être accessible depuis les autres appareils du réseau local (par exemple un téléphone).

Pour cela, il faut définir un mot de passe (`web_password`) et configurer `web_host = "0.0.0.0"` dans `config.toml`.

Sans mot de passe, Jarvis refuse d'écouter sur le réseau et reste accessible uniquement depuis la machine locale.

Tous les paramètres sont détaillés dans [config.example.toml](config.example.toml). Un autre fichier de configuration peut être utilisé via la variable d'environnement `JARVIS_CONFIG`.

## Confidentialité et protection des données

Jarvis est conçu pour fonctionner localement : les documents, les embeddings et les conversations restent sur la machine. Aucune donnée documentaire n'est envoyée vers un service cloud.

Pour limiter les risques de fuite accidentelle dans le dépôt Git, un garde-fou local peut être installé avant de commencer à travailler sur le projet.

Ce contrôle intervient avant chaque commit et bloque notamment :

- Les documents personnels, en dehors du corpus fictif situé dans `demo/`.
- Le fichier `config.toml` et les données générées par Jarvis.
- Les fichiers de plus de 5 Mo.
- Les termes considérés comme privés : noms des documents présents dans le dossier configuré et mots-clés définis manuellement.

Installation du garde-fou (une seule fois par clone du dépôt) :

```bash
uv run jarvis guard --install
```

Une liste de termes privés peut également être définie dans :

`~/.config/jarvis/termes-prives.txt`

Un terme par ligne (nom, adresse, plaque d'immatriculation, etc.).

Cette protection vise à éviter les erreurs de manipulation lors des commits. Elle constitue une précaution supplémentaire, et non une garantie absolue.

## Limites connues

- **Temps de réponse** : environ 12 secondes en moyenne sur le MacBook Air M1, jusqu'à 50 secondes pour une réponse longue.
- **Évaluation limitée** : seulement 15 questions sur un corpus fictif.
- **Indexation périodique** : pas de surveillance en temps réel du dossier ; `jarvis index --every` permet de relancer l'indexation à intervalle régulier.
- **OCR dépendant de macOS** : en dehors de macOS, les PDF textuels et PowerPoint restent lisibles, mais l'OCR Apple n'est pas disponible.
- **Pas de mémoire entre conversations** : chaque nouvelle conversation repart de zéro.
- **Calculs sur plusieurs documents** : additionner des montants répartis dans plusieurs documents reste fragile ; le modèle peut mélanger des dépenses sans rapport entre elles.

## Documentation

- [Spécification de la v1](.scratch/jarvis-v1/spec.md) : objectifs, comportement attendu et architecture.
- [Décisions d'architecture (ADR)](docs/adr/) : choix techniques, justifications et alternatives étudiées.
- [Glossaire](GLOSSARY.md) : vocabulaire et notions utilisées dans le projet.

## Licence

Ce projet est distribué sous licence [MIT](LICENSE).
