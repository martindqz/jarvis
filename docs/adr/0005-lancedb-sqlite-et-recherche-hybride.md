# 0005 — LanceDB pour les passages, SQLite pour le reste, recherche hybride

- Statut : accepté
- Date : 2026-12-17

## Contexte

- Les papiers administratifs contiennent des chaînes exactes (plaque « AB-123-CD », numéro de contrat, numéro de série, montant) que la recherche par le sens retrouve mal.
- Les dossiers thématiques servent de filtres.
- Tout doit tourner en local, sans serveur de base de données à administrer.

## Décision

- **Recherche hybride** : la recherche par le sens (vecteurs) et la recherche par mots-clés (plein texte) sont lancées ensemble, puis leurs classements sont fusionnés (RRF). On garde **5 passages**.
- **LanceDB** stocke les passages : vecteur, texte, fichier, page, dossier. Sa recherche plein texte connaît le français (racines des mots, mots vides, accents) et il filtre par dossier avant la recherche.
- **SQLite** (inclus dans Python) stocke le reste : registre des fichiers (chemin, empreinte, état), conversations, file d'attente de l'indexeur.
- Les deux bases vivent dans un dossier de données **hors du dépôt** (`~/Library/Application Support/Jarvis` pendant le développement).
- **Pas de reranker dans la v1.** La chaîne de traitement est prévue pour en insérer un ; on décidera avec les questions-tests (candidat : `bge-reranker-v2-m3`). Le README le mentionne dans « Limites connues / Améliorations ».

## Conséquences

- Pas de serveur de base de données à lancer ni à sauvegarder : l'index se reconstruit en relançant l'indexation.
- Deux bases au lieu d'une, mais chacune fait ce qu'elle fait de mieux.

## Options écartées

- **SQLite + sqlite-vec** : un seul fichier, mais sqlite-vec est en version 0.1, n'a plus bougé depuis mai 2026, et la recherche plein texte de SQLite ne connaît pas le français.
- **Qdrant en mode local** : prévu pour du prototype, avertissement au-delà de 20 000 passages.
- **Chroma** : sa recherche hybride n'existe que dans leur service en ligne.
