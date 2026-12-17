# 03 — Garde-fou de confidentialité avant chaque commit

Status: ready-for-agent
Étape: 0
Blocked by: 02

## Objectif

Rendre impossible, par erreur, le commit d'un document ou d'une donnée personnelle (voir ADR 0011).

## À faire

Un script versionné (par exemple `scripts/hooks/pre-commit`, en Python) et une commande pour l'installer dans `.git/hooks/`. Il examine les fichiers **ajoutés au commit** et bloque si :

1. un fichier `.pdf`, `.pptx`, `.ppt`, `.jpg`, `.jpeg`, `.png`, `.heic`, `.docx`, `.xlsx` se trouve **hors de `demo/`** (exception explicite pour les petits fichiers de test dans `tests/fixtures/`) ;
2. le fichier s'appelle `config.toml`, ou se trouve dans un dossier de données ;
3. un fichier dépasse 5 Mo ;
4. le contenu ou le nom d'un fichier contient un **mot interdit**, sans tenir compte des majuscules ni des accents. Les mots interdits sont :
   - les noms (sans extension) des documents présents dans `docs_dir` ;
   - les lignes du fichier `private_terms_file`.

Si `docs_dir` ou `private_terms_file` est absent, le garde-fou affiche un avertissement mais continue avec ce qu'il a.

Le message de blocage indique le fichier et la règle en cause.

## Critères d'acceptation

- [ ] Tests pour chaque règle, avec des documents et des termes fictifs créés dans un dossier temporaire.
- [ ] Le garde-fou est installé dans le dépôt et bloque réellement un commit de test.
- [ ] Le README explique en deux lignes comment l'installer et où mettre les termes privés.

## Hors périmètre

Le scan de tout l'historique avant de rendre le dépôt public (étape 5).
