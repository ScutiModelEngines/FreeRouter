#!/bin/bash
# Lets one user update FreeRouter's code without a password. Run on the server as root, once:
#   sudo bash install_update.sh <server_update.sh>   install
#   sudo bash install_update.sh remove               undo
set -euo pipefail
umask 022
root=${ROOT:-/DATA/Apps/ModelEngines/FreeRouter}
home=${HOME_DIR:-/opt/freerouter}
rules=${RULES:-/etc/sudoers.d}
rule=$rules/freerouter-update

fail() { echo "$1"; exit 1; }
[ "$(id -u)" = 0 ] && [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != root ] || fail "Run this with sudo, as the user that updates FreeRouter."
if [ "${1:-}" = remove ]; then
  rm -f "$rule" "$home/update"
  echo "Removed. Updates ask for the password again."
  exit 0
fi
[ -f "${1:-}" ] || fail "Give the script to install: install_update.sh <server_update.sh>"
[[ $SUDO_USER =~ ^[a-z_][a-z0-9_-]*$ ]] || fail "Unexpected user name."

echo "This will:"
echo "  1. Install $home/update, owned by root."
echo "  2. Let $SUDO_USER run exactly that script with sudo, without a password. All other sudo commands still ask."
echo "  3. Take write access to $root away from other users (data/ and .env files are not touched)."
echo "Whoever gets into the account $SUDO_USER can then replace FreeRouter's code, and so reach the provider keys it holds."
read -r -p 'Type "yes" to install: ' answer
[ "$answer" = yes ] || fail "Nothing was done."

find "$root" \( -name data -o -name 'data.before-*' -o -name '.env' \) -prune -o ! -type l -perm /022 -exec chmod go-w {} +
mkdir -p "$home"
chown root:root "$home"
chmod 755 "$home"
install -o root -g root -m 755 "$1" "$home/update"
draft=$(mktemp)
trap 'rm -f "$draft"' EXIT
echo "$SUDO_USER ALL=(root) NOPASSWD: $home/update \"\"" > "$draft"
visudo -cqf "$draft" || fail "sudo refused the rule. Nothing is allowed without a password."
install -o root -g root -m 440 "$draft" "$rule"
if sudo -l -U "$SUDO_USER" | grep -q "NOPASSWD: $home/update"; then
  echo "Installed."
else
  rm -f "$rule"
  fail "sudo does not read $rules here. The rule was removed again."
fi
