# 0009 — Documents : référence sur le Mac perso, recopiés vers l'Air par Syncthing

- Statut : accepté
- Date : 2026-12-17

## Contexte

Les documents doivent rester accessibles à tout moment sur le Mac perso (et depuis l'iPhone). Sur le Mac perso, les dossiers Documents et Bureau sont synchronisés avec iCloud, avec « Optimiser le stockage » activé : macOS peut remplacer un fichier par un simple raccourci.

## Décision

- **La référence est un dossier dédié sur le Mac perso : `Documents/Jarvis/`**, dans iCloud Drive. Ses sous-dossiers sont les dossiers thématiques (Administratif, Voiture, Logement…).
- Ce dossier est réglé sur **« Conserver téléchargé »** (clic droit dans le Finder), pour que ses fichiers soient toujours réellement présents sur le disque.
- **Syncthing** recopie ce seul dossier vers **`~/JarvisDocs`** sur l'Air, directement d'un Mac à l'autre :
  - Mac perso en « envoi seul », Air en « réception seule » : l'Air ne peut jamais modifier les originaux ;
  - relais et découverte par Internet désactivés, pour rester 100 % local ;
  - ajouts, renommages et suppressions suivent ; la copie reprend toute seule quand les deux Macs se retrouvent.
- **Pas de sauvegarde sur l'Air** : les originaux sont sur le Mac perso et dans iCloud, l'index se reconstruit, et perdre l'historique des conversations n'est pas grave.

## Conséquences

- Syncthing devient un service de plus sur les deux Macs.
- Une suppression sur le Mac perso est recopiée sur l'Air : l'Air n'est pas une sauvegarde.
- L'envoi de fichiers par l'interface web viendra plus tard (amélioration).

## Options écartées

- **L'Air comme copie de référence, alimentée par le partage de fichiers (SMB)** : double travail, oublis, et les renommages et suppressions ne suivent pas.
- **Script rsync** : à maintenir soi-même, et une erreur de réglage de la suppression peut effacer la copie.
- **Dossier hors d'iCloud** : plus simple techniquement, mais plus d'accès depuis l'iPhone ni de sauvegarde iCloud.
