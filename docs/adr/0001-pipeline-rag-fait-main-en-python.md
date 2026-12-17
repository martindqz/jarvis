# 0001 — Pipeline RAG écrit à la main, en Python 3.13

- Statut : accepté
- Date : 2026-12-17

## Contexte

Jarvis sert à deux choses : apprendre l'IA locale (Ollama, embeddings, base vectorielle, RAG) et montrer un projet propre à des recruteurs. Le cœur du produit est la citation exacte du fichier et de la page ; il faut donc maîtriser chaque étape entre la lecture d'un document et la réponse.

## Décision

- **Langage : Python 3.13**, géré par **uv** sur le Mac perso et sur le MacBook Air.
- **Le pipeline RAG est écrit à la main** : lecture, découpage, embeddings, recherche, consignes au modèle, vérification des citations. On s'appuie sur des bibliothèques ciblées (client Ollama, LanceDB, Docling), pas sur un framework RAG.

## Conséquences

- Plus de code à écrire, mais chaque étape est comprise et testable.
- Le contrôle des citations (fichier + page) est total.
- Python 3.13 plutôt que 3.14 : LanceDB 0.42 n'est officiellement pris en charge que jusqu'à 3.13, et torchvision (dépendance de Docling) exclut Python 3.14.1.

## Options écartées

- **TypeScript** : écosystème plus pauvre pour lire les PDF et faire du RAG.
- **LangChain / LlamaIndex** : beaucoup de choses se passent en coulisses (mauvais pour apprendre), API qui change souvent, aspect « projet de tutoriel ».
- **Python 3.14** : prise en charge incomplète par les dépendances (voir ci-dessus).
