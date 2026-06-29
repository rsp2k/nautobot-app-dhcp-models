# Migration Workflow

This is the end-to-end story the app was built for: move from Microsoft AD DHCP to ISC Kea, with
the store as the pivot. It has four steps. Sync both vendors in, compare them, watch for drift,
and export the migrated Kea config out.

```mermaid
flowchart LR
  MS[Microsoft AD DHCP] -->|1. sync in| T[(store)]
  KEA[ISC Kea] -->|1. sync in| T
  T -->|2. compare| D[MS vs Kea delta]
  T -->|3. schedule| J[drift Job]
  T -->|4. export| OUT[kea-dhcp4.conf]
```

## 1. Sync both vendors in

Install the source adapters (`pip install "nautobot-dhcp-models[ssot]"` plus the adapter
packages) and run their SSoT Jobs from **Jobs** in the Nautobot UI.

- **`nautobot-ssot-msdhcp`** ingests a PowerShell export of a Microsoft DHCP server (config plus
  optional leases).
- **`nautobot-ssot-kea`** ingests a `kea-dhcp4.conf` or `kea-dhcp6.conf` (config) plus an
  optional `kea-leases4.csv`/`kea-leases6.csv` lease dump.

Both adapters normalize their vendor's config into the same neutral models and write through the
shared target. Because a scope is keyed by `(server, prefix)`, syncing the same subnet from both
vendors produces two diffable scope rows on one `ipam.Prefix` rather than a collision.

The sync is **idempotent**: running it again produces no changes when nothing changed on the
source, so you can re-sync on a schedule without churning the belief log.

## 2. Compare the two servers

Open either server's detail page and choose **Compare config** (or visit
`dhcp-servers/<pk>/diff/?vs=<other-pk>`). The diff is computed subnet by subnet and reported as
four buckets: subnets only on A, only on B, configured differently, and identical.

![Comparing a Microsoft server against a Kea server](../images/server-diff-ms-vs-kea.jpg)

In the example above, the shared `10.0.10.0/24` is **configured differently**: the lease time is
`691200` on Microsoft versus `43200` on Kea, and the Microsoft exclusion and reservation show
`(none)` on the Kea side. That is exactly the punch list for the cutover, as a query rather than
a manual file comparison.

The comparison can be anchored in time with `?as_of=<ISO-8601>`, so you can reproduce the delta
as it stood before a later re-sync (the recording-time axis from
[Bitemporal Records](feature_bitemporal.md)).

Programmatically, the same logic is available as `nautobot_dhcp_models.diff.diff_servers(a, b,
as_of=...)`, which returns the added, removed, and changed subnets plus server-level option
deltas.

## 3. Schedule drift detection

The comparison is also wrapped as a **DHCP Server Config Diff** Job, schedulable from the Jobs
UI. Point it at the two servers and (optionally) set `fail_on_drift=True`. When the migrated
subnet drifts, the JobResult is marked failed, so JobResult webhooks, Job Hooks, and
notifications fire. This turns "did the configs diverge overnight?" into a cron job.

## 4. Export the migrated Kea config

The loop also runs in reverse. The **Kea Config Export** Job (in `nautobot-ssot-kea`) reads any
DHCPServer back out of the store and produces a downloadable `kea-dhcp4.conf` or
`kea-dhcp6.conf`. Run it on the server you synced *from Microsoft*, and what comes out is the
migrated Kea config, because the store is vendor-neutral.

The one genuinely non-trivial transform is exclusions. Microsoft expresses a scope as one range
minus a set of holes; Kea has no exclusion primitive and only understands pools. So the export
computes the complement and emits the holes as **pool gaps**. A Microsoft scope with pool
`.10-.250` and an exclusion `.50-.60` exports as two Kea pools, `.10-.49` and `.61-.250`.

## Why this is trustworthy

Two properties are verified end to end. The sync is idempotent, which proves the bitemporal
amend/save logic does not mint duplicate beliefs on every poll. And exporting a synced server
reproduces an equivalent config, which proves the store is a faithful pivot and not a lossy
projection.
