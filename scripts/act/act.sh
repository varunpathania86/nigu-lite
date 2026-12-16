#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
EVENT="${EVENT:-pull_request}"
MODE="${MODE:-worktree}"
WORKFLOW="${1:-build.yml}"

chown_output() {
  local output="$1"
  [[ -d "$output" ]] || return 0
  docker run --rm \
    --volume "$output:/output" \
    ubuntu:24.04@sha256:9c7f200c07e3d4a03e7249d2c16bf66a51120fb876aa2242cf31451412543289 \
    chown -R "$(id -u):$(id -g)" /output
}

if [[ -d "$ROOT/report" ]]; then
  chown_output "$ROOT/report"
  find "$ROOT/report" -mindepth 1 -delete
fi

set +e
mise exec act@0.2.98 -- act "$EVENT" \
  --trust-project-actrc \
  --workflows "$ROOT/.github/workflows/$WORKFLOW" \
  --env "NIGU_LOCAL_MODE=$MODE" \
  --env "NIGU_LOCAL_BUILD=true" \
  --env "NIGU_REGISTRY_PORT=${NIGU_REGISTRY_PORT:-5050}"
STATUS=$?
set -e
chown_output "$ROOT/report"
chown_output "$ROOT/.cache/build-containers"
exit "$STATUS"
