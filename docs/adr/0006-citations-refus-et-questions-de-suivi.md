# 0006 — Citations, « je ne trouve pas » et questions de suivi

- Statut : accepté
- Date : 2026-12-17

## Contexte

Jarvis répond uniquement à partir des documents, en citant le fichier et la page. S'il ne trouve pas, il doit le dire au lieu d'inventer. Il gère aussi les questions de suivi (« Et celle de la moto ? ») et adapte la longueur de ses réponses.

## Décision

**Trois protections contre les réponses inventées :**

1. **Avant le modèle** : si aucun passage ne dépasse un seuil de pertinence, Jarvis répond tout de suite « je ne trouve pas », sans appeler le modèle. Le seuil est réglé avec les questions-tests.
2. **Dans les consignes** : le modèle répond uniquement à partir des passages numérotés et met [n] après chaque fait. S'il ne trouve pas, il renvoie une réponse convenue à l'avance ; s'il ne trouve qu'une partie, il le dit.
3. **Après le modèle** : chaque [n] doit correspondre à un passage fourni. Une réponse sans citation valide est traitée comme un « je ne trouve pas ».

En cas de refus, Jarvis affiche les **3 documents les plus proches**.

**Questions de suivi** : à partir de la deuxième question d'une conversation, le modèle reformule d'abord la question pour qu'elle se suffise à elle-même, puis on cherche. La question reformulée s'affiche discrètement.

**Historique** : les conversations sont enregistrées (SQLite) et listées, avec un bouton « Nouvelle conversation ». Le modèle voit les **3 derniers échanges** (questions et réponses, sans les passages).

**Longueur** : adaptée automatiquement par les consignes (une ou deux phrases pour une question factuelle ; réponse structurée d'environ 250 mots au plus pour « explique », « résume », « compare », « liste »), avec une limite stricte d'environ **600 tokens**.

## Conséquences

- La reformulation ajoute un appel au modèle (environ 5 à 10 secondes estimées sur le M1) sur les questions de suivi.
- Le budget de 8 192 tokens se partage entre consignes, historique, 5 passages et réponse.
- Les trois protections et la reformulation se testent sans vrai modèle, avec un faux modèle.

## Réglage du seuil (2026-12-21)

Mesuré avec `jarvis eval` sur le corpus de démo (15 questions, rapport dans `docs/evaluations/`) :

- questions qui ont une réponse : meilleure similarité entre **0,64 et 0,84** ;
- question hors sujet : **0,22** ;
- questions proches des documents mais sans réponse (taxe d'habitation, pneus) : **0,58 et 0,70**. Le seuil les laisse passer ; ce sont les consignes et la vérification des citations qui les refusent.

**Décision : garder 0,45.** Le seuil sert surtout à écarter le hors sujet, ce qu'il fait déjà. Le monter n'apporterait rien de mesurable sur ce corpus et ferait courir le risque de refuser des réponses existantes sur de vrais documents plus brouillons. 15 questions ne suffisent pas à un réglage plus fin.

Autre décision : une réponse sans aucune citation valide reste un refus, même si elle semble utile (sécurité avant tout).

## Options écartées

- **Recoller les dernières questions** au lieu de reformuler : gratuit mais approximatif.
- **Bouton « court / détaillé »** : reporté après la v1.
