# Jarvis

Assistant documentaire RAG 100 % local, en français, qui répond uniquement à partir des documents de l'utilisateur en citant le document et la page. Spec : `.scratch/jarvis-v1/spec.md`. Décisions : `docs/adr/`. Vocabulaire : `GLOSSARY.md`.

## Règles du projet

- **Langue** : tout le texte est en français (docs, ADR, tickets, commentaires, docstrings, messages de commit, interface, consignes au modèle). Les noms de variables, fonctions et fichiers de code sont en anglais (voir la colonne « Nom dans le code » de `GLOSSARY.md`).
- **Confidentialité** : aucun document personnel, aucune donnée personnelle et aucune configuration locale (`config.toml`) n'entre dans le dépôt. Les exemples des tickets, des tests et de la doc viennent uniquement du corpus de démo (`demo/`) ou sont inventés. Ne jamais lire le dossier des documents de l'utilisateur sans qu'il le demande.
- **Pipeline fait main** : pas de LangChain ni de LlamaIndex (ADR 0001).
- **Tests** : ils tournent sans Ollama ni vrais documents, avec de faux modèles.
- **L'utilisateur débute en IA locale** : expliquer simplement les choix et leurs compromis.

## Agent skills

### Issue tracker

Issues live as local markdown files under `.scratch/<feature>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`), recorded as a `Status:` line in each issue file. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
