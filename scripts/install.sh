#!/usr/bin/env bash
# Installs AiPi Gate on Raspberry Pi OS 64-bit. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ "$(uname -m)" != "aarch64" ]; then
  echo "Raspberry Pi OS 64-bit is required (this system is $(uname -m))." >&2
  exit 1
fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  echo "Python 3.11 or newer is required. Install the current Raspberry Pi OS." >&2
  exit 1
fi

echo "== System packages"
sudo apt-get update
sudo apt-get install -y python3-venv python3-gpiozero python3-lgpio v4l-utils fswebcam

echo "== Python packages"
# --system-site-packages gives access to the GPIO libraries installed by apt.
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

echo "== AI models"
.venv/bin/python scripts/download_models.py

echo "== Permissions"
sudo usermod -aG video,gpio "$USER"

echo
echo "Installation finished. Restart once with: sudo reboot"
echo "Then: cd $(pwd) && source .venv/bin/activate && python -m aipigate setup"
