"""Compare the DHCP config of two servers, prefix by prefix.

The migration use case: server A is Microsoft DHCP, server B is the new Kea
instance, both synced into dhcp-models. ``diff_servers(a, b)`` reports, per
subnet, what's only on A, only on B, or configured differently on both -- the
MS->Kea migration delta as a structured object a view/job/webhook can render.

Bitemporal: ``as_of=`` anchors the comparison at a recording-time instant, so you
can reproduce "what did the migration delta look like last Tuesday" after later
re-syncs amended the data. Defaults to current beliefs.

Leases are runtime state and are intentionally excluded -- this compares
*configuration* (scopes, pools, exclusions, reservations, options), which is what
a migration carries over.
"""

from __future__ import annotations

import datetime
from collections import defaultdict
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ScopeFacts:
    """A flattened, comparable snapshot of one scope's config under a server.

    Equality of two ScopeFacts means "the same subnet is configured the same
    way on both servers." Server identity and bitemporal bookkeeping are
    deliberately excluded so only real config differences show up.
    """

    prefix: str
    name: str
    state: str
    default_lease_time: int
    pools: frozenset  # of (start, end)
    exclusions: frozenset  # of (start, end)
    reservations: frozenset  # of (ip, mac, hostname)
    options: frozenset  # of (code, value) at the scope level

    # Field-equality set used to compute which attributes changed. Collection
    # fields are compared as whole sets; scalars individually.
    COMPARED = ("name", "state", "default_lease_time", "pools", "exclusions", "reservations", "options")


def _fmt(value) -> str:
    """Render a fact value for display: scalars as-is, sets as readable lines."""
    if isinstance(value, frozenset):
        items = [" ".join(str(x) for x in t) if isinstance(t, tuple) else str(t) for t in sorted(value)]
        return "; ".join(items) if items else "(none)"
    return str(value)


@dataclass
class ScopeChange:
    """One subnet present on both servers but configured differently."""

    prefix: str
    before: ScopeFacts
    after: ScopeFacts
    fields_changed: list = field(default_factory=list)

    def rows(self) -> list:
        """Per-changed-field ``(field, before_display, after_display)`` for templates."""
        return [(f, _fmt(getattr(self.before, f)), _fmt(getattr(self.after, f))) for f in self.fields_changed]


@dataclass
class ServerDiff:
    """The full config delta between two servers, matched by subnet prefix."""

    server_a: str
    server_b: str
    added: list  # ScopeFacts present on B, not A
    removed: list  # ScopeFacts present on A, not B
    changed: list  # ScopeChange present on both with differences
    unchanged_count: int
    server_options_only_a: frozenset  # server-level options (code, value) only on A
    server_options_only_b: frozenset

    @property
    def has_drift(self) -> bool:
        """True if anything differs between the two servers."""
        return bool(
            self.added or self.removed or self.changed or self.server_options_only_a or self.server_options_only_b
        )


def _anchored(model, anchor):
    """Return the base queryset for ``model`` at recording-time ``anchor``.

    ``anchor=None`` -> current beliefs (the default manager). Otherwise the
    all-versions manager sliced to what was believed at ``anchor``.
    """
    if anchor is None:
        return model.objects
    return model.all_versions.as_of(anchor)


def _scope_facts_for_server(server, anchor) -> dict:
    """Build ``{prefix: ScopeFacts}`` for one server, anchored at ``anchor``.

    Children are queried by traversing ``scope__server`` and bucketed by the
    scope's prefix, so a child that FKs to an older (amended-away) scope belief
    is still attributed to the right subnet.
    """
    from nautobot_dhcp_models.models import (
        DHCPExclusion,
        DHCPOption,
        DHCPPool,
        DHCPReservation,
        DHCPScope,
    )

    scopes = {}
    for scope in _anchored(DHCPScope, anchor).filter(server=server).select_related("prefix"):
        scopes[str(scope.prefix.prefix)] = {
            "name": scope.name,
            "state": scope.state,
            "default_lease_time": scope.default_lease_time,
        }

    pools = defaultdict(set)
    for pool in _anchored(DHCPPool, anchor).filter(scope__server=server).select_related("scope__prefix"):
        pools[str(pool.scope.prefix.prefix)].add((str(pool.start_address), str(pool.end_address)))

    exclusions = defaultdict(set)
    for excl in _anchored(DHCPExclusion, anchor).filter(scope__server=server).select_related("scope__prefix"):
        exclusions[str(excl.scope.prefix.prefix)].add((str(excl.start_address), str(excl.end_address)))

    reservations = defaultdict(set)
    for res in (
        _anchored(DHCPReservation, anchor).filter(scope__server=server).select_related("scope__prefix", "ip_address")
    ):
        reservations[str(res.scope.prefix.prefix)].add((str(res.ip_address.host), res.mac_address, res.hostname))

    options = defaultdict(set)
    for opt in (
        _anchored(DHCPOption, anchor).filter(scope__server=server).select_related("scope__prefix", "option_definition")
    ):
        options[str(opt.scope.prefix.prefix)].add((opt.option_definition.code, opt.value))

    facts = {}
    for prefix, base in scopes.items():
        facts[prefix] = ScopeFacts(
            prefix=prefix,
            name=base["name"],
            state=base["state"],
            default_lease_time=base["default_lease_time"],
            pools=frozenset(pools.get(prefix, ())),
            exclusions=frozenset(exclusions.get(prefix, ())),
            reservations=frozenset(reservations.get(prefix, ())),
            options=frozenset(options.get(prefix, ())),
        )
    return facts


def _server_options(server, anchor) -> frozenset:
    """Server-level options (code, value) for one server, anchored."""
    from nautobot_dhcp_models.models import DHCPOption

    return frozenset(
        (opt.option_definition.code, opt.value)
        for opt in _anchored(DHCPOption, anchor).filter(server=server).select_related("option_definition")
    )


def diff_servers(server_a, server_b, *, as_of: datetime.datetime | None = None) -> ServerDiff:
    """Compare the configuration of two DHCP servers, subnet by subnet.

    Args:
        server_a: the "before" server (e.g. the Microsoft DHCPServer).
        server_b: the "after" server (e.g. the Kea DHCPServer).
        as_of: optional recording-time anchor; defaults to current beliefs.

    Returns:
        A ``ServerDiff``. ``added`` are subnets only on B, ``removed`` only on A,
        ``changed`` are subnets on both whose config differs (with per-field
        changeset), plus the server-level option deltas.
    """
    anchor = as_of  # None -> current beliefs

    a_facts = _scope_facts_for_server(server_a, anchor)
    b_facts = _scope_facts_for_server(server_b, anchor)
    a_prefixes, b_prefixes = set(a_facts), set(b_facts)

    added = [b_facts[p] for p in sorted(b_prefixes - a_prefixes)]
    removed = [a_facts[p] for p in sorted(a_prefixes - b_prefixes)]

    changed: list = []
    unchanged = 0
    for prefix in sorted(a_prefixes & b_prefixes):
        before, after = a_facts[prefix], b_facts[prefix]
        diffs = [f for f in ScopeFacts.COMPARED if getattr(before, f) != getattr(after, f)]
        if diffs:
            changed.append(ScopeChange(prefix=prefix, before=before, after=after, fields_changed=diffs))
        else:
            unchanged += 1

    opts_a = _server_options(server_a, anchor)
    opts_b = _server_options(server_b, anchor)

    return ServerDiff(
        server_a=server_a.name,
        server_b=server_b.name,
        added=added,
        removed=removed,
        changed=changed,
        unchanged_count=unchanged,
        server_options_only_a=opts_a - opts_b,
        server_options_only_b=opts_b - opts_a,
    )
