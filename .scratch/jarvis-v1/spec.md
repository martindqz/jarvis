# Spec — Jarvis v1

- Statut : validée le 2026-12-17
- Décisions détaillées : `docs/adr/0001` à `0011`. Vocabulaire : `GLOSSARY.md`.

## Problème

Les documents personnels (papiers administratifs, voiture, cours en PDF et PowerPoint) sont nombreux et dispersés. Retrouver une information précise (« quand expire mon assurance auto ? ») oblige à ouvrir les fichiers un par un.

## Objectif

Un assistant **100 % local**, en français, qui répond à des questions **uniquement à partir des documents**, en citant le **document et la page exacte**, et qui dit « je ne trouve pas » quand l'information n'y est pas.

Deux buts secondaires : apprendre l'IA locale (Ollama, embeddings, base vectorielle, RAG) et montrer un projet propre aux recruteurs.

## Non-objectifs de la v1

Reranker, aperçu des diapos PPTX, envoi de fichiers par l'interface, Tailscale, bouton court/détaillé, fichiers Word et Excel, notation des réponses par un modèle, détection automatique du dossier thématique. Ils figurent dans la section « Limites connues / Améliorations » du README.

## Utilisateur

Une seule personne, propriétaire des documents, depuis son Mac perso et son iPhone, sur le réseau local.

## Comportement attendu

### Indexation

- Formats : PDF (texte ou scanné), PPTX (une diapo = une page), JPG, PNG, HEIC (une image = la page 1).
- Les pages sans texte passent par l'OCR d'Apple, en français.
- Un nouveau document déposé dans le dossier des documents est indexé automatiquement ; un document modifié est réindexé ; déplacé ou renommé, il n'est pas réanalysé ; supprimé, il disparaît de l'index.
- La page « Documents » montre l'état de chaque document et permet de le réindexer.
- Un document illisible passe en état « erreur » avec un message.

### Questions et réponses

- Jarvis cherche les 5 passages les plus pertinents par recherche hybride, filtrée par les dossiers thématiques choisis (« Tous » par défaut, sous-dossiers inclus).
- La réponse s'affiche mot à mot, en français, avec une citation [n] après chaque fait.
- Sa longueur s'adapte à la question, dans la limite d'environ 600 tokens.
- Chaque citation est cliquable : passage cité, image de la page, bouton « Ouvrir l'original ».
- Si rien n'est assez pertinent, ou si la réponse n'a aucune citation valide, Jarvis répond « je ne trouve pas » et montre les 3 documents les plus proches.
- Les questions de suivi sont reformulées avant la recherche ; la reformulation s'affiche.
- Les conversations sont enregistrées et listées.

### Accès

- `http://jarvis.local:8000` sur le réseau local, protégé par un mot de passe unique.

## Architecture

```
Mac perso                                   L'Air (serveur)
─────────                                   ───────────────
Documents/Jarvis/ (iCloud,  ──Syncthing──▶  ~/JarvisDocs/ (réception seule)
 « Conserver téléchargé »)    (envoi seul)        │
                                                  ▼
                                            Indexeur ──▶ Docling + OCR Apple
                                                  │       ──▶ découpeur maison
                                                  │       ──▶ Ollama (qwen3-embedding:0.6b)
                                                  ▼
                                            LanceDB (passages)   SQLite (registre,
                                                  ▲               conversations, file)
                                                  │                    ▲
iPhone / Mac perso ──HTTP──▶ FastAPI + interface HTML/JS ──────────────┘
                                   │
                                   └──▶ Ollama (qwen3.5:9b)
```

Trois services système sur l'Air : Ollama, le serveur web, l'indexeur.

## Pile technique

| Rôle | Choix | ADR |
|---|---|---|
| Langage | Python 3.13, uv | 0001 |
| Pipeline RAG | écrit à la main | 0001 |
| Moteur de modèles | Ollama | 0002 |
| Modèle de chat | `qwen3.5:9b`, sans réflexion, contexte 8 192, déchargé après 30 min | 0002 |
| Modèle d'embeddings | `qwen3-embedding:0.6b` | 0002 |
| Lecture et OCR | Docling + `ocrmac` | 0003 |
| Découpage | maison, un passage = une page | 0004 |
| Stockage | LanceDB (passages) + SQLite (le reste) | 0005 |
| Réponses | 3 protections, reformulation, 3 derniers échanges | 0006 |
| Web | FastAPI + HTML/CSS/JS sans framework | 0007 |
| Processus | indexeur séparé, surveillance du dossier | 0008 |
| Synchronisation | Syncthing depuis iCloud Drive | 0009 |
| Serveur | FileVault + SSH, services système, mot de passe | 0010 |
| Dépôt | garde-fou, privé puis public, ruff/pyright/pytest, CI | 0011 |

## Données et emplacements

| Quoi | Mac perso (dev) | L'Air |
|---|---|---|
| Dépôt | `~/Developer/jarvis` | `~/jarvis` (cloné depuis GitHub) |
| Documents | `Documents/Jarvis/` (iCloud) | `~/JarvisDocs` |
| Données (LanceDB, SQLite) | `~/Library/Application Support/Jarvis` | `~/Library/Application Support/Jarvis` |
| Configuration locale | `config.toml` (ignoré par Git) | `config.toml` (ignoré par Git) |
| Termes privés du garde-fou | hors du dépôt | — |

Aucun document, aucune donnée et aucune configuration locale n'entre dans le dépôt.

## Ordre de construction

| Étape | Contenu | Tickets | Avancement |
|---|---|---|---|
| 0 | Socle du dépôt (uv, ruff, pyright, pytest, CI, garde-fou, configuration) et mesure sur l'Air | 01 à 07 | fait |
| 1 | Squelette en ligne de commande : PDF texte → passages → embeddings → LanceDB → `jarvis ask` avec citations | 08 à 12 | fait |
| 2 | Corpus de démo, questions-tests, `jarvis eval` | à découper | à faire (demande les PDF publics du corpus) |
| 3 | Lecture complète : OCR, PPTX, images, tableaux | sans ticket | fait |
| 4 | Recherche hybride, 3 protections, longueur, reformulation, comparaison des modèles | 11, 12 | fait, sauf réglage du seuil et comparaison des modèles (demandent l'étape 2) |
| 5 | Interface web complète et mot de passe ; puis dépôt rendu public après scan | sans ticket | interface faite ; passage en public à faire |
| 6 | Indexeur en service et surveillance du dossier | à découper | simplifié : `jarvis index --every N` ; le service macOS vient avec l'étape 7 |
| 7 | Mise en serveur de l'Air : services, FileVault, veille, Syncthing, `jarvis.local`, déploiement | à découper | à faire (sur l'Air) |
| 8 | Finitions portfolio : README FR et EN (accroche technique : RAG local, Ollama/Qwen, Docling + OCR, recherche hybride LanceDB, citations ; pile technique ; feuille de route), GIF, schéma, résultats, limites connues | à découper | README FR et capture faits ; le reste après l'étape 2 |

Les étapes 2 à 8 seront découpées en tickets quand on y arrivera : les mesures et les premiers chiffres changeront des détails.

### Simplifications décidées pour tenir les délais

Pour avoir une version montrable rapidement, les étapes 3 à 5 ont été faites sans tickets séparés (le détail est dans les messages de commit), et :

- **Surveillance du dossier** : pas de surveillance en direct des fichiers. L'indexeur relit le dossier à intervalle régulier (`jarvis index --every 300`). Un document inchangé ne coûte que le calcul de son empreinte, donc ce passage régulier reste léger. Un document déposé est interrogeable au plus tard quelques minutes après.
- **Réindexer depuis la page « Documents »** : remplacé par `jarvis index` ; la page « Documents » montre l'état et les erreurs.
- **Questions-tests** : 15 au lieu de 30 pour la première évaluation.

## Critères de réussite de la v1

- Une question sur le corpus de démo donne la bonne page parmi les 5 passages dans la majorité des cas (objectif chiffré fixé à l'étape 2, d'après les premiers résultats).
- Les questions sans réponse donnent un refus.
- Toute citation affichée correspond à un passage fourni.
- Un document déposé dans `Documents/Jarvis/` sur le Mac perso devient interrogeable sur l'Air sans action manuelle.
- Jarvis redémarre seul après un plantage, et après un déverrouillage FileVault en SSH.
- Aucun document ni donnée personnelle dans l'historique Git.

## Questions ouvertes (à trancher par la mesure)

- Vitesse réelle de `qwen3.5:9b` sur le M1 (génération, lecture des passages, chargement) — étape 0.
- Mémoire pendant une indexation Docling avec le modèle de chat chargé — étape 0.
- Valeur du seuil de pertinence — étape 4, avec les questions-tests.
- Comptage des tokens pour le découpeur (approximation par caractères au départ) — étape 2.
