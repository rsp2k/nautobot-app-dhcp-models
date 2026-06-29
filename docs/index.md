---
hide:
  - navigation
glightbox: false
---

# Nautobot DHCP Models

A [Nautobot](https://nautobot.com/) app that stores DHCP configuration (IPv4, IPv6, and IPv6
prefix delegation) as first-class, **bitemporal** models linked to Nautobot's core IPAM and DCIM
objects.

It is a vendor-neutral data-model layer. The same subnet can be synced into it from more than one
DHCP backend at once (Microsoft AD DHCP and ISC Kea today, with ISC dhcpd, dnsmasq, and others as
future SSoT adapter modules), so you can diff the two and drive a migration from one to the
other. The app contains no sync logic of its own: it is the shared SSoT *target*, and the
per-vendor adapters are pluggable *sources*. It can also run the loop in reverse and **export** a
stored config back out as a real Kea config file.

> The one-line version: it makes a Microsoft-to-Kea DHCP migration a *diff you can query* and an
> *export you can run*, with a full audit trail of what was true and when you believed it.

```mermaid
flowchart LR
  MS[Microsoft AD DHCP] -->|nautobot-ssot-msdhcp| T
  KEA[ISC Kea config + leases] -->|nautobot-ssot-kea| T
  T[(nautobot-dhcp-models<br/>bitemporal store)]
  T -->|diff_servers| D[MS vs Kea delta]
  T -->|build_kea_config| OUT[kea-dhcp4.conf / kea-dhcp6.conf]
```

## Documentation

**User Guide**

- [App Overview](user/app_overview.md) — what it is, the data model, and the SSoT ecosystem.
- [Getting Started](user/getting_started.md) — install, then a short tour of the UI.
- [Migration Workflow](user/migration_workflow.md) — sync two vendors in, diff them, watch for
  drift, and export the migrated Kea config out.
- [Cross-Vendor Coverage](user/feature_coverage.md) — which config dimensions are diffable fields,
  what each vendor populates, and what the escape hatch carries.
- [IPv6 & Prefix Delegation](user/ipv6_prefix_delegation.md) — the DHCPv6 and IA_PD models.
- [Bitemporal Records](user/feature_bitemporal.md) — the two-axis history and the
  `save()`/`amend()` mutation contract.

**Administrator Guide** — [Install and Configure](admin/install.md), [Upgrade](admin/upgrade.md),
[Uninstall](admin/uninstall.md), [Compatibility Matrix](admin/compatibility_matrix.md), and
release notes.

**Developer Guide** — [Extending the App](dev/extending.md),
[Contributing](dev/contributing.md), [Development Environment](dev/dev_environment.md), and the
code reference.

## Requirements

Requires Nautobot 3.0+. The bitemporal columns and constraints are PostgreSQL-only; on MySQL the
bitemporal migration applies as a no-op and the models work without the two time-range columns.
