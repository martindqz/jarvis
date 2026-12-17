# 0011 — Confidentialité du dépôt, langue et outillage qualité

- Statut : accepté
- Date : 2026-12-17

## Contexte

Le dépôt sera public pour servir de portfolio, mais aucune donnée personnelle ni aucun document privé ne doit y entrer. Rendre public un dépôt publie aussi tout son historique.

## Décision

**Emplacement**
- Le dépôt vit dans `~/Developer/jarvis`, **hors d'iCloud** (iCloud corrompt les dépôts Git et l'environnement Python). GitHub sert de copie de sécurité du code.

**Confidentialité**
- **Garde-fou avant chaque commit**, actif dès le premier commit. Il bloque :
  - tout PDF, PPTX ou image en dehors du dossier `demo/` ;
  - `config.toml`, le dossier de données et les gros fichiers ;
  - les **mots interdits** : les noms des vrais fichiers lus dans le dossier des documents, plus une liste de termes sensibles (nom, adresse, plaque, numéros de contrat) stockée **hors du dépôt**.
- **Dépôt privé pendant le développement**, rendu public une fois l'interface web en place, après un scan complet de l'historique (mots interdits + `gitleaks`).
- **`.scratch/` (spec et tickets) est public** ; ses exemples viennent uniquement du corpus de démo.

**Démonstration et évaluation**
- **Corpus de démo** : une quinzaine de documents publics sous Licence Ouverte (licence vérifiée pour chacun), rangés en dossiers thématiques, avec au moins un PDF scanné, un PPTX et une photo de téléphone ; moins de 20 Mo environ ; un fichier `SOURCES` indique l'origine et la licence de chacun.
- **Questions-tests** : une trentaine de questions sur le corpus de démo (fichier et page attendus, fait clé), environ 5 questions sans réponse, quelques enchaînements de questions de suivi. `jarvis eval` mesure : bonne page parmi les 5 passages, refus corrects, citations valides, fait clé présent, temps moyen. Pas de notation par un modèle dans la v1.
- Un second jeu de questions-tests, sur les vrais documents, reste dans le dossier de données, hors du dépôt.

**Langue**
- En français : README, ADR, tickets, commentaires, docstrings, messages de commit, interface, consignes au modèle, questions-tests.
- En anglais : les noms des variables, fonctions et fichiers de code.
- En bonus : `README.en.md`.

**Outillage**
- `ruff` (style et erreurs), `pyright` (types), `pytest` (tests). Les tests tournent **sans Ollama**, avec de faux modèles.
- Intégration continue GitHub Actions (style, types, tests) à chaque envoi, avec un badge dans le README.
- Licence MIT.
- Temps de chaque étape (reformulation, recherche, génération) enregistré pour chaque question et affiché dans un panneau de développement.

## Conséquences

- Les erreurs de débutant restent privées pendant le développement.
- Le garde-fou doit être fiable dès le début : il a ses propres tests.

## Options écartées

- **Dépôt public dès le premier jour** : une fuite serait publique immédiatement.
- **`.scratch/` privé** : plus sûr, mais on perd la démonstration de la méthode ; le garde-fou couvre le risque.
- **Tout en anglais** : le français est prioritaire pour ce projet.
