#!/bin/bash
# Runs FreeClaudeCode and nginx in one container. When either stops, the container stops and Docker restarts both.
set -euo pipefail
envsubst '${SERVICE_FRAME_ANCESTORS}' < /etc/nginx/fcc.conf.template > /etc/nginx/conf.d/default.conf
trap 'kill $(jobs -p) 2>/dev/null; wait; exit 0' TERM INT
fcc-server &
nginx -g 'daemon off;' &
code=0
wait -n || code=$?
echo "A process ended (code $code); stopping the container."
kill $(jobs -p) 2>/dev/null || true
wait || true
exit 1
