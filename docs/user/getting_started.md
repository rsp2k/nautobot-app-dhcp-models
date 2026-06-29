# Getting Started

This page gets you from a fresh install to a populated store and a working UI tour. For the
full migration story, continue to [Migration Workflow](migration_workflow.md).

## Install

Follow [Install and Configure](../admin/install.md). In short, install the package, add it to
`PLUGINS` in your `nautobot_config.py`, and run migrations:

```bash
pip install nautobot-dhcp-models
nautobot-server migrate
nautobot-server post_upgrade
```

To use the SSoT source adapters, install with the `ssot` extra (this pulls in `diffsync` and
`nautobot-ssot`):

```bash
pip install "nautobot-dhcp-models[ssot]"
```

PostgreSQL is recommended. The bitemporal columns and constraints are PostgreSQL-only; on MySQL
the bitemporal migration applies as a no-op and the models work without the two time-range
columns (and without point-in-time history).

## Getting data in

There are three ways to populate the store, in increasing order of automation:

1. **By hand in the UI** — create a DHCP Server, then a Scope on an existing `ipam.Prefix`,
   then pools, exclusions, reservations, and options. Good for a single subnet or a demo.
2. **Via the REST API** — every model has a REST endpoint under
   `/api/plugins/dhcp/`. Good for scripted seeding.
3. **Via an SSoT source adapter** — point `nautobot-ssot-msdhcp` at a Microsoft export or
   `nautobot-ssot-kea` at a `kea-dhcp4.conf`/`kea-dhcp6.conf`, and it builds the whole tree for
   you. This is the intended path for a real migration. See
   [Migration Workflow](migration_workflow.md).

## A short tour

### Servers

Each DHCP backend you track is a **DHCP Server** row, tagged with its vendor. The migration
scenario in these docs has three: a Microsoft server, a Kea DHCPv4 server, and a separate Kea
DHCPv6 daemon (Kea runs `dhcp4` and `dhcp6` as distinct daemons, so each is its own server row).

![DHCP Servers list](../images/dhcp-servers-list.jpg)

A server's detail page rolls up everything it owns: its scopes, shared networks, client classes,
and server-level options, each as a linked table.

![DHCP Server detail page](../images/dhcp-server-detail.jpg)

### Scopes

A **Scope** is a subnet on one server, linked to an `ipam.Prefix`. Because identity is
`(server, prefix)`, the same prefix can appear more than once, once per server that serves it.
Here `10.0.10.0/24` appears twice, served by both the Microsoft and the Kea server, alongside an
IPv6 scope. That duplication is not an error; it is the migration delta waiting to be queried.

![DHCP Scopes list, one prefix served by two vendors](../images/dhcp-scopes-list.jpg)

Opening a scope shows its full configuration, with its pools, exclusions, reservations,
prefix-delegation pools, options, and leases all listed inline.

![DHCP Scope detail page with its child objects](../images/dhcp-scope-detail.jpg)

From here, the [Migration Workflow](migration_workflow.md) shows how to compare two servers,
schedule drift detection, and export a Kea config; and
[IPv6 & Prefix Delegation](ipv6_prefix_delegation.md) covers the DHCPv6 models.

## Point-in-time and history

Every synced-fact model keeps a belief log. In the UI, each object has a **history** page
showing every belief Nautobot has held about it. In the REST API, list endpoints accept
`?as_of=<ISO-8601>` to return the belief state at an instant. See
[Bitemporal Records](feature_bitemporal.md).
