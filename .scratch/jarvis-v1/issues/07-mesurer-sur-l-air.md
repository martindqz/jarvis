# 07 — Préparer l'Air et y lancer la mesure

Status: ready-for-human
Étape: 0
Blocked by: 05, 06

## Objectif

Obtenir les vrais chiffres du MacBook Air M1 et confirmer (ou corriger) les choix de modèles et de mémoire.

## À faire (par toi)

- Mettre l'Air à jour vers macOS 27.
- Installer Homebrew, uv et Ollama ; télécharger `qwen3.5:9b` et `qwen3-embedding:0.6b` (tags exacts de `config.example.toml`).
- Récupérer le dépôt (privé à ce stade) : `gh auth login` puis `gh repo clone`, ou copie depuis le Mac perso.
- Créer `config.toml` sur l'Air.
- Lancer `jarvis bench` avec quelques PDF publics, dont un scanné.
- Faire de même sur le Mac perso, pour comparer.

## Pas à pas sur l'Air

Dans le Terminal de l'Air, branché sur secteur :

1. Vérifier macOS : menu Pomme > Réglages Système > Général > Mise à jour (macOS 27 attendu).
2. Installer Homebrew (commande officielle sur https://brew.sh), puis suivre les deux lignes
   « Next steps » qu'il affiche à la fin.
3. Installer les outils et lancer Ollama :
   `brew install uv ollama gh` puis `brew services start ollama`.
4. Télécharger les modèles (environ 8 Go) :
   `ollama pull qwen3.5:9b && ollama pull qwen3-embedding:0.6b`.
5. Récupérer le dépôt privé : `gh auth login` (GitHub.com, HTTPS, navigateur), puis
   `mkdir -p ~/Developer && cd ~/Developer && gh repo clone martindqz/jarvis && cd jarvis`.
6. Installer Python et les dépendances : `uv sync`.
7. Créer la configuration : `cp config.example.toml config.toml` (rien à modifier pour la mesure).
8. Fabriquer les PDF de test, identiques à ceux du Mac perso :
   `uv run python scripts/make_bench_pdfs.py ~/pdf-bench`.
9. Lancer la mesure (5 à 10 minutes, ne pas utiliser l'Air pendant ce temps) :
   `uv run jarvis bench --pdf-dir ~/pdf-bench --output ~/mesure-air.md`.
10. Envoyer `~/mesure-air.md` au Mac perso (AirDrop), sans commiter depuis l'Air.

## Ensuite (avec Claude)

- Enregistrer les deux rapports dans `docs/mesures/`.
- Mettre à jour les ADR 0002 et 0008 : vitesses mesurées, décision sur l'indexation de nuit si le swap est trop important, changement de modèle si nécessaire.

## Critères d'acceptation

- [x] Les deux rapports sont commités.
- [x] Les ADR 0002 et 0008 citent les chiffres mesurés.
