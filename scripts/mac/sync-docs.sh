#!/bin/sh
# Recopie le dossier des documents du Mac perso vers l'Air (ADR 0009) :
# fichiers nouveaux, modifiés et supprimés. L'Air ne renvoie jamais rien.
#
#   sh scripts/mac/sync-docs.sh
#
# Lancé automatiquement à chaque changement du dossier par le service installé
# avec scripts/mac/install-sync.sh.
#
# Variables : JARVIS_SOURCE (défaut : ~/Jarvis), JARVIS_SSH (défaut : jarvis.local),
# JARVIS_TARGET (défaut : JarvisDocs, dans le dossier personnel de l'Air).
set -eu

SOURCE="${JARVIS_SOURCE:-$HOME/Jarvis}"
SSH_HOST="${JARVIS_SSH:-jarvis.local}"
TARGET="${JARVIS_TARGET:-JarvisDocs}"

[ -d "$SOURCE" ] || { echo "Dossier introuvable : $SOURCE" >&2; exit 1; }

# Laisse le temps à une copie en cours dans le Finder de se terminer.
sleep 5

# -a : garde dates et dossiers ; --delete : une suppression ici est faite là-bas.
rsync -a --delete \
    --exclude ".DS_Store" --exclude "._*" --exclude "~\$*" --exclude ".*" \
    -e "ssh -o BatchMode=yes -o ConnectTimeout=10" \
    "$SOURCE/" "$SSH_HOST:$TARGET/"

echo "$(date '+%Y-%m-%d %H:%M:%S') Documents recopiés vers $SSH_HOST:$TARGET"
