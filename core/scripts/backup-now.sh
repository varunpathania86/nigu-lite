#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=core/scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

require_local_vps
RESTIC_IMAGE="${RESTIC_IMAGE:-restic/restic:0.20.0@sha256:c6d6b4616e3980854c0cbb929c8a063549d5b61ee5ba422c0a4d3c3724b6ca91}"
inner_exec exec nigu-core-mariadb-1 mariadb-dump \
  --user=root "--password=local-stage3-root-only" --all-databases \
  --single-transaction >"$CORE_ROOT/.cache/local/core-mariadb.sql"
trap 'inner_exec start nigu-core-lldap-1 nigu-core-wg-portal-1 nigu-core-beszel-1 >/dev/null && inner_exec start nigu-core-authelia-1 >/dev/null' EXIT
inner_exec stop nigu-core-authelia-1 nigu-core-lldap-1 nigu-core-wg-portal-1 nigu-core-beszel-1
docker exec -i "$LOCAL_CONTAINER" install -D -m 0600 /dev/stdin \
  /opt/nigu-core/backups/mariadb.sql <"$CORE_ROOT/.cache/local/core-mariadb.sql"
ensure_restic_repository
restic_run backup /backup
restic_run snapshots
