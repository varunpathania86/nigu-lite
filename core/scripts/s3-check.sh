#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=core/scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

require_local_vps
RESTIC_IMAGE="${RESTIC_IMAGE:-restic/restic:0.20.0@sha256:c6d6b4616e3980854c0cbb929c8a063549d5b61ee5ba422c0a4d3c3724b6ca91}"
ensure_restic_repository
restic_run check --read-data-subset=1/100
