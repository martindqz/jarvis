#!/bin/sh
# Installe les trois services de Jarvis sur l'Air (ADR 0010) : Ollama, l'interface
# web et l'indexeur. Ce sont des services système (LaunchDaemons) : ils démarrent
# sans ouvrir de session, juste après le déverrouillage de FileVault, et sont
# relancés s'ils plantent.
#
# À lancer sur l'Air, depuis le dossier du dépôt :
#   sudo sh scripts/air/install-services.sh
#
# Relancer le script remplace les services (après un changement de ce fichier).
set -eu

if [ "$(id -u)" -ne 0 ] || [ -z "${SUDO_USER:-}" ]; then
    echo "À lancer avec sudo : sudo sh scripts/air/install-services.sh" >&2
    exit 1
fi

USER_NAME="$SUDO_USER"
USER_HOME=$(dscl . -read "/Users/$USER_NAME" NFSHomeDirectory | awk '{print $2}')
REPO=$(cd "$(dirname "$0")/../.." && pwd)
UV="$USER_HOME/.local/bin/uv"
OLLAMA="/Applications/Ollama.app/Contents/Resources/ollama"
LOGS="$USER_HOME/Library/Logs/Jarvis"
INDEX_EVERY=300  # secondes entre deux passages de l'indexeur

for tool in "$UV" "$OLLAMA"; do
    [ -x "$tool" ] || { echo "Introuvable : $tool" >&2; exit 1; }
done
sudo -u "$USER_NAME" mkdir -p "$LOGS"

# write_service NOM PROGRAMME [ARGUMENTS…] : écrit et (re)lance un LaunchDaemon.
write_service() {
    label="local.jarvis.$1"
    shift
    plist="/Library/LaunchDaemons/$label.plist"
    args=""
    for arg in "$@"; do
        args="$args        <string>$arg</string>
"
    done
    launchctl bootout "system/$label" 2>/dev/null || true
    cat > "$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$label</string>
    <key>UserName</key>
    <string>$USER_NAME</string>
    <key>ProgramArguments</key>
    <array>
$args    </array>
    <key>WorkingDirectory</key>
    <string>$REPO</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>HOME</key>
        <string>$USER_HOME</string>
        <key>PATH</key>
        <string>$USER_HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
        <key>OLLAMA_HOST</key>
        <string>127.0.0.1:11434</string>
    </dict>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>ThrottleInterval</key>
    <integer>10</integer>
    <key>StandardOutPath</key>
    <string>$LOGS/$label.log</string>
    <key>StandardErrorPath</key>
    <string>$LOGS/$label.log</string>
</dict>
</plist>
EOF
    chmod 644 "$plist"
    launchctl bootstrap system "$plist"
    echo "Service lancé : $label"
}

write_service ollama "$OLLAMA" serve
write_service web "$UV" run --frozen jarvis serve
write_service index "$UV" run --frozen jarvis index --every "$INDEX_EVERY"

echo "Journaux : $LOGS"
