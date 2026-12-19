# 0008 — Indexeur séparé, surveillance du dossier et gestion de la mémoire

- Statut : accepté, confirmé par la mesure du 2026-12-19
- Date : 2026-12-17

## Contexte

Pendant une indexation, la mémoire de l'Air était estimée ainsi : macOS 3 à 4 Go, `qwen3.5:9b` 6,6 Go plus sa mémoire de travail, embeddings 0,6 Go, Docling environ 2,5 Go. Soit 13 à 14 Go sur 16, tout près de la limite. La mesure montre une marge plus confortable (voir « Mesures »). Au-delà, macOS utilise le disque (swap), ce qui est lent et use le SSD. L'usage réel du chat est ponctuel.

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

- La première question après une pause attend le rechargement du modèle : environ 4,4 s de plus sur l'Air.
- Pas besoin d'indexer la nuit : avec le modèle de chat chargé et Docling en pleine OCR, l'Air n'a pas utilisé de swap (voir « Mesures »). On garde l'indexation à tout moment.

## Mesures

Mesuré le 2026-12-19 sur l'Air avec `jarvis bench` (rapport : `docs/mesures/2026-12-19-air-m1.md`), sur 8 pages de test dont 4 scannées.

| | Air M1 |
|---|---|
| Docling sans OCR | 0,33 s par page |
| Docling avec OCR Apple forcé (fr-FR) | 0,62 s par page |
| Mémoire maximale de Docling | environ 1 Go (estimé : 2,5 Go) |
| Mémoire libre selon macOS, modèle de chat chargé, pendant l'OCR | 26 % avant, 20 % au pire moment |
| Swap utilisé | 0 Mo |

Le chargement de Docling avec OCR a pris 67 s, contre 6 s sans OCR. C'était le premier lancement sur l'Air : ce temps comprend peut-être un téléchargement unique. À revérifier à l'étape 3 ; si ce délai revient à chaque lancement, l'indexeur gardera Docling chargé pendant toute une série de fichiers, au lieu de le relancer pour chacun. Ces 8 pages de test sont simples ; de vrais documents (tableaux, photos de mauvaise qualité) seront plus lents.

## Options écartées

- **Modèle toujours chargé** : réponse immédiate, mais 6,6 Go bloqués en permanence pour un usage ponctuel.
- **Indexation dans le même programme que le serveur web** : un plantage de Docling ferait tomber le chat.
