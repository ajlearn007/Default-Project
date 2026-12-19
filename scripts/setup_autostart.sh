#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="$(command -v python3 || command -v python)"

install_systemd() {
  local service="$HOME/.config/systemd/user/jarvis-local.service"
  mkdir -p "$(dirname "$service")"
  cat > "$service" <<EOF
[Unit]
Description=JARVIS Local AI Assistant
After=network.target

[Service]
Type=simple
WorkingDirectory=$PROJECT_DIR
ExecStart=$PYTHON $PROJECT_DIR/jarvis_local/main.py
Restart=on-failure
RestartSec=5
Environment=OLLAMA_KEEP_ALIVE=-1

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
  systemctl --user enable --now jarvis-local.service
  echo "systemd user service installed. Status: systemctl --user status jarvis-local"
}

install_launchd() {
  local plist="$HOME/Library/LaunchAgents/com.jarvis.local.plist"
  cat > "$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.jarvis.local</string>
  <key>ProgramArguments</key>
  <array><string>$PYTHON</string><string>$PROJECT_DIR/jarvis_local/main.py</string></array>
  <key>WorkingDirectory</key><string>$PROJECT_DIR</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>EnvironmentVariables</key><dict><key>OLLAMA_KEEP_ALIVE</key><string>-1</string></dict>
  <key>StandardOutPath</key><string>$PROJECT_DIR/data/jarvis.log</string>
  <key>StandardErrorPath</key><string>$PROJECT_DIR/data/jarvis.err.log</string>
</dict></plist>
EOF
  launchctl unload "$plist" 2>/dev/null || true
  launchctl load "$plist"
  echo "launchd agent installed."
}

case "$(uname -s)" in
  Linux*) install_systemd ;;
  Darwin*) install_launchd ;;
  *) echo "Unsupported platform"; exit 1 ;;
esac
