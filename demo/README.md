# Corpus de démo

Documents **entièrement fictifs** pour essayer et évaluer Jarvis sans données personnelles : personnes, adresses, numéros, entreprises et montants sont inventés. Ils sont fabriqués par [`scripts/make_demo_docs.py`](../scripts/make_demo_docs.py) et imitent des papiers qu'on garde chez soi, dans des formats variés.

| Document | Format | Ce qu'il montre |
|---|---|---|
| `Voiture/facture-garage-2025-03.pdf` | PDF texte | Tableau de facture, question par le sens (« la courroie a-t-elle été faite ? ») |
| `Voiture/contrat-assurance-auto.pdf` | PDF texte, 4 pages | Tableau de garanties, numéro de contrat exact, citation de la bonne page |
| `Voiture/avis-echeance-assurance-2026.jpg` | Photo penchée | OCR sur une photo |
| `Voiture/controle-technique-2024.pdf` | PDF scanné | OCR sur un scan |
| `Administratif/Impots/avis-impot-2025.pdf` | PDF texte, 3 pages | Sous-dossiers thématiques |
| `Administratif/Impots/taxe-fonciere-2025.pdf` | PDF scanné | OCR sur un scan |
| `Cours/assurance-auto-les-bases.pptx` | PowerPoint | Diapositives (une diapo = une page) |

Pourquoi pas de vrais documents publics ? Ceux qui s'y prêtaient (brochures de Bison Futé, manuels de constructeurs) interdisent la reproduction, et les supports de cours sous licence libre trouvés étaient trop volumineux.

## Essayer

```bash
uv run python scripts/make_demo_docs.py              # (re)fabrique les documents
JARVIS_CONFIG=demo/config.demo.toml uv run jarvis index
JARVIS_CONFIG=demo/config.demo.toml uv run jarvis serve
```

## Questions-tests

[`questions.toml`](questions.toml) liste des questions avec la page où se trouve la réponse, ou un refus attendu. Elles servent à mesurer la qualité de Jarvis.
