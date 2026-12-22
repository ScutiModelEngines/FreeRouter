#!/bin/bash
# Backs up the separate provider stacks before they move into FreeRouter. Run on the server as root:
#   sudo bash backup_old_stacks.sh [folder with the old stacks] [folder for backups]
# Each stack is stopped, archived whole (.env, data and Docker volumes) and started again.
# Changes and deletes nothing in the old folders, and prints no file content.
set -euo pipefail
umask 077

apps=${1:-/DATA/Apps/ModelEngines}
target=${2:-/DATA/Backups}/freerouter-$(date +%Y%m%d-%H%M%S)
declare -A container=([OmniRouteService]=omniroute [FreeLLMApiService]=freellmapi [FreeClaudeCodeService]=freeclaudecode
                      [9RouterService]=ninerouter [OpenCodeService]=opencode-admin)
stacks=(OmniRouteService FreeLLMApiService FreeClaudeCodeService 9RouterService OpenCodeService)
project='{{index .Config.Labels "com.docker.compose.project"}}'
workdir='{{index .Config.Labels "com.docker.compose.project.working_dir"}}'
stopped=()

[ "$(id -u)" = 0 ] || { echo "Run this with sudo."; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker does not answer."; exit 1; }
for name in "${stacks[@]}"; do
  [ -d "$apps/$name" ] || { echo "Missing: $apps/$name. Nothing was done."; exit 1; }
done

# Containers of the stack in this folder. Empty when it is not created, or when the name belongs to another folder.
members() {
  local dir id name main=${container[$1]}
  dir=$(realpath "$apps/$1")
  [ "$(realpath -m "$(docker inspect -f "$workdir" "$main" 2>/dev/null)" 2>/dev/null)" = "$dir" ] || return 0
  name=$(docker inspect -f "$project" "$main")
  for id in $(docker ps -aq --filter "label=com.docker.compose.project=$name"); do
    [ "$(realpath -m "$(docker inspect -f "$workdir" "$id")")" = "$dir" ] && echo "$id"
  done
  return 0
}

volumes() {
  [ $# = 0 ] || docker inspect -f '{{range .Mounts}}{{if eq .Type "volume"}}{{println .Name}}{{end}}{{end}}' "$@" | sed '/^$/d' | sort -u
}

start_again() {
  local id
  [ ${#stopped[@]} = 0 ] && return
  # A container inside another one's network can only start after it.
  for id in "${stopped[@]}"; do
    [[ $(docker inspect -f '{{.HostConfig.NetworkMode}}' "$id") == container:* ]] || docker start "$id" >/dev/null || echo "  Did not start: $id"
  done
  for id in "${stopped[@]}"; do
    [[ $(docker inspect -f '{{.HostConfig.NetworkMode}}' "$id") != container:* ]] || docker start "$id" >/dev/null || echo "  Did not start: $id"
  done
  stopped=()
}
trap start_again EXIT
trap 'exit 130' INT TERM HUP

archive() {  # <file name> <parent folder> <folder in it>
  local file=$target/$1.tar.gz want got
  tar -czpf "$file" --numeric-owner -C "$2" "$3"
  want=$(cd "$2" && find "$3" ! -type s | wc -l)
  got=$(tar -tzf "$file" | wc -l)
  [ "$want" = "$got" ] || { echo "  $1: archive has $got entries, the folder has $want. Stopped."; exit 1; }
  echo "  $1: $got entries, $(du -h "$file" | cut -f1)"
}

echo "To back up into $target:"
need=0
for name in "${stacks[@]}"; do
  size=$(du -sk "$apps/$name" | cut -f1)
  need=$((need + size))
  ids=$(members "$name")
  echo "  $name: $((size / 1024)) MB, containers: $([ -n "$ids" ] && docker inspect -f '{{.Name}}' $ids | tr -d / | tr '\n' ' ' || echo none)"
  for volume in $(volumes $ids); do
    size=$(du -sk "$(docker volume inspect -f '{{.Mountpoint}}' "$volume")" | cut -f1)
    need=$((need + size))
    echo "    volume $volume: $((size / 1024)) MB"
  done
done
mkdir -p "$(dirname "$target")"
free=$(df -Pk "$(dirname "$target")" | awk 'NR==2 {print $4}')
echo "Needs at most $((need / 1024)) MB, free: $((free / 1024)) MB."
[ "$free" -gt "$((need + 1048576))" ] || { echo "Not enough free space. Nothing was done."; exit 1; }
echo "Each stack stops while it is copied, then starts again."
read -r -p 'Type "yes" to start: ' answer
[ "$answer" = yes ] || { echo "Nothing was done."; exit 1; }

mkdir "$target"
for name in "${stacks[@]}"; do
  echo "$name"
  ids=$(members "$name")
  [ -z "$ids" ] || docker inspect -f '{{.Name}} {{.Config.Image}} {{.Image}}' $ids >> "$target/images.txt"
  for id in $ids; do
    [ "$(docker inspect -f '{{.State.Running}}' "$id")" = true ] && stopped+=("$id")
  done
  [ ${#stopped[@]} = 0 ] || docker stop -t 40 "${stopped[@]}" >/dev/null
  archive "$name" "$apps" "$name"
  for volume in $(volumes $ids); do
    archive "volume-$volume" "$(dirname "$(docker volume inspect -f '{{.Mountpoint}}' "$volume")")" \
            "$(basename "$(docker volume inspect -f '{{.Mountpoint}}' "$volume")")"
  done
  start_again
done
(cd "$target" && sha256sum -- *.tar.gz > SHA256SUMS && sha256sum -c --quiet SHA256SUMS)

echo
echo "Backup complete and checked: $target"
echo "It holds provider keys, so only root can read it."
docker ps -a --format '{{.Names}}: {{.Status}}' | grep -E "^($(IFS='|'; echo "${container[*]}"))(_|:)" || true
