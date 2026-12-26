#!/bin/bash
# Sets up the check and the automatic updates of the providers. Run on the server as root, once, and again after a
# change of provider_updates.py:
#   sudo bash install_provider_updates.sh <provider_updates.py>   install
#   sudo bash install_provider_updates.sh remove                  undo
set -euo pipefail
umask 022

fail() { echo "$1"; exit 1; }
[ "$(id -u)" = 0 ] || fail "Run this with sudo."
if [ "${1:-}" = remove ]; then
  systemctl disable --now freerouter-providers.path freerouter-providers-nightly.timer freerouter-providers.service 2>/dev/null || true
  rm -f /etc/systemd/system/freerouter-providers.service
  rm -f /etc/systemd/system/freerouter-providers.path
  rm -f /etc/systemd/system/freerouter-providers-nightly.service
  rm -f /etc/systemd/system/freerouter-providers-nightly.timer
  rm -f /opt/freerouter/provider_updates.py
  rm -f /DATA/Apps/ModelEngines/FreeRouter/data/updates/status.json
  systemctl daemon-reload
  echo "Removed. The providers stay on the versions they have."
  exit 0
fi
[ -f "${1:-}" ] || fail "Give the script to install: install_provider_updates.sh <provider_updates.py>"
[ -d /DATA/Apps/ModelEngines/FreeRouter/data/updates ] || fail "Update FreeRouter first: its data/updates folder is missing."

echo "This will:"
echo "  1. Install /opt/freerouter/provider_updates.py, owned by root, and start it with systemd."
echo "  2. Every night at 04:30: check FreeLLMAPI, OmniRoute and FreeClaudeCode, and install new versions of those that"
echo "     have automatic updates on in FreeRouter. It is on for all three until you turn it off."
echo "  3. Let FreeRouter's Connections page ask for a check or an update of these three, and nothing else."
echo "New versions come straight from the projects and run without a review."
read -r -p 'Type "yes" to install: ' answer
[ "$answer" = yes ] || fail "Nothing was done."

mkdir -p /opt/freerouter
install -o root -g root -m 755 "$1" /opt/freerouter/provider_updates.py
# Starts at boot too, to end an update that a restart cut off.
cat > /etc/systemd/system/freerouter-providers.service <<'UNIT'
[Unit]
Description=FreeRouter provider updates: requests
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I /opt/freerouter/provider_updates.py
[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/systemd/system/freerouter-providers.path <<'UNIT'
[Unit]
Description=FreeRouter asks for a provider check or update
[Path]
PathExists=/DATA/Apps/ModelEngines/FreeRouter/data/updates/request.json
[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/systemd/system/freerouter-providers-nightly.service <<'UNIT'
[Unit]
Description=FreeRouter provider updates: nightly
Requires=docker.service
After=docker.service
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I /opt/freerouter/provider_updates.py --nightly
UNIT
cat > /etc/systemd/system/freerouter-providers-nightly.timer <<'UNIT'
[Unit]
Description=FreeRouter provider updates every night
[Timer]
OnCalendar=*-*-* 04:30
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable freerouter-providers.service
systemctl enable --now freerouter-providers.path freerouter-providers-nightly.timer
echo "Checking the versions ..."
systemctl start freerouter-providers.service || fail "The first check failed. Look at: sudo journalctl -u freerouter-providers"
echo "Installed. The Connections page shows the versions."
