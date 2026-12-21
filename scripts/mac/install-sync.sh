#!/bin/sh
# Sur le Mac perso : crée le dossier ~/Jarvis et un service (LaunchAgent) qui le
# recopie vers l'Air dès qu'il change, et toutes les 5 minutes au cas où l'Air
# était éteint (ADR 0009).
#
#   sh scripts/mac/install-sync.sh
#
# Le dossier est hors de Documents, Bureau et Téléchargements : macOS empêche les
# programmes en arrière-plan d'y lire sans autorisation.
set -eu

SOURCE="${JARVIS_SOURCE:-$HOME/Jarvis}"
REPO=$(cd "$(dirname "$0")/../.." && pwd)
LABEL="local.jarvis.sync"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOGS="$HOME/Library/Logs/Jarvis"

mkdir -p "$SOURCE" "$LOGS" "$HOME/Library/LaunchAgents"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$LABEL</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/sh</string>
        <string>$REPO/scripts/mac/sync-docs.sh</string>
    </array>
    <key>EnvironmentVariables</key>
    <dict>
        <key>JARVIS_SOURCE</key>
        <string>$SOURCE</string>
    </dict>
    <key>WatchPaths</key>
    <array>
        <string>$SOURCE</string>
    </array>
    <key>StartInterval</key>
    <integer>300</integer>
    <key>RunAtLoad</key>
    <true/>
    <key>StandardOutPath</key>
    <string>$LOGS/$LABEL.log</string>
    <key>StandardErrorPath</key>
    <string>$LOGS/$LABEL.log</string>
</dict>
</plist>
EOF

launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Dossier à remplir : $SOURCE"
echo "Journal : $LOGS/$LABEL.log"
