# Glossaire de Jarvis

Le vocabulaire du projet. Le texte (docs, tickets, interface) utilise le **terme** ; le code utilise le **nom dans le code**. Les synonymes de la colonne « À éviter » ne sont pas utilisés.

## Documents

| Terme | Définition | Nom dans le code | À éviter |
|---|---|---|---|
| **Document** | Un fichier lu par Jarvis : PDF, PPTX, JPG, PNG ou HEIC. | `document` | fichier source, doc |
| **Dossier des documents** | Le dossier racine que Jarvis indexe : `~/JarvisDocs` sur l'Air, `Documents/Jarvis/` sur le Mac perso. | `docs_dir` | dossier surveillé, corpus |
| **Dossier thématique** | Un sous-dossier du dossier des documents (Administratif, Voiture…). Il sert de filtre. Un dossier thématique inclut ses sous-dossiers. | `folder` | catégorie, collection, tag |
| **Page** | L'unité citée : une page d'un PDF, une diapo d'un PPTX, ou la page 1 d'une image. Numérotée à partir de 1. | `page` | slide (dans le texte) |
| **Empreinte** | Le résumé du contenu d'un document (SHA-256). Deux documents de même empreinte ont le même contenu. | `content_hash` | checksum, hash (dans le texte) |
| **Corpus de démo** | Les documents publics sous Licence Ouverte, rangés dans `demo/`, seuls documents autorisés dans le dépôt. | `demo` | jeu de données |

## Indexation

| Terme | Définition | Nom dans le code | À éviter |
|---|---|---|---|
| **Élément** | Un morceau reconnu par Docling dans une page : titre, paragraphe, tableau. | `element` | bloc, item |
| **Passage** | Un groupe d'éléments consécutifs d'**une seule page**, d'environ 300 à 400 tokens. C'est ce qu'on cherche et ce qu'on cite. | `chunk` | chunk (dans le texte), extrait, segment, morceau |
| **Contexte du passage** | La ligne placée en tête d'un passage : « Dossier > Fichier > Section ». | `chunk_header` | préfixe, titre |
| **Index** | L'ensemble des passages stockés dans LanceDB, avec leurs vecteurs et leur index plein texte. | `index` | base vectorielle (dans le texte) |
| **Indexeur** | Le programme séparé qui lit les documents, les découpe en passages et remplit l'index. | `indexer` | worker, ingesteur |
| **Registre des documents** | La table SQLite qui liste chaque document : chemin, empreinte, état. | `document_registry` | catalogue |
| **État d'indexation** | L'état d'un document dans le registre : `en attente`, `en cours`, `indexé`, `erreur`. | `IndexStatus` (`pending`, `processing`, `indexed`, `error`) | statut |

## Questions et réponses

| Terme | Définition | Nom dans le code | À éviter |
|---|---|---|---|
| **Conversation** | Une suite de questions et de réponses, enregistrée et listée dans l'interface. | `conversation` | session, fil |
| **Échange** | Une question de l'utilisateur et la réponse de Jarvis. Le modèle voit les 3 derniers échanges. | `turn` | message, tour |
| **Reformulation** | La question de suivi réécrite pour se suffire à elle-même, avant la recherche. | `standalone_question` | question condensée |
| **Recherche hybride** | La recherche par le sens et la recherche par mots-clés, lancées ensemble puis fusionnées. | `hybrid_search` | recherche mixte |
| **Seuil de pertinence** | Le score minimal qu'un passage doit atteindre pour être donné au modèle. | `relevance_threshold` | cutoff |
| **Citation** | Le marqueur [n] placé après un fait, qui renvoie au n-ième passage fourni. | `citation` | référence |
| **Source** | Un passage cité, affiché sous la réponse avec son dossier, son document et sa page. | `source` | référence |
| **Refus** | La réponse « je ne trouve pas », donnée quand aucun passage n'est pertinent ou qu'aucune citation n'est valide. | `refusal` | fallback, échec |
| **Documents proches** | Les 3 documents les plus proches de la question, affichés avec un refus. | `nearest_documents` | suggestions |

## Évaluation

| Terme | Définition | Nom dans le code | À éviter |
|---|---|---|---|
| **Question-test** | Une question avec sa réponse attendue (document, page, fait clé), ou marquée « sans réponse ». | `eval_case` | test (seul), benchmark |
| **Fait clé** | Le court texte qu'une bonne réponse doit contenir. | `expected_fact` | réponse attendue |

## Machines

| Terme | Définition | À éviter |
|---|---|---|
| **Mac perso** | Le MacBook Air M5 de développement ; il détient les originaux des documents. | Mac principal, poste de dev |
| **L'Air** | Le MacBook Air M1 qui fait tourner Jarvis en serveur. | serveur (seul), le M1 |
