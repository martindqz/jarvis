# 06 — Script de mesure des performances

Status: ready-for-agent
Étape: 0
Blocked by: 02

## Objectif

Mesurer, au lieu d'estimer, ce que l'Air sait faire : c'est la question ouverte principale de la spec (ADR 0002 et 0008).

## À faire

Une commande `jarvis bench` qui mesure et écrit un rapport Markdown :

- **Modèle de chat** (`chat_model`, réflexion désactivée, `num_ctx` de la config) :
  - temps de chargement à froid ;
  - vitesse de lecture d'une consigne d'environ 3 000 tokens (tokens/s) ;
  - vitesse de génération sur une réponse d'environ 250 tokens (tokens/s) ;
  - moyenne sur 3 essais.
- **Modèle d'embeddings** : passages par seconde sur 100 passages factices d'environ 350 tokens.
- **Docling** sur les PDF d'un dossier donné en argument : secondes par page, avec et sans OCR forcé, et mémoire maximale du programme.
- **Mémoire de la machine** pendant Docling, modèle de chat chargé : pression mémoire et swap utilisé (`vm_stat`, `sysctl vm.swapusage`).
- En tête du rapport : modèle de Mac, puce, mémoire, version de macOS, version d'Ollama, tags exacts des modèles.

Les textes de test sont générés ou tirés de documents publics ; aucun vrai document n'est nécessaire.

## Critères d'acceptation

- [x] Fonctionne sur le Mac perso et produit un rapport lisible.
- [x] Les parties qui ne dépendent pas d'Ollama (formatage du rapport, calculs) sont testées.
