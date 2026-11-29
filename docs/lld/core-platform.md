---
title: Core platform
status: approved
owner: varunpathania86
reviewers: [varunpathania86]
created: 2026-11-23
updated: 2026-11-23
related-adrs: [0001]
issues: []
products: [core]
---

# Core platform — Low-Level Design

## 1. Summary

Stage 3 adds the shared platform behind future ERP and education products. Ansible deploys the host
baseline, Traefik, MariaDB, staff identity, WireGuard portal, operations tools and encrypted backups to
the existing local VPS simulator over SSH. S3 proves service health, database isolation, vector support,
the staff access matrix and backup restoration without deploying an application.

## 2. Scope

- In scope: host settings, Traefik file routes, MariaDB 11.8, LLDAP, Authelia, wg-portal, Beszel,
  Dozzle, DBGate as the S3 DBX workbench implementation, restic/rclone operations and local tests.
- Out of scope: Gibbon, ERPNext, production Cloudflare writes, public VPS deployment, tenant migrations
  and tenant AI retrieval.

## 3. Requirements

| ID | Requirement | Type | Verified by |
|---|---|---|---|
| R1 | Same SSH/Ansible path deploys one deterministic core Compose project | functional | integration |
| R2 | MariaDB provides one user/database per selected tenant and VECTOR(512) support | functional | SQL integration |
| R3 | Staff routes enforce the §13.1 group and VPN gates | security | route unit + access tests |
| R4 | No database or staff service publishes a host port | security | render tests |
| R5 | Restic can back up core state to Garage and restore it | data lifecycle | restore drill |
| R6 | Every selected image is versioned and digest-pinned | supply chain | unit + Trivy |

## 4. Existing solution

S2 provides a simulator, a local Traefik route and Garage. It has no shared data, identity or staff
operations services.

```mermaid
flowchart LR
  W["Operations Container"] -->|"SSH"| V["VPS simulator"]
  V --> T["Traefik test route"]
  V --> G[("Garage")]
  class W,V,T tool
  class G data
  classDef data fill:#b2dfdb,stroke:#00695c,color:#1a1a1a
  classDef tool fill:#fff9c4,stroke:#f9a825,color:#1a1a1a
```

## 5. Proposed design

### 5.1 Overview

```mermaid
flowchart LR
  O["Operations Container"] -->|"SSH + Ansible"| V["VPS"]
  V --> E["[+] Traefik staff routes"]
  E --> I["[+] LLDAP + Authelia"]
  E --> M["[+] Beszel + Dozzle + DBGate"]
  V --> D[("[+] MariaDB 11.8")]
  V --> B["[+] restic backup"]
  B --> G[("Garage S3")]
  class O tool
  class V,E core
  class I,M,B core
  class D,G data
  style E stroke:#2e7d32,stroke-width:2.5px,stroke-dasharray:5 3
  style I stroke:#2e7d32,stroke-width:2.5px,stroke-dasharray:5 3
  style M stroke:#2e7d32,stroke-width:2.5px,stroke-dasharray:5 3
  style D stroke:#2e7d32,stroke-width:2.5px,stroke-dasharray:5 3
  style B stroke:#2e7d32,stroke-width:2.5px,stroke-dasharray:5 3
  classDef core fill:#e1bee7,stroke:#6a1b9a,color:#1a1a1a
  classDef data fill:#b2dfdb,stroke:#00695c,color:#1a1a1a
  classDef tool fill:#fff9c4,stroke:#f9a825,color:#1a1a1a
```

### 5.2 Components and responsibilities

| Component | Change | Responsibility | Location |
|---|---|---|---|
| Core role | New | Render one digest-pinned Compose project | `core/ansible/roles/platform` |
| Host tasks | New | Generic packages and deterministic host settings | `core/ansible/roles/platform` |
| Identity | New | Staff directory, MFA, OIDC and WireGuard UI | core Compose |
| Data | New | MariaDB tenant databases and vectors | core Compose + init SQL |
| Operations | New | Beszel, Dozzle and protected DB workbench | core Compose |
| Backup | New | Restic S3 commands and restore verification | `core/scripts/` |

### 5.3 Flows

```mermaid
sequenceDiagram
  participant O as Operations Container
  participant V as VPS
  participant D as MariaDB
  participant A as Authelia
  participant G as Garage
  O->>V: Render and apply core role
  V->>D: Provision tenant databases and users
  V->>A: Validate staff identity routes
  V->>G: Restic backup and restore smoke test
  V-->>O: Healthy services and assertions
```

### 5.4 Data and configuration

All role values live in `group_vars`. Production secrets are Vault values; local integration uses
explicit synthetic values documented as test-only. MariaDB uses an init template to grant each
synthetic tenant exactly one database. Identity services own separate SQLite volumes. Restic targets
only the local Garage S3 contract.

### 5.5 Interfaces

- `make local-deploy`
- `make db-shell VPS= DB=`
- `make s3-ls VPS=`
- `make s3-check VPS=`
- `make backup-now VPS=`
- `make restore-test`
- `make access-check VPS=`

## 6. Decisions

| # | Decision | Alternatives | Reason | PR |
|---|---|---|---|---|
| C1 | One core Compose project on internal `edge` and `data` networks | One project per role | Keeps service dependency and lifecycle deterministic | S3 |
| C2 | DBGate as the local DBX Web-compatible implementation | CloudBeaver, direct SQL only | Pinned browser workbench with no host port; access chain is product-independent | S3 |
| C3 | MariaDB init SQL provisions test tenant DBs | runtime `mysql_query` calls | Deterministic fresh-volume setup and no shell in roles | S3 |
| C4 | Restic operations run as ephemeral containers | persistent backup daemon | No idle service or duplicate healthcheck contract | S3 |

## 7. Security, isolation and privacy

Only Traefik publishes 443. MariaDB, identity and staff services stay on internal networks. Staff
routes have default-deny Authelia rules; DBX and Dozzle use the VPN-only middleware chain. Tenant
routes remain independent and never receive Authelia. No production or personal data is used in S3.

## 8. Resources and performance

The local limits are intentionally small: MariaDB 1.5 GB, identity 256 MB, observability 256 MB and
DBGate 256 MB. Stage 3 adds a service-resource inventory and health checks; S4 performs benchmark
comparisons when application runtime is added.

## 9. Test plan

| Level | Cases | Location |
|---|---|---|
| Unit | digest pins, exposed ports, middleware order, DB SQL, backup commands | `tests/unit/core/` |
| Integration | service health, database isolation, VECTOR(512), routes, backup/restore | `tests/integration/core/` |
| Benchmark | N/A for S3; resource observation only | N/A |

## 10. Rollout, upgrade and rollback

Apply the role to the local manifest first. Production use remains blocked until S6. Rollback stops the
`nigu-core` project and restores the previous lock/backup; no S3 production data exists.

## 11. Observability and operations

Beszel reports host/container health. Dozzle reads local container logs through a read-only Docker
socket. `local-status` checks every required core service. Backup and restore commands fail explicitly.

## 12. Risks and open points

| Risk / question | Impact | Mitigation / owner |
|---|---|---|
| DBGate trusted-header contract is not DBX-identical | product protection integration | Traefik remains the enforcement boundary; confirm adapter in S3 |
| wg-portal needs a real WireGuard kernel path | local VPN fidelity gap | render/configure locally; full peer path verified in VM/S6 |
| MariaDB compatibility with future ERP/Gibbon | migration risk | S3 SQL/vector smoke tests before pin approval |
| Current upstream images contain fixed HIGH/CRITICAL advisories | blocks S6 production approval | Track patched releases; do not ignore findings; production requires a clean rescan |

## 13. Implementation plan

| Step | PR | Status |
|---|---|---|
| 1 | Stage 3 LLD and core role | implemented |
| 2 | Operations targets and tests | implemented |
| 3 | Documentation and exit validation | implemented |

## 14. Changelog

| Date | PR | Change to this design |
|---|---|---|
| 2026-11-23 | S3 | Added shared core platform, identity, data, staff tools and backups |
