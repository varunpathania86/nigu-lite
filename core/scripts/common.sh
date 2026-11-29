#!/usr/bin/env bash
set -euo pipefail

CORE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=local/scripts/common.sh
source "$CORE_ROOT/local/scripts/common.sh"

require_local_vps() {
  [[ "${VPS:-}" == "local" ]] || die "VPS=local is required during Stage 3"
  ensure_docker
  container_running || die "local simulator is not running; run make local-up"
}

inner_exec() {
  docker exec "$LOCAL_CONTAINER" docker "$@"
}

restic_run() {
  inner_exec run --rm \
    --network nigu-local_data \
    --env-file /opt/nigu-core/backups/restic.env \
    --volume /opt/nigu-core/backups/mariadb.sql:/backup/mariadb.sql:ro \
    --volume /opt/nigu-core/authelia:/backup/authelia:ro \
    --volume nigu-core_lldap-data:/backup/lldap:ro \
    --volume nigu-core_wg-portal-data:/backup/wg-portal:ro \
    --volume nigu-core_beszel-data:/backup/beszel:ro \
    "$RESTIC_IMAGE" "$@"
}

ensure_restic_repository() {
  if restic_run snapshots >/dev/null 2>&1; then
    return
  fi
  echo "Initializing empty local restic repository"
  restic_run init
}
