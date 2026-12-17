#!/usr/bin/env bash
# Hit the API the way a user would. Usage: scripts/smoke-test.sh http://HOST:30080
set -euo pipefail

BASE_URL="${1:-http://localhost:8000}"

echo "health:  $(curl --fail --silent --show-error "${BASE_URL}/healthz")"
echo "ready:   $(curl --fail --silent --show-error "${BASE_URL}/readyz")"

echo "create:  $(curl --fail --silent --show-error -X POST "${BASE_URL}/api/items" \
  -H 'content-type: application/json' -d '{"name":"hello from the pipeline"}')"
echo "list:    $(curl --fail --silent --show-error "${BASE_URL}/api/items")"
