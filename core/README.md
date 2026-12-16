# core

> Shared platform services on every VPS. Owner: varunpathania86 · Status: active (Stage 3)

## Overview

```mermaid
flowchart LR
  CF[Cloudflare] --> EDGE["edge: Traefik"]
  EDGE --> APPS["erp / edu apps"]
  APPS --> DATA[("data: MariaDB")]
  STAFF["Platform staff"] -->|"WireGuard + Authelia"| ID["identity: LLDAP, Authelia, wg-portal"]
  ID --> OPS["ops: Beszel, Dozzle, DBX"]
  DATA --> BK["backups: restic"] --> S3[("S3 object store")]
  class STAFF user
  class CF,EDGE edge
  class APPS app
  class ID,OPS,BK core
  class DATA,S3 data
  classDef user fill:#eceff1,stroke:#455a64,color:#1a1a1a
  classDef edge fill:#ffe0b2,stroke:#e65100,color:#1a1a1a
  classDef app fill:#bbdefb,stroke:#1565c0,color:#1a1a1a
  classDef core fill:#e1bee7,stroke:#6a1b9a,color:#1a1a1a
  classDef data fill:#b2dfdb,stroke:#00695c,color:#1a1a1a
```

## Quick start

- `make local-up`
- `make local-deploy`
- `make local-status`
- `make access-check VPS=local`
- `make restore-test VPS=local`

## Structure

| Path | Purpose |
|---|---|
| `ansible/roles/platform/` | Host, edge, data, identity, staff tools and backup role |
| `scripts/` | Operational Make target implementations |

## Configuration

Selected by `core_services` in `deployments/<vps>.yml`. Images are pinned in `versions.yml`; runtime
values live in `group_vars`. Production secrets use Vault. Local values are synthetic.

## Operations

The Operations Container applies the same role over SSH. `make backup-now VPS=local`,
`make access-check VPS=local`, `make s3-check VPS=local` and `make restore-test VPS=local` exercise S3
operations without deploying an application.

## Tests

Unit tests render Compose, routes and data provisioning. Integration tests cover service health,
per-tenant MariaDB isolation, `VECTOR(512)`, access rules and backup → restore.

## Related

[Core platform LLD](../docs/lld/core-platform.md) · [Baseline ADR](../docs/adr/0001-platform-baseline.md) · master-plan.md §3, §4, §13
