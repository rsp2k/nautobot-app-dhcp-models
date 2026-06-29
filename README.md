# Nautobot DHCP Models

A [Nautobot](https://nautobot.com/) app that stores **DHCP configuration** (IPv4, IPv6, and
IPv6 prefix delegation) as first-class, **bitemporal** models linked to Nautobot's core IPAM
and DCIM objects.

It is a vendor-neutral data-model layer. The same subnet can be synced into it from more than
one DHCP backend at once (Microsoft AD DHCP and ISC Kea today, with ISC dhcpd, dnsmasq, and
others as future SSoT adapter modules), so you can diff the two and drive a migration from one
to the other. This app contains **no sync logic of its own**: it is the shared SSoT *target*,
and the per-vendor adapters are pluggable *sources*. It can also run the loop in reverse and
**export** a stored config back out as a real Kea config file.

> The one-line version: it makes a Microsoft-to-Kea DHCP migration a *diff you can query* and
> an *export you can run*, with a full audit trail of what was true and when you believed it.

## Why bitemporal

Every synced fact carries two independent time axes (see
[Bitemporal Records](docs/user/feature_bitemporal.md)):

- **valid time** — when the fact was true on the wire (a scope's config, a lease's
  `[starts, expires]` window).
- **recording time** — when a sync run believed it.

That second axis means a re-sync never destroys the previous picture. You can ask "what did
this scope's config look like last Tuesday, before we cut it over to Kea?" and "who actually
held `10.0.0.50` at 03:14 last night?" Leases use the same machinery: a renewal of the same
client is an in-place update (the occupancy window just widens), while a new client taking the
address opens a fresh belief, so each address keeps a true occupancy timeline.

## Models

Infrastructure/catalog models are edited in place; synced-fact models are bitemporal.

| Model | Purpose | Bitemporal |
|---|---|---|
| `DHCPServer` | A DHCP server instance (vendor: microsoft / kea / isc-dhcpd / dnsmasq / other) | no |
| `DHCPOptionDefinition` | Catalog of option codes, keyed by `(space, code)` | no |
| `DHCPSharedNetwork` | Kea shared-network / MS superscope grouping | yes |
| `DHCPScope` | Kea subnet4·subnet6 / MS scope — links to `ipam.Prefix`, keyed by `(server, prefix)` | yes |
| `DHCPPool` | Address range that hands out leases (raw start/end addresses) | yes |
| `DHCPExclusion` | Excluded range inside a scope | yes |
| `DHCPReservation` | Static host reservation — links to `ipam.IPAddress` | yes |
| `DHCPPrefixDelegationPool` | DHCPv6 prefix-delegation pool (Kea `pd-pools`) | yes |
| `DHCPDelegatedPrefixReservation` | A reserved delegated prefix for one DHCPv6 client (by DUID) | yes |
| `DHCPClientClass` | Kea client-class / MS policy | yes |
| `DHCPOption` | An option value applied at any of seven levels | yes |
| `DHCPLease` | Observed lease (audit, operational view, cutover pre-seed) | yes |

A `family` discriminator (derived from the prefix/address, never user-set) lets one schema
serve IPv4, IPv6, and prefix delegation without restructuring.

## The SSoT ecosystem

```mermaid
flowchart LR
  MS[Microsoft AD DHCP] -->|nautobot-ssot-msdhcp| T
  KEA[ISC Kea config + leases] -->|nautobot-ssot-kea| T
  T[(nautobot-dhcp-models<br/>bitemporal store)]
  T -->|diff_servers| D[MS vs Kea delta]
  T -->|build_kea_config| OUT[kea-dhcp4.conf / kea-dhcp6.conf]
```

- **`nautobot-dhcp-models`** (this app) — the bitemporal store and the shared SSoT *target*
  (`nautobot_dhcp_models.ssot`, behind the `[ssot]` extra).
- **`nautobot-ssot-msdhcp`** / **`nautobot-ssot-kea`** — per-vendor *source* adapters. Each is
  a parser plus a Job; both write through the shared target.

See [Migration Workflow](docs/user/migration_workflow.md) for the end-to-end story and
[IPv6 & Prefix Delegation](docs/user/ipv6_prefix_delegation.md) for the DHCPv6 models.

## Installation

See [Install and Configure](docs/admin/install.md). Requires Nautobot 3.0+. The bitemporal
columns and constraints are PostgreSQL-only; on MySQL the bitemporal migration applies as a
no-op and the models work without the two time-range columns.

## Documentation

Full documentation builds with MkDocs (`invoke build-and-check-docs`) and is organized as:

- **User Guide** — [App Overview](docs/user/app_overview.md),
  [Getting Started](docs/user/getting_started.md),
  [Migration Workflow](docs/user/migration_workflow.md),
  [IPv6 & Prefix Delegation](docs/user/ipv6_prefix_delegation.md),
  [Bitemporal Records](docs/user/feature_bitemporal.md).
- **Administrator Guide** — install, upgrade, uninstall, compatibility, release notes.
- **Developer Guide** — extending the app, contributing, dev environment, code reference.
