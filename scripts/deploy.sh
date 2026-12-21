#!/bin/sh
# Met à jour Jarvis sur l'Air depuis le Mac perso (ADR 0010) :
# envoi du code sur GitHub, puis, en SSH sur l'Air, git pull, uv sync,
# redémarrage de l'interface et de l'indexeur, et vérification que Jarvis répond.
#
#   sh scripts/deploy.sh
#
# Variables : JARVIS_SSH (défaut : jarvis.local), JARVIS_DIR (défaut : jarvis,
# relatif au dossier personnel sur l'Air), JARVIS_URL (défaut : http://jarvis.local:8000).
set -eu

SSH_HOST="${JARVIS_SSH:-jarvis.local}"
REMOTE_DIR="${JARVIS_DIR:-jarvis}"
URL="${JARVIS_URL:-http://jarvis.local:8000}"

echo "→ Envoi sur GitHub"
git push -q

echo "→ Mise à jour sur l'Air ($SSH_HOST)"
ssh "$SSH_HOST" "cd $REMOTE_DIR && git pull -q --ff-only && ~/.local/bin/uv sync -q --frozen && git log --oneline -1"

# Les services sont relancés par launchd (KeepAlive) dès qu'ils s'arrêtent :
# pas besoin de sudo, il suffit d'arrêter les processus.
echo "→ Redémarrage de l'interface et de l'indexeur"
ssh "$SSH_HOST" "pkill -f 'jarvis serve' || true; pkill -f 'jarvis index' || true"

echo "→ Vérification"
for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
    sleep 5
    # 200 sans mot de passe, 401 avec : dans les deux cas, le serveur répond.
    code=$(curl -s -o /dev/null -w "%{http_code}" "$URL/" || true)
    if [ "$code" = "200" ] || [ "$code" = "401" ]; then
        echo "Jarvis répond sur $URL"
        exit 0
    fi
done
echo "Jarvis ne répond pas sur $URL : voir ~/Library/Logs/Jarvis sur l'Air." >&2
exit 1
