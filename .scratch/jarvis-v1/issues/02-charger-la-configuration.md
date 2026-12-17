# 02 — Charger la configuration locale

Status: ready-for-agent
Étape: 0
Blocked by: 01

## Objectif

Chaque machine a ses propres réglages (chemins, modèles), jamais commités. Le code les lit à un seul endroit.

## À faire

- `config.example.toml` commité, commenté en français, avec au moins :
  - `docs_dir` : dossier des documents ;
  - `data_dir` : dossier des données (défaut : `~/Library/Application Support/Jarvis`) ;
  - `ollama_host` (défaut : `http://127.0.0.1:11434`) ;
  - `chat_model` (`qwen3.5:9b`), `embedding_model` (`qwen3-embedding:0.6b`) ;
  - `num_ctx` (8192), `keep_alive` (`30m`) ;
  - `chunk_target_tokens` (350) ;
  - `private_terms_file` : liste de termes privés pour le garde-fou, hors du dépôt (défaut : `~/.config/jarvis/termes-prives.txt`).
- Lecture de `config.toml` à la racine du dépôt, ou du chemin donné par la variable d'environnement `JARVIS_CONFIG`.
- Un objet de configuration typé ; les `~` sont développés.
- Message d'erreur clair en français si le fichier manque ou si une valeur est invalide.

## Critères d'acceptation

- [ ] Tests : fichier valide, fichier absent, valeur invalide, `JARVIS_CONFIG`, valeurs par défaut.
- [ ] `config.toml` est bien ignoré par Git.

## Hors périmètre

Réglages du serveur web et du mot de passe (étape 5).
