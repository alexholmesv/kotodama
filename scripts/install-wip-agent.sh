#!/usr/bin/env bash
# install-wip-agent.sh <mac2021|mac2025> — run ONCE per Mac, in your own terminal.
# Writes the machine marker (~/.kotodama-machine) and installs a launchd job that runs
# scripts/wip-save.sh every 5 minutes. Re-running is safe. Uninstall:
#   launchctl bootout gui/$(id -u)/com.kotodama.wip && rm ~/Library/LaunchAgents/com.kotodama.wip.plist
set -euo pipefail

M="${1:-}"
case "$M" in mac2021|mac2025) ;; *) echo "Usage: bash scripts/install-wip-agent.sh mac2021|mac2025"; exit 1 ;; esac

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="com.kotodama.wip"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/kotodama-wip.log"

echo "$M" > "$HOME/.kotodama-machine"
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$ROOT/scripts/wip-save.sh</string></array>
  <key>StartInterval</key><integer>300</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardErrorPath</key><string>$LOG</string>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin</string></dict>
</dict></plist>
EOF

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"

echo "Installed. This Mac is '$M'; WIP saves go to wip/$M every 5 minutes."
echo "Log: $LOG"
echo "If the log says 'push failed', load your key once: ssh-add --apple-use-keychain ~/.ssh/<your key>"
