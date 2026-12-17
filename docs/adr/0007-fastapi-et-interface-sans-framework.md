# 0007 — API FastAPI et interface en HTML, CSS et JavaScript simple

- Statut : accepté
- Date : 2026-12-17

## Contexte

L'interface est petite : un fil de chat, une barre de question, un menu de dossiers, un panneau de sources, une liste de conversations et une page « Documents ». Elle doit marcher sur le téléphone, sur le réseau local, et rester 100 % locale.

## Décision

- **FastAPI** expose une API séparée de l'interface. La réponse arrive mot à mot (streaming).
- **L'interface est en HTML, CSS et JavaScript simple**, servie par FastAPI, sans npm ni étape de compilation. Toutes les ressources (styles, petite bibliothèque d'affichage du texte mis en forme) sont stockées dans le dépôt : rien n'est chargé depuis Internet.
- **Sources** : chaque [n] est cliquable et ouvre un panneau avec le passage cité, une image de la page fabriquée par le serveur avec `pypdfium2` (le vrai scan s'il s'agit d'un scan), et un bouton « Ouvrir l'original » (PDF ouvert à la bonne page avec `#page=N`). Pour les PPTX : passage et téléchargement seulement. Les images s'affichent directement.
- **Filtres** : un menu des dossiers thématiques, découverts automatiquement, avec choix multiple, sous-dossiers inclus et « Tous » par défaut. Le filtre est mémorisé pour la conversation.
- **Page « Documents »** : état de chaque fichier (en attente, en cours, indexé, erreur) et bouton « Réindexer ».

## Conséquences

- Environ 300 à 400 lignes de JavaScript à écrire.
- L'interface est remplaçable sans toucher au moteur, puisque l'API est séparée.
- Pas d'aperçu des diapos PPTX dans la v1 (il faudrait LibreOffice) : limite connue du README.

## Options écartées

- **Streamlit, Gradio** : aspect prototype, médiocres sur mobile, peu pratiques pour ouvrir un PDF à la bonne page.
- **Chainlit** : rapide, mais on dépend de son interface.
- **React** : surdimensionné pour une seule page ; ajoute Node, npm et une étape de compilation au déploiement.
- **HTMX** : afficher une réponse mot à mot y est moins naturel.
