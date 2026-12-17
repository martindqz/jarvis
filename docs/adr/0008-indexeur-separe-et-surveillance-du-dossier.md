# 0008 — Indexeur séparé, surveillance du dossier et gestion de la mémoire

- Statut : accepté (à confirmer par la mesure de l'étape 0)
- Date : 2026-12-17

## Contexte

Pendant une indexation, la mémoire de l'Air se répartirait ainsi : macOS 3 à 4 Go, `qwen3.5:9b` 6,6 Go plus sa mémoire de travail, embeddings 0,6 Go, Docling environ 2,5 Go. Soit 13 à 14 Go sur 16, tout près de la limite. Au-delà, macOS utilise le disque (swap), ce qui est lent et use le SSD. L'usage réel du chat est ponctuel.

## Décision

**Trois programmes** : Ollama, le serveur web et l'indexeur.

- L'**indexeur est un programme séparé**. S'il plante, le chat continue, et la mémoire de Docling est libérée à la fin de chaque fichier.
- Il traite **un fichier à la fois** et attend la fin d'une réponse en cours avant de passer au fichier suivant.
- Le serveur web et l'indexeur se transmettent le travail par une **table SQLite** (file d'attente).
- Le modèle de chat est **déchargé après 30 minutes** sans question : la mémoire est libre pour l'indexation le reste du temps.

**Surveillance du dossier :**

- détection en direct des changements, plus une **revérification complète à chaque démarrage** ;
- un fichier n'est traité que quand sa taille n'a pas bougé depuis environ **10 secondes** ;
- fichiers ignorés : `.DS_Store`, `._*`, fichiers temporaires d'Office et de Syncthing, fichiers cachés, formats non pris en charge ;
- chaque fichier a une **empreinte de son contenu** : modifié, il est réindexé ; déplacé ou renommé, seul son chemin est mis à jour (pas de nouvel OCR) ; supprimé, ses passages sont retirés ;
- un fichier illisible (PDF protégé par mot de passe, fichier abîmé) passe en état « erreur » avec un message, sans faire planter Jarvis.

## Conséquences

- La première question après une pause attend le rechargement du modèle (quelques secondes, à mesurer).
- Si la mesure de l'étape 0 montre trop de swap, la grosse indexation initiale se fera la nuit, modèle de chat déchargé.

## Options écartées

- **Modèle toujours chargé** : réponse immédiate, mais 6,6 Go bloqués en permanence pour un usage ponctuel.
- **Indexation dans le même programme que le serveur web** : un plantage de Docling ferait tomber le chat.
