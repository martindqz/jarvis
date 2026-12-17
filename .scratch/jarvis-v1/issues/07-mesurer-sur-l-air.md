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

## Ensuite (avec Claude)

- Enregistrer les deux rapports dans `docs/mesures/`.
- Mettre à jour les ADR 0002 et 0008 : vitesses mesurées, décision sur l'indexation de nuit si le swap est trop important, changement de modèle si nécessaire.

## Critères d'acceptation

- [ ] Les deux rapports sont commités.
- [ ] Les ADR 0002 et 0008 citent les chiffres mesurés.
