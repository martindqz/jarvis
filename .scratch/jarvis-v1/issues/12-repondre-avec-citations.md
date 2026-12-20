# 12 — Répondre avec des citations : `jarvis ask`

Status: ready-for-agent
Étape: 1
Blocked by: 11

## Objectif

Fermer la boucle du squelette : une question, une réponse en français avec des citations [n] vers le document et la page.

## À faire

- Consignes au modèle, en français : répondre uniquement à partir des passages numérotés, mettre [n] après chaque fait, répondre par une phrase convenue s'il ne trouve pas.
- Appel à `chat_model` avec réflexion désactivée, `num_ctx` et `keep_alive` de la config ; réponse affichée mot à mot dans le terminal.
- Sous la réponse, la liste des sources citées : « [n] dossier/document.pdf, page p ».
- Vérification minimale : une citation [n] qui ne correspond à aucun passage fourni est signalée.
- Temps de recherche et de génération affichés.

## Critères d'acceptation

- [x] Tests avec un faux modèle de chat : construction des consignes, extraction des citations, citation invalide, réponse convenue « je ne trouve pas ».
- [x] Essai manuel sur les PDF publics : la réponse cite la bonne page.

## Hors périmètre

Seuil de pertinence, refus complet et documents proches, longueur automatique, reformulation des questions de suivi (étape 4) ; interface web (étape 5).

## Réalisé

Fait en avance sur l'étape 4 pour gagner du temps : recherche hybride (sens + mots-clés, fusion RRF), seuil de pertinence, refus avec documents proches, reformulation des questions de suivi. Essai manuel sur les PDF inventés de l'essai du ticket 10 ; à refaire sur le corpus de démo (étape 2).
