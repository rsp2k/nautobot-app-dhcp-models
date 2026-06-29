# IPv6 & Prefix Delegation

The same models serve IPv4 and IPv6. A `family` discriminator (4 or 6), derived from the prefix
or address and never set by hand, keeps one schema covering both. A scope on an IPv6 `ipam.Prefix`
simply derives `family = 6`, and its pools, exclusions, reservations, and leases inherit that.

DHCPv6 adds one capability that an address range cannot express: **prefix delegation** (IA_PD),
where the server hands a client a whole prefix instead of a single address. That gets two
dedicated models.

## DHCPv6 scope fields

An IPv6 scope carries the operational fields a `subnet6` needs, in addition to the shared
lease-timer fields:

- `preferred_lifetime`, `rapid_commit`
- subnet selection: `relay_addresses` (relay agent addresses), `interface`, `interface_id`
- allocation strategy: `allocator`, `pd_allocator` (iterative / random / flq)
- reservation mode: `reservations_in_subnet`, `reservations_out_of_pool`

The DHCPv4-only BOOTP/PXE fields (`next_server`, `server_hostname`, `boot_file_name`) are
rejected on a v6 scope; DHCPv6 network boot uses option 59 instead, carried as a `DHCPOption`.

## Prefix-delegation models

The responsibilities split three ways. The scope holds the routing, lifetime, and allocation
context; a **PD pool** holds the capacity to delegate; and a **delegated-prefix reservation**
pins one client's prefix.

### DHCPPrefixDelegationPool

The capacity to delegate, mapping to a Kea `pd-pools` entry. It is a delegating prefix (for
example `2001:db8:cafe::/48`) carved into client prefixes of a `delegated_length` (for example
`/56`), with an optional RFC 6603 excluded prefix and an optional client class.

![DHCP Prefix Delegation Pools](../images/pd-pools-list.jpg)

### DHCPDelegatedPrefixReservation

A reserved or known delegated prefix for one specific client, keyed by DUID (the natural key is
`(scope, delegated_prefix, delegated_prefix_length)`). Reservations are kept **flat**: one row
per address and one row per delegated prefix, all sharing the client's DUID, rather than a single
grouped object. Flat rows are what DiffSync wants, each binding gets its own belief timeline, and
"every /56 in this scope" is a single indexed lookup.

The grouped, per-client shape that Kea expects in `reservations[]` (with `ip-addresses[]` and
`prefixes[]`) is reconstructed losslessly at **export** time by grouping these flat rows by DUID.

## How the Kea adapter handles v6

The Kea source and export are mirror images. The source detects DHCPv6 from a `subnet6` key,
parses `pd-pools` into `DHCPPrefixDelegationPool` rows, and **fans** a v6 reservation's
`ip-addresses[]` and `prefixes[]` out into flat reservation rows. The export **regroups** those
flat rows back by DUID. The two transforms are exact inverses, which is what keeps a
v6 round-trip faithful and idempotent.

## Servers: one row per Kea daemon

Kea runs `dhcp4` and `dhcp6` as separate daemons with separate configs and option spaces, so by
convention each is a distinct `DHCPServer` row (for example `kea01` and `kea01-dhcp6`). A
Microsoft server, which serves both families from one service, can own both under one row,
disambiguated by each child's `family`.
