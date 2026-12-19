# 0002 — Ollama, avec qwen3.5:9b pour le chat et qwen3-embedding:0.6b pour les embeddings

- Statut : accepté, vitesses mesurées le 2026-12-19 (voir « Mesures »)
- Date : 2026-12-17

## Contexte

- Le serveur est un MacBook Air M1 (2020), 16 Go de mémoire unifiée, dédié à Jarvis. La carte graphique peut utiliser environ 11,5 Go.
- Tous les documents et toutes les réponses sont en français.
- Depuis la version 0.40 (septembre 2026), Ollama fait tourner par défaut les modèles Qwen et Gemma récents avec MLX sur les puces Apple. Les modèles Mistral et gpt-oss passent par l'ancien moteur llama.cpp.

## Décision

- **Moteur : Ollama**, installé sur les deux Macs (le Mac perso, un MacBook Air M5 de 16 Go, fait tourner les mêmes modèles pour le développement).
- **Modèle de chat : `qwen3.5:9b`**. Ollama installe la variante MLX (safetensors, nvfp4, 7,6 Go sur le disque).
  - Mode réflexion désactivé (`think: false`).
  - Contexte fixé à 8 192 tokens (`num_ctx`), car Ollama le limite à 4 096 par défaut sous 24 Go.
  - Déchargé après 30 minutes sans question (`keep_alive`).
- **Modèle d'embeddings : `qwen3-embedding:0.6b`** (0,64 Go, jusqu'à 32 000 tokens). Les questions reçoivent le préfixe d'instruction recommandé par Qwen ; les passages non.
- Les noms et tags des modèles sont des réglages de la configuration. On fixe des tags explicites pour savoir si on obtient la variante MLX ou GGUF.

## Conséquences

- Sur l'Air, une question type prend environ **50 secondes** (voir « Mesures ») : presque autant pour lire la consigne que pour écrire la réponse. C'est la limite principale de la v1. Pistes, à évaluer avec `jarvis eval` à l'étape 2 :
  - envoyer moins de texte au modèle (passages plus courts ou moins nombreux) ;
  - comparer avec `gemma4:e4b` et avec un tag GGUF de `qwen3.5:9b` ;
  - afficher la réponse au fur et à mesure (streaming), pour que l'attente se voie moins.
- Changer de modèle d'embeddings oblige à réindexer tous les documents.
- `qwen3.5:9b` sera comparé à `gemma4:e4b` (plus rapide) et `gemma4:12b` (meilleur en français) avec `jarvis eval`.
- Ollama ne sait pas servir de reranker : pas de reranker dans la v1 (voir ADR 0005).
- Un bug MLX ouvert sur M1 (issue Ollama #18966, avec un modèle plus gros) est à surveiller ; repli possible sur un tag GGUF.

## Mesures

Mesuré avec `jarvis bench` (consigne d'environ 2 800 tokens, réponse de 250 tokens, moyenne de 3 essais). Rapports : `docs/mesures/2026-12-19-air-m1.md` et `docs/mesures/2026-12-17-mac-perso-m5.md`.

| | Air M1 (serveur) | Mac perso M5 |
|---|---|---|
| Chargement à froid du modèle de chat | 4,4 s | 3,0 s |
| Lecture de la consigne | 106 tokens/s | 688 tokens/s |
| Génération | 11 tokens/s | 27 tokens/s |
| Question type, modèle chargé | **~49 s** (26 s de lecture + 23 s d'écriture) | ~13 s |
| Embeddings (passages d'environ 350 tokens) | 3,5 passages/s | 14,9 passages/s |

- La génération sur le M1 est un peu meilleure que l'estimation (11 tokens/s au lieu de 8 à 9), mais la **lecture de la consigne est lente** (106 tokens/s) : c'est elle qui double le temps de réponse. Le M5 lit 6,5 fois plus vite.
- Un token vaut environ **5,4 caractères** de français avec Qwen : le découpeur (ticket 09) utilise cette valeur.
- Embeddings : 1 000 passages s'indexent en environ 5 minutes sur l'Air.

## Options écartées

- **MLX directement** : plus bas niveau, serveur à écrire soi-même.
- **llama.cpp, LM Studio** : plus de réglages manuels, ou application graphique peu adaptée à un serveur.
- **`mistral-small3.2:24b` (15 Go), `gpt-oss:20b` (14 Go)** : trop gros pour 16 Go.
- **`bge-m3`** : nettement moins bon en recherche française (Alloprof 49,0 contre 58,7).
- **`embeddinggemma`** : à égalité sur Alloprof, mais limité à 2 000 tokens et moins bon sur l'ensemble des tests multilingues.
- **`qwen3-embedding:4b`** : meilleur (Alloprof 65,4) mais 2,5 Go, trop lourd à côté du modèle de chat.
