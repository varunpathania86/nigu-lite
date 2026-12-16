#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=core/scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

require_local_vps
routes="$(docker exec "$LOCAL_CONTAINER" cat /opt/nigu-local/traefik/core.yml)"
authelia="$(docker exec "$LOCAL_CONTAINER" cat /opt/nigu-core/authelia/configuration.yml)"
grep -Fq "[vpn-only, authelia, dbx-trusted-auth, secure-headers]" <<<"$routes" ||
  die "access route chain is missing"
for required in "default_policy: deny" "group:admin" "group:ops" "group:support"; do
  grep -q "$required" <<<"$authelia" || die "access rule missing: $required"
done
echo "Staff access route contract is healthy"
