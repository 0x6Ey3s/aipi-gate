#!/usr/bin/env bash
# Starts AiPi Gate automatically when the Raspberry Pi is switched on.
set -euo pipefail
cd "$(dirname "$0")/.."
folder="$(pwd)"

sudo tee /etc/systemd/system/aipigate.service >/dev/null <<UNIT
[Unit]
Description=AiPi Gate face access control
After=network-online.target
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$folder
ExecStart="$folder/.venv/bin/python" -m aipigate run
Restart=always
RestartSec=5
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now aipigate
echo "Started. See the messages with: journalctl -u aipigate -f"
echo "Stop it before enroll or doctor with: sudo systemctl stop aipigate"
