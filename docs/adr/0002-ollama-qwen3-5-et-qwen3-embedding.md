# 0002 — Ollama, avec qwen3.5:9b pour le chat et qwen3-embedding:0.6b pour les embeddings

- Statut : accepté (vitesses à confirmer par la mesure de l'étape 0)
- Date : 2026-12-17

## Contexte

- Le serveur est un MacBook Air M1 (2020), 16 Go de mémoire unifiée, dédié à Jarvis. La carte graphique peut utiliser environ 11,5 Go.
- Tous les documents et toutes les réponses sont en français.
- Depuis la version 0.40 (septembre 2026), Ollama fait tourner par défaut les modèles Qwen et Gemma récents avec MLX sur les puces Apple. Les modèles Mistral et gpt-oss passent par l'ancien moteur llama.cpp.

## Décision

- **Moteur : Ollama**, installé sur les deux Macs (le Mac perso, un MacBook Air M5 de 16 Go, fait tourner les mêmes modèles pour le développement).
- **Modèle de chat : `qwen3.5:9b`** (6,6 Go en q4_K_M).
  - Mode réflexion désactivé (`think: false`).
  - Contexte fixé à 8 192 tokens (`num_ctx`), car Ollama le limite à 4 096 par défaut sous 24 Go.
  - Déchargé après 30 minutes sans question (`keep_alive`).
- **Modèle d'embeddings : `qwen3-embedding:0.6b`** (0,64 Go, jusqu'à 32 000 tokens). Les questions reçoivent le préfixe d'instruction recommandé par Qwen ; les passages non.
- Les noms et tags des modèles sont des réglages de la configuration. On fixe des tags explicites pour savoir si on obtient la variante MLX ou GGUF.

## Conséquences

- Vitesse estimée sur le M1 : environ 8 à 9 tokens/s en génération (extrapolation à partir de mesures sur M4, pas une mesure). L'étape 0 la mesure réellement.
- Changer de modèle d'embeddings oblige à réindexer tous les documents.
- `qwen3.5:9b` sera comparé à `gemma4:e4b` (plus rapide) et `gemma4:12b` (meilleur en français) avec `jarvis eval`.
- Ollama ne sait pas servir de reranker : pas de reranker dans la v1 (voir ADR 0005).
- Un bug MLX ouvert sur M1 (issue Ollama #18966, avec un modèle plus gros) est à surveiller ; repli possible sur un tag GGUF.

## Options écartées

- **MLX directement** : plus bas niveau, serveur à écrire soi-même.
- **llama.cpp, LM Studio** : plus de réglages manuels, ou application graphique peu adaptée à un serveur.
- **`mistral-small3.2:24b` (15 Go), `gpt-oss:20b` (14 Go)** : trop gros pour 16 Go.
- **`bge-m3`** : nettement moins bon en recherche française (Alloprof 49,0 contre 58,7).
- **`embeddinggemma`** : à égalité sur Alloprof, mais limité à 2 000 tokens et moins bon sur l'ensemble des tests multilingues.
- **`qwen3-embedding:4b`** : meilleur (Alloprof 65,4) mais 2,5 Go, trop lourd à côté du modèle de chat.
