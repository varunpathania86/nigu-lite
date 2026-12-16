# Local environment

> Systemd + Docker VPS simulator for SSH and Ansible delivery. Owner: varunpathania86 · Status: active (Stage 3)

## Overview

```mermaid
flowchart LR
  W["Workspace + Make"] --> B["Build Container"]
  B --> I[("Pinned local images")]
  W --> V["Privileged VPS simulator"]
  W --> O["Operations Container"]
  O -->|"SSH + Ansible"| V
  V --> T["Traefik + staff routes"]
  V --> S[("Garage S3 API")]
  V --> C["MariaDB, identity and ops"]
  class W,B,I,O tool
  class V,T core
  class S data
  classDef core fill:#e1bee7,stroke:#6a1b9a,color:#1a1a1a
  classDef data fill:#b2dfdb,stroke:#00695c,color:#1a1a1a
  classDef tool fill:#fff9c4,stroke:#f9a825,color:#1a1a1a
```

## Quick start

- `make local-up`
- `make local-deploy`
- `make local-status`
- `make test-integration`
- `make access-check VPS=local`
- `make restore-test VPS=local`
- `make local-down`
- `make local-reset`

## Structure

| Path | Purpose |
|---|---|
| `Containerfile` | Ubuntu systemd, sshd and Docker simulator image |
| `operations/` | Ephemeral Operations Container with pinned Ansible |
| `ansible/` | Inventory, group variables, playbook and Jinja templates |
| `scripts/` | Lifecycle orchestration called only by Make |

## Configuration

`deployments/local.yml` selects synthetic test tenants. Local non-secret test credentials and image
pins live in `local/ansible/group_vars/local.yml`. SSH keys and state live under `.cache/local/` and
named Docker volumes; they are not committed.

## Operations

`make local-up` builds through the Build Container and starts one loopback-only simulator.
`make local-deploy` runs a disposable Operations Container over SSH on the simulator network. It
deploys the Stage 2 test edge plus MariaDB, LLDAP, Authelia, wg-portal, Beszel, Dozzle and DBGate.
`make local-down` retains data. `make local-reset` removes only `nigu-local-*` containers, network and
volumes. The route is `https://test-school-a.localhost:8443`.

## Tests

`make test-integration` verifies SSH, inner Docker, Traefik, Garage, MariaDB isolation/vector support
and the Stage 3 service health contract. `make access-check VPS=local` and
`make restore-test VPS=local` verify protected routes and restorable backups.

## Related

[S2 LLD](../docs/lld/local-environment.md) · [S3 LLD](../docs/lld/core-platform.md) · [Local delivery SDD](../docs/sdd/local-delivery.md) · master-plan.md §8
