# 09 — Découpeur : des passages d'une seule page

Status: ready-for-agent
Étape: 1
Blocked by: 08

## Objectif

Découper les éléments en passages, selon les règles de l'ADR 0004.

## Règles

- Un passage regroupe des éléments consécutifs d'**une seule page**.
- Taille visée : `chunk_target_tokens` (350), entre environ 300 et 400 tokens. 1 token ≈ 5,4 caractères, valeur mesurée par `jarvis bench` (ADR 0002), documentée dans le code.
- Un paragraphe trop long est coupé entre deux phrases.
- Un tableau reste entier ; s'il dépasse largement la taille visée, il est coupé par lignes en répétant l'en-tête.
- Chaque passage commence par son contexte : « Dossier > Fichier > Section ».
- Chaque passage garde : chemin du document, dossier thématique, page, texte, contexte.

## Critères d'acceptation

- [x] Fonction pure (sans Docling ni Ollama), testée sur des éléments construits à la main.
- [x] Tests : jamais deux pages dans un passage ; tableau gardé entier ; gros tableau coupé avec en-tête répété ; long paragraphe coupé entre deux phrases ; contexte correct ; page vide ignorée.
