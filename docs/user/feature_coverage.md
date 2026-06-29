# Cross-Vendor Coverage

This app is a vendor-neutral store, so every piece of DHCP config it ingests is handled in one of
three ways. Knowing which is which tells you what will show up in a diff, what round-trips on an
export, and what is preserved but invisible to the comparison.

1. **First-class field.** Config that means the same thing across vendors becomes a typed, diffable
   column (lease times, DDNS posture, client-class associations, relay selection, failover mode).
   These drive the migration delta.
2. **Escape hatch.** Vendor-specific config with no cross-vendor analog is preserved verbatim in a
   per-object `extra` passthrough (plus a `user_context` field for a vendor's own metadata). It
   round-trips losslessly on an export but stays out of the diff so it cannot create noise.
3. **Projection.** A few relationships are read out of a vendor's native structure into a
   first-class model for visibility, while the original structure keeps riding the escape hatch.
   Redundancy is the example: a Kea HA hook and an MS failover relationship both project into the
   same `DHCPRedundancyGroup`.

## What each vendor populates

A blank cell means the vendor has no equivalent for that setting, so the field keeps its neutral
default and does not show as a difference.

| Dimension | Field(s) | Microsoft | Kea |
|---|---|---|---|
| Lease duration | `default_lease_time` | yes | yes |
| Lease bounds | `min_lease_time`, `max_lease_time` | | yes |
| DHCPv6 preferred lifetimes | `*_preferred_lifetime` | | yes (v6) |
| DDNS posture | `ddns_send_updates`, `ddns_override_client_update`, `ddns_override_no_update` | yes | yes |
| DDNS naming / TTL | `ddns_qualifying_suffix`, `ddns_ttl_percent`, `hostname_char_*`, … | | yes |
| Client-class associations | `require_client_classes` (scope/pool/pd-pool), `client_classes` (reservation) | | yes |
| Relay / interface selection | `relay_addresses`, `interface`, `interface_id` | | yes |
| Allocation strategy | `allocator`, `pd_allocator` | | yes |
| Reservation mode | `reservations_in_subnet`, `reservations_out_of_pool` | | yes |
| Shared-network grouping | `DHCPSharedNetwork` + scope membership | yes (superscope) | yes |
| Shared-network operational fields | relay / interface / lifetimes on the group | | yes |
| Redundancy relationship | `DHCPRedundancyGroup` + members | yes (failover) | yes (HA) |
| Server DNS-update target | `ddns_enabled`, `ddns_server_ip`, `ddns_server_port` | | yes |
| Server interfaces / id priority | `listen_interfaces`, `host_identifier_priority` | | yes |

The asymmetry is expected. Microsoft AD DHCP and ISC Kea are different products, and the point of
the store is to make that difference queryable rather than to pretend it away. As the Microsoft
export gains coverage (its PowerShell exporter is versioned and additive), more cells fill in.

## The escape hatch in practice

Every config-bearing model has two JSON fields:

- `user_context` maps to a vendor's own metadata slot (Kea's `user-context`) and is also a handy
  place to attach operator annotations.
- `extra` holds the config keys this app does not model as columns. A source adapter puts the keys
  it did not consume here; the exporter spreads them back into the emitted element, filling gaps
  only and never overriding a modeled column.

This is what keeps a Kea round-trip lossless even though the store models a curated subset of Kea's
surface. The entire global daemon block a sync does not promote (hook libraries, lease and host
database backends, expired-leases processing, multi-threading) lands in the server's `extra` and
comes back out on export, byte-for-byte.

For settings that are nested objects where only part is promoted (the `dhcp-ddns` connection, the
`interfaces-config` block), the un-promoted siblings are kept in `extra` under their original key,
and the exporter rebuilds the object by merging the promoted fields back over that remainder.

## How redundancy projects

A redundancy group is the one model that spans servers rather than belonging to one. Each source
reads its own server's view of the relationship and contributes only that server's membership:

- **Kea** reads the `high-availability` parameters of the `libdhcp_ha` hook. The hook itself stays
  in the server's `extra`, so the export still emits it verbatim; the group is a queryable view on
  top.
- **Microsoft** reads `Get-DhcpServerv4Failover`. The relationship name is shared by both partners,
  so syncing each server upserts the same group and adds its own member row.

Because every sync touches only its own server's data, two servers in one relationship assemble the
group between them without either sync disturbing the other's membership.

## What does not round-trip

One documented limitation: when a Microsoft scope has both a pool range and carved-out exclusions,
the Kea export expresses the exclusions as gaps between pools (Kea has no exclusion primitive). That
transform synthesizes pool ranges and loses the original pool object, so per-pool attributes such as
`require-client-classes` cannot be carried for that scope. Scopes without exclusions, and all
scope-level and reservation-level settings, round-trip normally.
