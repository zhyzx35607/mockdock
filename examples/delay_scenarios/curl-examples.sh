#!/usr/bin/env bash
set -euo pipefail

base_url="${MOCKDOCK_URL:-http://127.0.0.1:8000}"

printf 'Default scenario (slow):\n'
curl --silent --show-error --write-out '\nElapsed: %{time_total}s\n' \
  "$base_url/api/report"

for scenario in instant slow very-slow; do
  printf '\nScenario: %s\n' "$scenario"
  curl --silent --show-error --get \
    --data-urlencode "__scenario=$scenario" \
    --write-out '\nElapsed: %{time_total}s\n' \
    "$base_url/api/report"
done
