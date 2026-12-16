#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=core/scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

require_local_vps
[[ -n "${DB:-}" ]] || die "DB= is required"
inner_exec exec --interactive --tty nigu-core-mariadb-1 \
  mariadb --user=root "--password=${core_mariadb_root_password:-local-stage3-root-only}" "$DB"
