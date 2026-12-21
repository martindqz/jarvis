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

## Mise à jour (2026-12-21) : rsync à la place de Syncthing

Pour la mise en service de l'Air, Syncthing est remplacé par **rsync par SSH**, plus simple : rien à installer, SSH vers l'Air existe déjà pour le déploiement.

- La référence devient le dossier **`~/Jarvis`** du Mac perso, hors de Documents et d'iCloud Drive : macOS empêche les programmes en arrière-plan de lire Documents, Bureau et Téléchargements.
- **La copie se lance à la main** sur le Mac perso : `sh scripts/mac/sync-docs.sh`. Rien de Jarvis ne tourne en permanence sur le Mac perso.
- Pour une copie automatique, `scripts/mac/install-sync.sh` installe un LaunchAgent qui lance la copie dès que le dossier change, et toutes les 5 minutes au cas où l'Air était éteint. Il n'est pas installé.
- Le sens reste le même : Mac perso vers Air uniquement ; ajouts, modifications et suppressions suivent.
- Avec la copie automatique, macOS ne signale que les changements à la racine du dossier : un fichier ajouté dans un sous-dossier part au plus tard 5 minutes après.
- Syncthing reste possible plus tard, pour une copie instantanée.

