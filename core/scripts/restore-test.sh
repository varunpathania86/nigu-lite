#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=core/scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

require_local_vps
RESTIC_IMAGE="${RESTIC_IMAGE:-restic/restic:0.20.0@sha256:c6d6b4616e3980854c0cbb929c8a063549d5b61ee5ba422c0a4d3c3724b6ca91}"
bash "$CORE_ROOT/core/scripts/backup-now.sh"
inner_exec volume create nigu-core-restore-check >/dev/null
inner_exec run --rm \
  --network nigu-local_data \
  --env-file /opt/nigu-core/backups/restic.env \
  --volume /opt/nigu-core/authelia:/backup/authelia:ro \
  --volume nigu-core_lldap-data:/backup/lldap:ro \
  --volume nigu-core_wg-portal-data:/backup/wg-portal:ro \
  --volume nigu-core_beszel-data:/backup/beszel:ro \
  --volume nigu-core-restore-check:/restore \
  "$RESTIC_IMAGE" restore latest --target /restore
inner_exec volume rm nigu-core-restore-check
echo "Core backup repository is restorable"
