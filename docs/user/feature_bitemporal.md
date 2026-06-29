# Bitemporal Records

The synced-fact DHCP models store history along **two independent time axes**, so you can answer
questions like _"what did this scope's config look like last Tuesday, before we cut it over to
Kea?"_ and _"who actually held `10.0.0.50` at 03:14 last night?"_ without depending on Nautobot's
`ObjectChange` log.

## The two axes

| Axis | Field | Question it answers |
|------|-------|---------------------|
| Valid time | `valid_during` | When was this fact true on the wire? |
| Recording time | `recorded_during` | When did Nautobot believe this fact? |

Each row also has an `entry_id`, a stable UUID for that specific belief row, distinct from the
model's primary key. The pk changes every time the row is amended; `entry_id` is the durable
handle for one slice of belief.

A scope's lifecycle, for example:

1. **First sync** records the scope with `recorded_during = [t0, ∞)`.
2. **A later sync observes a config change** (say the lease time dropped). The prior row closes
   to `[t0, t1)` and a successor row opens with the new value and `recorded_during = [t1, ∞)`.
   The same `valid_during` carries over: the fact was always true, we just changed our belief.
3. **A query asks** "what did we believe at t between t0 and t1?" and gets the prior row back.

## What is bitemporal

Every synced-fact model carries the two-axis history: `DHCPSharedNetwork`, `DHCPScope`,
`DHCPPool`, `DHCPExclusion`, `DHCPReservation`, `DHCPPrefixDelegationPool`,
`DHCPDelegatedPrefixReservation`, `DHCPClientClass`, `DHCPOption`, and `DHCPLease`.

`DHCPServer` and `DHCPOptionDefinition` are infrastructure/catalog objects, edited in place, and
stay single-row.

## Mutation contract: `save()` vs `amend()`

| Call | What happens | When to use |
|------|--------------|-------------|
| `obj.save()` | Standard Django in-place UPDATE. The pk is stable. No new belief row. | Edits via the Nautobot UI/REST, normal Django flow, anywhere the framework expects pk stability. |
| `obj.amend(field=new_value, ...)` | Sequenced amend: closes the prior `recorded_during` window, INSERTs a successor row with a fresh `entry_id`, and rebinds `self` to the successor. | Ingest/sync, anywhere you want a new audit-trail entry. |

The split matters because Nautobot's UI views, REST `PATCH`/`PUT`, and the testing framework all
assume `save()` is in-place. Routing belief-log mutations through an explicit `amend()` keeps
both contracts intact. On MySQL (or any non-PostgreSQL backend) `amend()` falls back to a plain
in-place UPDATE, since there is no belief log to rotate.

### The lease churn rule

`DHCPLease` refines the contract so a high-volume lease table does not balloon. A **renewal of
the same client** (the same MAC or DUID re-observed on the same address) is an in-place `save()`
that simply widens the wire-time window. A **new client taking the address** is an `amend()` that
opens a fresh belief. So each address keeps a true occupancy timeline instead of one row per poll.

## The history view

Each bitemporal object has a per-row **history** page at
`/plugins/dhcp/bitemporal/<model-slug>/<pk>/history/`, reachable from the object's actions. It
lists every belief Nautobot has held about that object, oldest first, tied together by the
model's natural key.

![Belief history for a scope after one amend](../images/bitemporal-history.jpg)

In the example above the scope has two belief rows sharing the natural key
`(server=kea01.corp.example, prefix=10.0.10.0/24)`: the first is **superseded** (its
`recorded_during` window is closed), the second is **current** (its window is still open). Both
share the same `valid_during`.

## Querying

```python
# Current beliefs (the default manager filters to the open recording window)
DHCPScope.objects.filter(server__name="kea01")

# Every belief row ever recorded (forensic queries)
DHCPScope.all_versions.filter(server__name="kea01")

# Point-in-time replay
DHCPScope.all_versions.as_of("2026-06-29T12:00:00Z")

# History of one row, matched by natural key
my_scope.history()

# Leases: who held an address at a wire-time instant
DHCPLease.all_versions.for_wire_time("2026-06-29T03:14:00Z")
```

## REST API

Two extensions, both PostgreSQL-only:

- `GET /api/plugins/dhcp/<resource>/?as_of=2026-06-29T12:00:00Z` returns the belief state at that
  instant.
- `GET /api/plugins/dhcp/<resource>/<id>/history/` returns every belief row that shares this
  row's natural key, oldest first.

## Database support

Bitemporal storage uses PostgreSQL's `tstzrange` type plus a partial-unique index (one current
belief per natural key) and a GiST exclusion constraint (`btree_gist`). On MySQL the bitemporal
migration runs as a no-op: the range columns are not added, the runtime mixin detects
`connection.vendor` and falls back to plain save semantics, and the REST extensions return 400
(or ignore `?as_of=`).

## Why two axes instead of just an audit log

Nautobot already records change history via `ObjectChange`, which is the recording-time axis.
What it lacks is **valid time**: the notion that a fact has its own truth window independent of
when Nautobot learned it. For DHCP this matters when a lease was already active before a sync
observed it, when you pre-seed a cutover with leases that were true earlier, or when an auditor
asks "what was this scope configured as during the incident?" — answerable with `as_of()` without
reconstructing from the change log.

The full architectural rationale lives at
<https://l2trace.warehack.ing/explanation/bitemporality/>.
