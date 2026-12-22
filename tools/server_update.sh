#!/bin/bash -p
# Replaces FreeRouter's own code with /tmp/freerouter.tgz, rebuilds its image and restarts only that container.
# install_update.sh installs it on the server as /opt/freerouter/update, which one user may run without a password.
# So the package is not trusted: only the image's sources are taken. docker-compose.yml, providers/, .env and data/
# decide what root runs on the server, and stay as they are.
set -euo pipefail
umask 022
[ -n "${UPDATE_TEST:-}" ] && [ "$EUID" != 0 ] || { PATH=/usr/sbin:/usr/bin:/sbin:/bin; ROOT=/DATA/Apps/ModelEngines/FreeRouter PACKAGE=/tmp/freerouter.tgz; }
sources=(src frontend Dockerfile .dockerignore pyproject.toml uv.lock)

fail() { echo "$1"; exit 1; }
[ -n "${SUDO_UID:-}" ] || fail "Run this with sudo."
cd "$ROOT"
exec 9< "$ROOT"
flock -n 9 || fail "Another update is running."
[ -f "$PACKAGE" ] && [ ! -L "$PACKAGE" ] && [ "$(stat -c %u "$PACKAGE")" = "$SUDO_UID" ] || fail "$PACKAGE is missing or not yours."

stage=$(mktemp -d "$ROOT/.update-XXXXXX")
swapped=
finish() {
  local code=$?
  trap - EXIT
  trap '' INT TERM HUP PIPE
  set +e
  if [ -n "$swapped" ]; then
    for name in "${sources[@]}"; do
      [ -e "$stage/old/$name" ] && rm -rf "${ROOT:?}/$name" && mv "$stage/old/$name" "$ROOT/$name"
    done
    echo "The update failed. The old source is back, and the old container was kept if it had not been replaced yet."
  fi
  rm -rf "${stage:?}"
  exit $code
}
trap finish EXIT
trap 'exit 130' INT TERM HUP

mkdir "$stage/new" "$stage/old" "$stage/docker"
# Read with the caller's own rights, so this cannot be used to open a file that only root may read.
sudo -u "#$SUDO_UID" head -c 50000000 "$PACKAGE" > "$stage/package.tgz"
tar -xzf "$stage/package.tgz" --no-same-owner --no-same-permissions -C "$stage/new"
[ -z "$(find "$stage/new" ! -type f ! -type d -print -quit)" ] || fail "The package holds something other than files and folders."
for name in "${sources[@]}"; do [ -e "$stage/new/$name" ] || fail "The package has no $name."; done
differs=
while IFS= read -r -d '' file; do  # ZimaOS has no diff
  cmp -s "$stage/new/$file" "$file" || differs=yes
done < <(cd "$stage/new" && find docker-compose.yml providers -type f -print0)
if [ -n "$differs" ]; then
  echo "Note: docker-compose.yml or providers/ differ from the server's. They were NOT updated; use run.bat option 1 for them."
fi

swapped=yes
for name in "${sources[@]}"; do
  [ ! -e "$name" ] || mv "$name" "$stage/old/$name"
  mv "$stage/new/$name" "$name"
done
export DOCKER_CONFIG="$stage/docker"  # /root is read-only on ZimaOS
docker compose --progress plain build freerouter > "$stage/log" 2>&1 || { tail -n 30 "$stage/log"; exit 1; }
docker compose up -d --no-build --no-deps freerouter 2>&1 | tail -n 3
swapped=

for _ in $(seq "${TRIES:-30}"); do
  if curl -fs -o /dev/null -m 5 "http://127.0.0.1:$(docker compose port freerouter 29659 | sed 's/.*://')/health"; then
    echo "Updated. FreeRouter is up."
    exit 0
  fi
  sleep 2
done
fail "Updated, but FreeRouter does not answer yet. Look at: sudo docker logs freerouter"
