# App Overview

`nautobot-dhcp-models` stores DHCP configuration (IPv4, IPv6, and IPv6 prefix delegation) as
first-class, bitemporal Nautobot models linked to core IPAM and DCIM objects. It is a
**vendor-neutral data-model layer**: the same subnet can be synced into it from more than one
DHCP backend at once, so you can diff the two and drive a migration from one to the other.

The app itself contains no sync logic. It is the shared SSoT *target*; the per-vendor adapters
(`nautobot-ssot-msdhcp`, `nautobot-ssot-kea`) are pluggable *sources*. The same store also runs
the loop in reverse and exports a stored config back out as a real Kea config file.

## What it is for

The motivating use case is a Microsoft AD DHCP to ISC Kea migration. A clean cutover is
mechanical, but the risk is invisibility: three weeks later something is subtly wrong and you
have no way to ask what the old server actually said, or when you last believed the new one
matched it. This app makes those questions answerable. It turns the migration delta into a
database query, gives you a one-click config export, and keeps a full audit trail along two
independent time axes.

## The navigation menu

Everything is reachable from the **DHCP** tab in the Nautobot sidebar, grouped by concern.

![The DHCP navigation menu](../images/dhcp-nav-menu.jpg)

| Group | Items |
|---|---|
| Servers | DHCP Servers, Redundancy Groups, Redundancy Members |
| Scopes | DHCP Scopes, Shared Networks, Pools, Exclusions |
| Reservations | Reservations |
| Prefix Delegation | PD Pools, Delegated Prefix Reservations |
| Options | Option Definitions, Options |
| Classification | Client Classes |
| Operational | Leases |

## The data model

Infrastructure/catalog models are edited in place; synced-fact models are bitemporal (each
carries valid-time and recording-time windows; see [Bitemporal Records](feature_bitemporal.md)).

| Model | Purpose | Bitemporal |
|---|---|---|
| `DHCPServer` | A DHCP server instance (vendor: microsoft / kea / isc-dhcpd / dnsmasq / other) | no |
| `DHCPRedundancyGroup` | A failover / HA relationship (MS Failover · Kea HA · ISC dhcpd failover) | no |
| `DHCPRedundancyGroupMember` | One server's role + endpoint within a redundancy group | no |
| `DHCPOptionDefinition` | Catalog of option codes, keyed by `(space, code)` | no |
| `DHCPSharedNetwork` | Kea shared-network / MS superscope grouping | yes |
| `DHCPScope` | Kea subnet4·subnet6 / MS scope — links to `ipam.Prefix` | yes |
| `DHCPPool` | Address range that hands out leases (raw start/end addresses) | yes |
| `DHCPExclusion` | Excluded range inside a scope | yes |
| `DHCPReservation` | Static host reservation — links to `ipam.IPAddress` | yes |
| `DHCPPrefixDelegationPool` | DHCPv6 prefix-delegation pool (Kea `pd-pools`) | yes |
| `DHCPDelegatedPrefixReservation` | A reserved delegated prefix for one DHCPv6 client (by DUID) | yes |
| `DHCPClientClass` | Kea client-class / MS policy | yes |
| `DHCPOption` | An option value applied at any of seven levels | yes |
| `DHCPLease` | Observed lease (audit, operational view, cutover pre-seed) | yes |

### How the models relate

```mermaid
graph TD
  PFX[ipam.Prefix]:::ext
  IP[ipam.IPAddress]:::ext
  SRV[DHCPServer] --> SCO[DHCPScope]
  SRV --> SN[DHCPSharedNetwork]
  SRV --> CC[DHCPClientClass]
  RG[DHCPRedundancyGroup] --> RGM[DHCPRedundancyGroupMember]
  RGM -. for .-> SRV
  SCO -. protected by .-> RG
  SCO -. serves .-> PFX
  SCO --> POOL[DHCPPool]
  SCO --> EXC[DHCPExclusion]
  SCO --> RES[DHCPReservation]
  SCO --> PDP[DHCPPrefixDelegationPool]
  SCO --> DPR[DHCPDelegatedPrefixReservation]
  SCO --> LEA[DHCPLease]
  RES -. reserves .-> IP
  OD[DHCPOptionDefinition] --> OPT[DHCPOption]
  OPT -. attaches to exactly one of .-> SRV
  OPT -.-> SCO
  OPT -.-> POOL
  OPT -.-> PDP
  OPT -.-> RES
  classDef ext fill:#1f3a5f,stroke:#4a90d9,color:#fff;
```

`DHCPOption` is a single table with seven nullable parent FKs and a database constraint that
exactly one is set, so an option value is queryable ("everywhere code 6 is set") and diffable
across vendors regardless of which level it lives at.

### Three design decisions worth knowing

**A scope is keyed by `(server, prefix)`, not by prefix alone.** This is what makes the app a
migration tool. The same subnet served by Microsoft and by Kea becomes two rows hanging off one
`ipam.Prefix`, so the migration delta is a diff of two rows in one store, computed by one code
path. See [Migration Workflow](migration_workflow.md).

**A `family` discriminator (4 or 6) is derived, never user-set.** A scope and reservation derive
it from their prefix/address; the child models inherit it from their scope; the prefix-delegation
models are IPv6-only. One schema therefore serves IPv4, IPv6, and prefix delegation without
restructuring. See [IPv6 & Prefix Delegation](ipv6_prefix_delegation.md).

**The portable settings are first-class columns; everything else rides an escape hatch.** Config
that has a meaning across vendors (lease times, DDNS posture, client-class associations, relay
selection, failover) is modeled as a typed, diffable field. Vendor-specific config that has no
cross-vendor analog (Kea hook libraries, lease-database backends, MS-only DNS knobs) is preserved
verbatim in a per-object `extra` passthrough so a sync stays lossless without polluting the diff.
Which is which, and what each vendor populates, is laid out in
[Cross-Vendor Coverage](feature_coverage.md).

## The SSoT ecosystem

```mermaid
flowchart LR
  MS[Microsoft AD DHCP] -->|nautobot-ssot-msdhcp| T
  KEA[ISC Kea config + leases] -->|nautobot-ssot-kea| T
  T[(nautobot-dhcp-models<br/>bitemporal store)]
  T -->|diff_servers| D[MS vs Kea delta]
  T -->|build_kea_config| OUT[kea-dhcp4.conf / kea-dhcp6.conf]
```

- **`nautobot-dhcp-models`** (this app) is the bitemporal store and the shared SSoT target. The
  target adapter lives in `nautobot_dhcp_models.ssot`, behind the `[ssot]` install extra; the
  core app never imports it.
- **`nautobot-ssot-msdhcp`** and **`nautobot-ssot-kea`** are per-vendor source adapters. Each is
  a parser plus an SSoT Job, and both write through the shared target. Adding a new vendor
  (ISC dhcpd, dnsmasq) is "write a parser," not "rebuild the pipeline."

## Where to go next

- [Getting Started](getting_started.md) — install, then a short tour of the UI.
- [Migration Workflow](migration_workflow.md) — sync two vendors in, diff them, watch for drift,
  and export the migrated Kea config out.
- [Cross-Vendor Coverage](feature_coverage.md) — which config dimensions are modeled as diffable
  fields, what each vendor populates, and what the escape hatch carries.
- [IPv6 & Prefix Delegation](ipv6_prefix_delegation.md) — the DHCPv6 and IA_PD models.
- [Bitemporal Records](feature_bitemporal.md) — the two-axis history and the `save()`/`amend()`
  mutation contract.
