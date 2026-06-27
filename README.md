# Nautobot DHCP Models

A [Nautobot](https://nautobot.com/) app that stores **legacy IPv4 DHCP configuration** as
first-class, bitemporal models linked to Nautobot's core IPAM and DCIM objects.

It is a vendor-neutral data-model layer. The same subnet can be synced into it from multiple
DHCP backends at once (Microsoft AD DHCP and ISC Kea first, with ISC dhcpd, dnsmasq, and
others as future SSOT adapter modules), so you can diff the two and drive a migration from one
to another. This app contains **no sync logic**: it is the shared SSOT *target*; the per-vendor
adapters are pluggable *sources*.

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

## Models (v1, IPv4)

| Model | Purpose | Bitemporal |
|---|---|---|
| `DHCPServer` | A DHCP server instance (vendor: microsoft / kea / isc-dhcpd / dnsmasq / other) | no |
| `DHCPOptionDefinition` | Catalog of custom option codes | no |
| `DHCPSharedNetwork` | Kea shared-network / MS superscope grouping | yes |
| `DHCPScope` | Kea subnet4 / MS scope — links to `ipam.Prefix` | yes |
| `DHCPPool` | Address range that hands out leases — links to `ipam.IPRange` | yes |
| `DHCPExclusion` | Excluded range inside a scope | yes |
| `DHCPReservation` | Static host reservation — links to `ipam.IPAddress` | yes |
| `DHCPClientClass` | Kea client-class / MS policy | yes |
| `DHCPOption` | An option value applied at any of six levels | yes |
| `DHCPLease` | Observed lease (audit, operational view, cutover pre-seed) | yes |

IPv6 and prefix delegation are a planned later phase; the schema uses a `family`
discriminator so it does not need restructuring to add them.

## Installation

See [Install and Configure](docs/admin/install.md). Requires Nautobot 3.0+. The bitemporal
columns and constraints are PostgreSQL-only; on MySQL the bitemporal migration applies as a
no-op and the models work without the two time-range columns.
