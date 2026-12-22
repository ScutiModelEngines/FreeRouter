#!/bin/bash
# Moves the separate provider stacks into FreeRouter. Run on the server as root, after backup_old_stacks.sh:
#   sudo bash migrate_old_stacks.sh <freerouter.tgz>   move, and go back by itself if starting fails
#   sudo bash migrate_old_stacks.sh back               stop FreeRouter and start the old stacks again
# Old folders and Docker volumes are copied, never changed or deleted. Prints no file content.
set -euo pipefail

apps=${APPS:-/DATA/Apps/ModelEngines}
backups=${BACKUPS:-"/media/HDD320-1/Backups /DATA/Backups"}
new=$apps/FreeRouter
stamp=$(date +%Y%m%d-%H%M%S)
stacks=(OmniRouteService:omniroute FreeLLMApiService:freellmapi FreeClaudeCodeService:freeclaudecode
        9RouterService:ninerouter OpenCodeService:opencode)
phase=check

fail() { echo "$1"; exit 1; }
[ "$(id -u)" = 0 ] || fail "Run this with sudo."
docker info >/dev/null 2>&1 || fail "Docker does not answer."
# ZimaOS has a read-only /root, and the image builder must write its settings somewhere.
if ! mkdir -p "$HOME/.docker" 2>/dev/null; then
  export DOCKER_CONFIG=/tmp/docker-config-root
  mkdir -p -m 700 "$DOCKER_CONFIG"
  [ -O "$DOCKER_CONFIG" ] && [ ! -L "$DOCKER_CONFIG" ] || fail "$DOCKER_CONFIG belongs to someone else. Nothing was done."
fi
docker compose version >/dev/null 2>&1 || fail "docker compose is not available as root."

running() { [ "$(docker inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = true ]; }

start_old() {
  local pair failed=0
  for pair in "${stacks[@]}"; do
    echo "  starting ${pair%%:*}"
    (cd "$apps/${pair%%:*}" && docker compose $vpn up -d --no-build 2>&1 | tail -n 3) || failed=1
  done
  [ $failed = 0 ] || echo "  Some old stacks did not start; see the lines above."
}

go_back() {
  echo "Going back to the old stacks..."
  (cd "$new" && docker compose --profile vpn down 2>&1 | tail -n 3) || true
  start_old
}

leave() {
  local code=$?
  trap - EXIT
  trap '' INT TERM HUP PIPE
  set +e  # a lost connection makes every echo fail; the old stacks must start anyway
  if [ $phase = moving ]; then
    echo "Something failed."
    go_back
    echo "The old data was not touched. FreeRouter's files stay in $new for a new try."
  elif [ $phase = preparing ]; then
    echo "Preparing failed. The old stacks were not stopped or changed."
  fi
  exit $code
}
trap leave EXIT
trap 'exit 130' INT TERM HUP

vpn=
running opencode-vpn && vpn="--profile vpn"

if [ "${1:-}" = back ]; then
  echo "This stops FreeRouter and starts the old stacks. What providers saved since the move stays in $new only."
  read -r -p 'Type "yes" to go back: ' answer
  [ "$answer" = yes ] || fail "Nothing was done."
  go_back
  exit 0
fi

# ---- checks; nothing changes before "yes" ----
package=${1:-}
[ -f "$package" ] || fail "Give the FreeRouter package: migrate_old_stacks.sh <freerouter.tgz>"
version=$(docker compose version --short | tr -d v)
[ "$(printf '%s\n' 2.24.0 "$version" | sort -V | head -n 1)" = 2.24.0 ] || fail "Docker Compose $version is too old; 2.24 is needed."
running freerouter && fail "FreeRouter already runs here. Nothing was done."
for pair in "${stacks[@]}"; do
  [ -d "$apps/${pair%%:*}/data" ] || fail "Missing: $apps/${pair%%:*}/data. Nothing was done."
done
grep -qE '^ENCRYPTION_KEY=.+' "$apps/FreeLLMApiService/.env" || fail "FreeLLMApiService/.env has no ENCRYPTION_KEY. Nothing was done."
grep -qE '^INITIAL_PASSWORD=.+' "$apps/9RouterService/.env" || fail "9RouterService/.env has no INITIAL_PASSWORD. Nothing was done."

backup=$(ls -d $(printf '%s/freerouter-* ' $backups) 2>/dev/null | awk -F/ '{print $NF, $0}' | sort | tail -n 1 | cut -d' ' -f2-) || true
[ -n "$backup" ] && [ -f "$backup/SHA256SUMS" ] || fail "No finished backup found. Run backup_old_stacks.sh first."
(cd "$backup" && sha256sum -c --quiet SHA256SUMS) || fail "The backup $backup is damaged. Nothing was done."

need=0
for pair in "${stacks[@]}"; do need=$((need + $(du -sk "$apps/${pair%%:*}/data" | cut -f1))); done
free=$(df -Pk "$apps" | awk 'NR==2 {print $4}')
[ "$free" -gt "$((need + 5242880))" ] || fail "Needs $((need / 1024)) MB plus 5 GB for images; only $((free / 1024)) MB are free."

echo "Backup:  $backup (checked)"
echo "Moves:   five provider stacks, $((need / 1024)) MB, into $new"
echo "VPN:     $([ -n "$vpn" ] && echo "runs now, will be started" || echo "off")"
echo "First the images are built while the old stacks keep running. Then every provider is down until FreeRouter's stack is up."
read -r -p 'Type "yes" to start: ' answer
[ "$answer" = yes ] || fail "Nothing was done."

# ---- files, settings, images; the old stacks still run ----
phase=preparing
mkdir -p "$new"
(umask 022; tar -xzf "$package" --no-same-owner --no-same-permissions -C "$new")
for pair in "${stacks[@]}"; do
  old=$apps/${pair%%:*} to=$new/providers/${pair##*:}
  [ -d "$to" ] || fail "The package has no providers/${pair##*:}."
  [ -f "$old/.env" ] || continue
  # An old frame setting would stop FreeRouter from showing the dashboard.
  (umask 077; sed '/^[[:space:]]*SERVICE_FRAME_ANCESTORS=/d' "$old/.env" > "$to/.env")
done
cd "$new"
docker compose --profile vpn config --quiet
echo "Building images; this can take several minutes..."
docker compose $vpn build

# ---- the move ----
phase=moving
for pair in "${stacks[@]}"; do
  echo "Stopping ${pair%%:*}"
  (cd "$apps/${pair%%:*}" && docker compose --profile vpn down 2>&1 | tail -n 1)  # without -v: volumes stay
done
for pair in "${stacks[@]}"; do
  from=$apps/${pair%%:*}/data to=$new/providers/${pair##*:}/data
  [ ! -e "$to" ] || mv "$to" "$to.before-$stamp"  # left by an earlier try
  cp -a "$from" "$to"
  [ "$(cd "$from" && find . ! -type s | wc -l)" = "$(cd "$to" && find . ! -type s | wc -l)" ] || fail "The copy of $from is not complete."
  echo "Copied ${pair##*:}"
done

echo "Creating the stack"
docker compose $vpn up --no-start 2>&1 | tail -n 3
place() { docker volume inspect -f '{{.Mountpoint}}' "$1"; }
target= source=
for volume in $(docker volume ls -q --filter label=com.docker.compose.volume=warp-state); do
  if [ "$(docker volume inspect -f '{{index .Labels "com.docker.compose.project"}}' "$volume")" = freerouter ]; then
    target=$volume
  else
    source="$source $volume"
  fi
done
if [ -n "$target" ] && [ "$(echo $source | wc -w)" = 1 ]; then
  cp -a "$(place $source)/." "$(place "$target")/"
  echo "Copied the WARP registration"
else
  echo "Note: the old WARP registration was not found or not clear. Register again on OpenCode's VPN page."
fi
docker compose $vpn up -d 2>&1 | tail -n 3
phase=started

# ---- health ----
echo "Waiting for the services (up to 3 minutes)..."
left="FreeRouter:29659 OmniRoute:29651 FreeLLMAPI:29652 OpenCode:29655 FreeClaudeCode:29657 9Router:29658"
for _ in $(seq "${TRIES:-36}"); do
  waiting=
  for item in $left; do
    if curl -fs -o /dev/null -m 5 "http://127.0.0.1:${item##*:}/health"; then echo "  ${item%%:*} is up"; else waiting="$waiting $item"; fi
  done
  left=$waiting
  [ -n "$left" ] || break
  sleep "${PAUSE:-5}"
done
echo
if [ -n "$left" ]; then
  echo "Moved, but not healthy yet:$left"
  echo "Look at: cd $new && docker compose ps -a"
else
  echo "Moved. Every service is healthy."
fi
echo "Setup code, only while no admin password is set: docker logs freerouter"
echo "To go back: sudo bash $0 back"
