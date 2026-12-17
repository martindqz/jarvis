# 0004 — Découpage maison : un passage ne déborde jamais sur la page suivante

- Statut : accepté
- Date : 2026-12-17

## Contexte

On ne donne pas un document entier au modèle : on le découpe en passages, on cherche les plus pertinents, puis on les cite. Pour citer « la page exacte », un passage ne doit appartenir qu'à une seule page.

## Décision

Jarvis a son propre découpeur, qui travaille sur les éléments fournis par Docling (titres, paragraphes, tableaux) :

- un passage regroupe des éléments consécutifs **d'une seule page** ;
- il fait environ **300 à 400 tokens** ; un paragraphe trop long est coupé entre deux phrases ;
- **un tableau reste entier** ; s'il est énorme, il est coupé par lignes en répétant l'en-tête ;
- chaque passage commence par son **contexte**, par exemple « Voiture > assurance-2024.pdf > Garanties ». Ce contexte est utilisé pour les embeddings et pour la recherche par mots-clés.

## Conséquences

- Les citations de page sont exactes par construction.
- C'est la partie la plus formatrice à écrire, et elle se teste facilement sans modèle.
- Pour le squelette (étape 1), le nombre de tokens est approché à partir du nombre de caractères ; à affiner si les questions-tests montrent un problème.

## Options écartées

- **Le `HybridChunker` de Docling** : prêt à l'emploi, mais il laisse un passage s'étendre sur plusieurs pages.
- **Un découpage à taille fixe** : coupe au milieu des phrases et des tableaux, et ignore les pages.
