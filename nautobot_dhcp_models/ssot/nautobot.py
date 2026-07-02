"""Nautobot-side DiffSync models: CRUD against dhcp-models, honoring bitemporality.

- **create** writes the first belief via ``objects.create`` (IPAM Prefix/IPAddress
  are ``get_or_create``-d first, since dhcp-models requires the FK to exist).
- **update** routes drift through ``obj.amend(**changed)`` so the belief log
  rotates instead of overwriting -- except leases (below).
- **DHCPLease.update** is the churn-control rule: a *new holder* (different MAC)
  is an ``amend()``; a *renewal/state change* on the same binding is an in-place
  ``save()`` that just widens the wire-time window.
- **delete** hard-deletes; SSoT jobs default to additive-only.

ORM imports are lazy (inside methods) so a vendor adapter's unit tests can import
this module without a Django env.
"""

from __future__ import annotations

import datetime
from typing import Any

from nautobot_dhcp_models.ssot.base import (
    DhcpDelegatedPrefixReservation,
    DhcpExclusion,
    DhcpLease,
    DhcpOption,
    DhcpPool,
    DhcpPrefixDelegationPool,
    DhcpRedundancyGroup,
    DhcpRedundancyGroupMember,
    DhcpReservation,
    DhcpScope,
    DhcpServer,
    DhcpSharedNetwork,
)

# Scope attribute fields shared by create/update (keeps the two in lockstep).
_SCOPE_FIELDS = (
    "name",
    "state",
    "min_lease_time",
    "default_lease_time",
    "max_lease_time",
    "description",
    "min_preferred_lifetime",
    "preferred_lifetime",
    "max_preferred_lifetime",
    "rapid_commit",
    "allocator",
    "pd_allocator",
    "relay_addresses",
    "interface",
    "interface_id",
    "reservations_in_subnet",
    "reservations_out_of_pool",
    "require_client_classes",
    "ddns_send_updates",
    "ddns_override_client_update",
    "ddns_override_no_update",
    "ddns_qualifying_suffix",
    "ddns_generated_prefix",
    "ddns_replace_client_name",
    "ddns_conflict_resolution_mode",
    "ddns_update_on_renew",
    "ddns_ttl_percent",
    "hostname_char_set",
    "hostname_char_replacement",
    "user_context",
    "extra",
)

# Shared-network operational fields shared by create/update (all direct columns,
# no FK resolution; the membership link lives on the scope side instead).
_SHAREDNET_FIELDS = (
    "min_lease_time",
    "default_lease_time",
    "max_lease_time",
    "renew_timer",
    "rebind_timer",
    "min_preferred_lifetime",
    "preferred_lifetime",
    "max_preferred_lifetime",
    "match_client_id",
    "authoritative",
    "rapid_commit",
    "relay_addresses",
    "interface",
    "interface_id",
    "allocator",
    "pd_allocator",
    "reservations_in_subnet",
    "reservations_out_of_pool",
    "require_client_classes",
    "description",
    "user_context",
    "extra",
)

# Daemon-level server settings promoted from the config blob (see DHCPServer model).
_SERVER_DAEMON_FIELDS = (
    "ddns_enabled",
    "ddns_server_ip",
    "ddns_server_port",
    "listen_interfaces",
    "host_identifier_priority",
)

# The two vendor-context escape-hatch fields, carried on every config model.
_CONTEXT_FIELDS = ("user_context", "extra")


def _context_kwargs(attrs: dict) -> dict:
    """create()-time kwargs for the user_context/extra passthrough fields."""
    return {f: attrs.get(f, {}) for f in _CONTEXT_FIELDS}


def _context_drift(attrs: dict) -> dict:
    """update()-time drift subset for the user_context/extra passthrough fields."""
    return {f: attrs[f] for f in _CONTEXT_FIELDS if f in attrs}


# --------------------------------------------------------------------------- helpers


def _active_status():
    from nautobot.extras.models import Status

    return Status.objects.get(name="Active")


def _global_namespace():
    from nautobot.ipam.models import Namespace

    return Namespace.objects.get(name="Global")


def _get_or_create_prefix(cidr: str):
    from nautobot.ipam.models import Prefix

    prefix, _ = Prefix.objects.get_or_create(
        prefix=cidr,
        namespace=_global_namespace(),
        defaults={"status": _active_status(), "type": "network"},
    )
    return prefix


def _parse_pd_pool_key(key: str):
    """Parse a ``"<pd_prefix>/<prefix_length>-<delegated_length>"`` key into its parts.

    >>> _parse_pd_pool_key("2001:db8:cafe::/48-56")
    ('2001:db8:cafe::', 48, 56)
    """
    prefix_part, delegated_length = key.rsplit("-", 1)
    pd_prefix, prefix_length = prefix_part.rsplit("/", 1)
    return pd_prefix, int(prefix_length), int(delegated_length)


def _get_or_create_ipaddress(ip: str):
    from nautobot.ipam.models import IPAddress

    host = ip.split("/")[0]
    # Pick the host-route mask by family: /128 for IPv6, /32 for IPv4.
    default_mask = "/128" if ":" in host else "/32"
    address = ip if "/" in ip else f"{ip}{default_mask}"
    # `namespace` isn't a queryable field on IPAddress (it lives on parent), so we
    # can't use get_or_create(namespace=...). Look up by host within the Global
    # namespace; create with the namespace kwarg (resolved to a parent prefix).
    existing = IPAddress.objects.filter(host=host, parent__namespace=_global_namespace()).first()
    if existing:
        return existing
    return IPAddress.objects.create(address=address, namespace=_global_namespace(), status=_active_status())


def _resolve_server(name: str):
    from nautobot_dhcp_models.models import DHCPServer

    return DHCPServer.objects.get(name=name)


def _resolve_scope(server_name: str, cidr: str):
    from nautobot.ipam.models import Prefix

    from nautobot_dhcp_models.models import DHCPScope

    # `prefix` on Prefix is a derived property, not a join-traversable field, so we
    # resolve the Prefix object by its direct `prefix=` lookup, then filter by FK.
    prefix = Prefix.objects.get(prefix=cidr, namespace=_global_namespace())
    return DHCPScope.objects.get(server__name=server_name, prefix=prefix)


def reparent_scope_children(old_scope_pk, new_scope_pk) -> int:
    """Move a scope's children from a superseded belief to its successor after an amend.

    A bitemporal ``amend()`` inserts the successor belief as a new row (new pk) and
    leaves the prior belief holding the old pk. Child rows hard-FK that pk, so without
    this they stay attached to the now-superseded belief and vanish from the current
    scope (empty pools/leases, no capacity). Repoint the *current* child beliefs only
    (``objects`` is current-filtered), so superseded child history is untouched. Returns
    the number of child rows moved. A no-op when the pk didn't rotate (e.g. on MySQL,
    where amend is a plain save).
    """
    if old_scope_pk == new_scope_pk:
        return 0
    from nautobot_dhcp_models.models import (
        DHCPDelegatedPrefixReservation,
        DHCPExclusion,
        DHCPLease,
        DHCPOption,
        DHCPPool,
        DHCPPrefixDelegationPool,
        DHCPReservation,
    )

    moved = 0
    for model in (
        DHCPPool,
        DHCPExclusion,
        DHCPReservation,
        DHCPOption,
        DHCPLease,
        DHCPPrefixDelegationPool,
        DHCPDelegatedPrefixReservation,
    ):
        moved += model.objects.filter(scope_id=old_scope_pk).update(scope_id=new_scope_pk)
    return moved


_REDUNDANCY_FIELDS = (
    "mode",
    "mclt",
    "load_balance_percent",
    "max_response_delay",
    "max_unacked_clients",
    "heartbeat_delay",
    "state_switch_interval",
    "enabled",
    "description",
)


def _resolve_redundancy_group(name: str):
    """Resolve a redundancy group by name; None for the empty (unprotected) membership."""
    if not name:
        return None
    from nautobot_dhcp_models.models import DHCPRedundancyGroup

    return DHCPRedundancyGroup.objects.get(name=name)


def _resolve_shared_network(server_name: str, name: str):
    """Resolve a shared-network by (server, name); None for the empty membership."""
    if not name:
        return None
    from nautobot_dhcp_models.models import DHCPSharedNetwork

    return DHCPSharedNetwork.objects.get(server__name=server_name, name=name)


def _parse_dt(value: str):
    if not value:
        return None
    text = value.replace("Z", "+00:00")
    try:
        return datetime.datetime.fromisoformat(text)
    except ValueError:
        return None


def _lease_window(expires_iso: str):
    """Build the lease wire-time window: [observed-now, expires) (open if expired/unknown)."""
    from django.db.backends.postgresql.psycopg_any import DateTimeTZRange
    from django.utils import timezone

    now = timezone.now()
    expires = _parse_dt(expires_iso)
    upper = expires if (expires and expires > now) else None
    return DateTimeTZRange(lower=now, upper=upper, bounds="[)")


def _widen_lease_window(existing, expires_iso: str):
    """Extend an existing lease window's upper bound, preserving its lower bound.

    Used for an in-place renewal of the same binding (same holder): the lease
    started when we first observed it, and a renewal only pushes the expiry out.
    Falls back to ``now`` for the lower bound if there is no usable existing one.
    """
    from django.db.backends.postgresql.psycopg_any import DateTimeTZRange
    from django.utils import timezone

    now = timezone.now()
    expires = _parse_dt(expires_iso)
    upper = expires if (expires and expires > now) else None
    lower = existing.lower if (existing is not None and existing.lower is not None) else now
    return DateTimeTZRange(lower=lower, upper=upper, bounds="[)")


def _option_definition(code: int, name: str, data_type: str, space: str = "dhcp4"):
    from nautobot_dhcp_models.models import DHCPOptionDefinition

    optdef, _ = DHCPOptionDefinition.objects.get_or_create(
        space=space,
        code=code,
        defaults={"name": name or f"option-{code}", "data_type": data_type or "string"},
    )
    return optdef


# --------------------------------------------------------------------------- models


class NautobotDhcpServer(DhcpServer):
    @classmethod
    def create(cls, adapter, ids: dict[str, Any], attrs: dict[str, Any]):
        from django.contrib.contenttypes.models import ContentType

        from nautobot_dhcp_models.models import DHCPServer

        status = _active_status()
        status.content_types.add(ContentType.objects.get_for_model(DHCPServer))
        DHCPServer.objects.update_or_create(
            name=ids["name"],
            defaults={
                "vendor": attrs.get("vendor", "other"),
                "ad_authorized": attrs.get("ad_authorized"),
                "status": status,
                **{f: attrs[f] for f in _SERVER_DAEMON_FIELDS if f in attrs},
                **_context_kwargs(attrs),
            },
        )
        return super().create(adapter, ids, attrs)

    def update(self, attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPServer

        fields = ("vendor", "ad_authorized", *_SERVER_DAEMON_FIELDS, *_CONTEXT_FIELDS)
        DHCPServer.objects.filter(name=self.name).update(**{k: v for k, v in attrs.items() if k in fields})
        return super().update(attrs)

    def delete(self):
        from nautobot_dhcp_models.models import DHCPServer

        DHCPServer.objects.filter(name=self.name).delete()
        super().delete()
        return self


class NautobotDhcpRedundancyGroup(DhcpRedundancyGroup):
    @classmethod
    def create(cls, adapter, ids: dict[str, Any], attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPRedundancyGroup

        # update_or_create: the group is shared infrastructure, upserted idempotently
        # from each member server's sync (both peers describe the same relationship).
        DHCPRedundancyGroup.objects.update_or_create(
            name=ids["name"],
            defaults={f: attrs[f] for f in _REDUNDANCY_FIELDS if f in attrs},
        )
        return super().create(adapter, ids, attrs)

    def update(self, attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPRedundancyGroup

        DHCPRedundancyGroup.objects.filter(name=self.name).update(
            **{k: v for k, v in attrs.items() if k in _REDUNDANCY_FIELDS}
        )
        return super().update(attrs)

    def delete(self):
        from nautobot_dhcp_models.models import DHCPRedundancyGroup

        DHCPRedundancyGroup.objects.filter(name=self.name).delete()
        super().delete()
        return self


class NautobotDhcpRedundancyGroupMember(DhcpRedundancyGroupMember):
    @classmethod
    def create(cls, adapter, ids: dict[str, Any], attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPRedundancyGroupMember

        DHCPRedundancyGroupMember.objects.create(
            group=_resolve_redundancy_group(ids["group_name"]),
            server=_resolve_server(ids["server_name"]),
            role=attrs.get("role", "primary"),
            url=attrs.get("url", ""),
            description=attrs.get("description", ""),
        )
        return super().create(adapter, ids, attrs)

    def _resolve(self):
        from nautobot_dhcp_models.models import DHCPRedundancyGroupMember

        return DHCPRedundancyGroupMember.objects.get(group__name=self.group_name, server__name=self.server_name)

    def update(self, attrs: dict[str, Any]):
        member = self._resolve()
        for field in ("role", "url", "description"):
            if field in attrs:
                setattr(member, field, attrs[field])
        member.save()
        return super().update(attrs)

    def delete(self):
        self._resolve().delete()
        super().delete()
        return self


class NautobotDhcpSharedNetwork(DhcpSharedNetwork):
    @classmethod
    def create(cls, adapter, ids: dict[str, Any], attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPSharedNetwork

        fields = {f: attrs[f] for f in _SHAREDNET_FIELDS if f in attrs}
        DHCPSharedNetwork.objects.create(
            server=_resolve_server(ids["server_name"]),
            name=ids["name"],
            **fields,
        )
        return super().create(adapter, ids, attrs)

    def _resolve(self):
        from nautobot_dhcp_models.models import DHCPSharedNetwork

        return DHCPSharedNetwork.objects.get(server__name=self.server_name, name=self.name)

    def update(self, attrs: dict[str, Any]):
        drift = {k: v for k, v in attrs.items() if k in _SHAREDNET_FIELDS}
        if drift:
            self._resolve().amend(**drift)
        return super().update(attrs)

    def delete(self):
        self._resolve().delete()
        super().delete()
        return self


class NautobotDhcpScope(DhcpScope):
    @classmethod
    def create(cls, adapter, ids: dict[str, Any], attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPScope

        fields = {f: attrs[f] for f in _SCOPE_FIELDS if f in attrs}
        DHCPScope.objects.create(
            server=_resolve_server(ids["server_name"]),
            prefix=_get_or_create_prefix(ids["prefix"]),
            shared_network=_resolve_shared_network(ids["server_name"], attrs.get("shared_network", "")),
            redundancy_group=_resolve_redundancy_group(attrs.get("redundancy_group", "")),
            **fields,
        )
        return super().create(adapter, ids, attrs)

    def update(self, attrs: dict[str, Any]):
        scope = _resolve_scope(self.server_name, self.prefix)
        drift = {k: v for k, v in attrs.items() if k in _SCOPE_FIELDS}
        if "shared_network" in attrs:
            drift["shared_network"] = _resolve_shared_network(self.server_name, attrs["shared_network"])
        if "redundancy_group" in attrs:
            drift["redundancy_group"] = _resolve_redundancy_group(attrs["redundancy_group"])
        if drift:
            old_pk = scope.pk
            scope.amend(**drift)
            # amend rotates the pk on Postgres; keep the scope's children attached to
            # the successor belief instead of orphaning them on the superseded row.
            reparent_scope_children(old_pk, scope.pk)
        return super().update(attrs)

    def delete(self):
        _resolve_scope(self.server_name, self.prefix).delete()
        super().delete()
        return self


class NautobotDhcpPool(DhcpPool):
    @classmethod
    def create(cls, adapter, ids: dict[str, Any], attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPPool

        DHCPPool.objects.create(
            scope=_resolve_scope(ids["server_name"], ids["prefix"]),
            start_address=ids["start_address"],
            end_address=ids["end_address"],
            description=attrs.get("description", ""),
            require_client_classes=attrs.get("require_client_classes", []),
            **_context_kwargs(attrs),
        )
        return super().create(adapter, ids, attrs)

    def update(self, attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPPool

        pool = DHCPPool.objects.get(
            scope=_resolve_scope(self.server_name, self.prefix),
            start_address=self.start_address,
            end_address=self.end_address,
        )
        drift = {
            **({"description": attrs["description"]} if "description" in attrs else {}),
            **(
                {"require_client_classes": attrs["require_client_classes"]} if "require_client_classes" in attrs else {}
            ),
            **_context_drift(attrs),
        }
        if drift:
            pool.amend(**drift)
        return super().update(attrs)

    def delete(self):
        from nautobot_dhcp_models.models import DHCPPool

        DHCPPool.objects.filter(
            scope=_resolve_scope(self.server_name, self.prefix),
            start_address=self.start_address,
            end_address=self.end_address,
        ).delete()
        super().delete()
        return self


class NautobotDhcpExclusion(DhcpExclusion):
    @classmethod
    def create(cls, adapter, ids: dict[str, Any], attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPExclusion

        DHCPExclusion.objects.create(
            scope=_resolve_scope(ids["server_name"], ids["prefix"]),
            start_address=ids["start_address"],
            end_address=ids["end_address"],
            description=attrs.get("description", ""),
        )
        return super().create(adapter, ids, attrs)

    def update(self, attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPExclusion

        excl = DHCPExclusion.objects.get(
            scope=_resolve_scope(self.server_name, self.prefix),
            start_address=self.start_address,
            end_address=self.end_address,
        )
        if "description" in attrs:
            excl.amend(description=attrs["description"])
        return super().update(attrs)

    def delete(self):
        from nautobot_dhcp_models.models import DHCPExclusion

        DHCPExclusion.objects.filter(
            scope=_resolve_scope(self.server_name, self.prefix),
            start_address=self.start_address,
            end_address=self.end_address,
        ).delete()
        super().delete()
        return self


class NautobotDhcpReservation(DhcpReservation):
    @classmethod
    def create(cls, adapter, ids: dict[str, Any], attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPReservation

        DHCPReservation.objects.create(
            scope=_resolve_scope(ids["server_name"], ids["prefix"]),
            ip_address=_get_or_create_ipaddress(ids["ip_address"]),
            identifier_type=attrs.get("identifier_type", "hw-address"),
            mac_address=attrs.get("mac_address", ""),
            client_id=attrs.get("client_id", ""),
            duid=attrs.get("duid", ""),
            hostname=attrs.get("hostname", ""),
            reservation_type=attrs.get("reservation_type", "dhcp"),
            description=attrs.get("description", ""),
            client_classes=attrs.get("client_classes", []),
            **_context_kwargs(attrs),
        )
        return super().create(adapter, ids, attrs)

    def _resolve(self):
        from nautobot_dhcp_models.models import DHCPReservation

        return DHCPReservation.objects.get(
            scope=_resolve_scope(self.server_name, self.prefix),
            ip_address__host=self.ip_address,
        )

    def update(self, attrs: dict[str, Any]):
        fields = (
            "identifier_type",
            "mac_address",
            "client_id",
            "duid",
            "hostname",
            "reservation_type",
            "description",
            "client_classes",
            *_CONTEXT_FIELDS,
        )
        drift = {k: v for k, v in attrs.items() if k in fields}
        if drift:
            self._resolve().amend(**drift)
        return super().update(attrs)

    def delete(self):
        self._resolve().delete()
        super().delete()
        return self


class NautobotDhcpLease(DhcpLease):
    @classmethod
    def create(cls, adapter, ids: dict[str, Any], attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPLease

        DHCPLease.objects.create(
            scope=_resolve_scope(ids["server_name"], ids["prefix"]),
            ip_address=ids["ip_address"],
            mac_address=attrs.get("mac_address", ""),
            duid=attrs.get("duid", ""),
            hostname=attrs.get("hostname", ""),
            lease_state=attrs.get("lease_state", "active"),
            lease_type=attrs.get("lease_type", "na"),
            prefix_length=attrs.get("prefix_length"),
            expires=_parse_dt(attrs.get("expires", "")),
            valid_during=_lease_window(attrs.get("expires", "")),
            **_context_kwargs(attrs),
        )
        return super().create(adapter, ids, attrs)

    def update(self, attrs: dict[str, Any]):
        """Churn-control: new holder (MAC or DUID change) -> amend(); same binding -> save()."""
        from nautobot_dhcp_models.models import DHCPLease

        lease = DHCPLease.objects.get(scope=_resolve_scope(self.server_name, self.prefix), ip_address=self.ip_address)
        new_mac = attrs.get("mac_address", self.mac_address)
        new_duid = attrs.get("duid", self.duid)
        expires_iso = attrs.get("expires", self.expires)
        holder_changed = ("mac_address" in attrs and new_mac != lease.mac_address) or (
            "duid" in attrs and new_duid != lease.duid
        )

        if holder_changed:
            lease.amend(
                mac_address=new_mac,
                duid=new_duid,
                hostname=attrs.get("hostname", self.hostname),
                lease_state=attrs.get("lease_state", self.lease_state),
                lease_type=attrs.get("lease_type", self.lease_type),
                prefix_length=attrs.get("prefix_length", self.prefix_length),
                expires=_parse_dt(expires_iso),
                valid_during=_lease_window(expires_iso),
                user_context=attrs.get("user_context", self.user_context),
                extra=attrs.get("extra", self.extra),
            )
        else:
            for field in ("hostname", "lease_state", "lease_type", "prefix_length", *_CONTEXT_FIELDS):
                if field in attrs:
                    setattr(lease, field, attrs[field])
            if "expires" in attrs:
                lease.expires = _parse_dt(expires_iso)
                # Renewal of the same binding WIDENS the wire-time window: keep the
                # original lower bound, extend only the upper. Re-deriving the whole
                # window (lower=now) would truncate the occupancy history this table
                # exists to preserve.
                lease.valid_during = _widen_lease_window(lease.valid_during, expires_iso)
            lease.save()
        return super().update(attrs)

    def delete(self):
        from nautobot_dhcp_models.models import DHCPLease

        DHCPLease.objects.filter(
            scope=_resolve_scope(self.server_name, self.prefix), ip_address=self.ip_address
        ).delete()
        super().delete()
        return self


class NautobotDhcpOption(DhcpOption):
    @classmethod
    def _parent_kwargs(cls, server_name, scope_prefix, pd_pool_key, reservation_ip):
        """Return the single parent FK kwarg for a DHCPOption at this level."""
        if reservation_ip:
            from nautobot_dhcp_models.models import DHCPReservation

            scope = _resolve_scope(server_name, scope_prefix)
            reservation = DHCPReservation.objects.get(scope=scope, ip_address__host=reservation_ip)
            return {"reservation": reservation}
        if pd_pool_key:
            from nautobot_dhcp_models.models import DHCPPrefixDelegationPool

            scope = _resolve_scope(server_name, scope_prefix)
            pd_prefix, prefix_length, delegated_length = _parse_pd_pool_key(pd_pool_key)
            pd_pool = DHCPPrefixDelegationPool.objects.get(
                scope=scope, prefix=pd_prefix, prefix_length=prefix_length, delegated_length=delegated_length
            )
            return {"pd_pool": pd_pool}
        if scope_prefix:
            return {"scope": _resolve_scope(server_name, scope_prefix)}
        return {"server": _resolve_server(server_name)}

    @classmethod
    def create(cls, adapter, ids: dict[str, Any], attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPOption

        parent = cls._parent_kwargs(ids["server_name"], ids["scope_prefix"], ids["pd_pool_key"], ids["reservation_ip"])
        optdef = _option_definition(
            ids["code"],
            attrs.get("option_name", ""),
            attrs.get("data_type", "string"),
            space=attrs.get("space", "dhcp4"),
        )
        DHCPOption.objects.create(
            option_definition=optdef,
            value=attrs.get("value", ""),
            **_context_kwargs(attrs),
            **parent,
        )
        return super().create(adapter, ids, attrs)

    def _resolve(self):
        from nautobot_dhcp_models.models import DHCPOption

        parent = self._parent_kwargs(self.server_name, self.scope_prefix, self.pd_pool_key, self.reservation_ip)
        # Within one parent, option code is unique (the parent is a single family),
        # so we don't need to filter by option space here.
        return DHCPOption.objects.get(option_definition__code=self.code, **parent)

    def update(self, attrs: dict[str, Any]):
        drift = {**({"value": attrs["value"]} if "value" in attrs else {}), **_context_drift(attrs)}
        if drift:
            self._resolve().amend(**drift)
        return super().update(attrs)

    def delete(self):
        self._resolve().delete()
        super().delete()
        return self


class NautobotDhcpPrefixDelegationPool(DhcpPrefixDelegationPool):
    @classmethod
    def create(cls, adapter, ids: dict[str, Any], attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPPrefixDelegationPool

        DHCPPrefixDelegationPool.objects.create(
            scope=_resolve_scope(ids["server_name"], ids["prefix"]),
            prefix=ids["pd_prefix"],
            prefix_length=ids["prefix_length"],
            delegated_length=ids["delegated_length"],
            excluded_prefix=attrs.get("excluded_prefix") or None,
            excluded_prefix_length=attrs.get("excluded_prefix_length"),
            description=attrs.get("description", ""),
            require_client_classes=attrs.get("require_client_classes", []),
            **_context_kwargs(attrs),
        )
        return super().create(adapter, ids, attrs)

    def _resolve(self):
        from nautobot_dhcp_models.models import DHCPPrefixDelegationPool

        return DHCPPrefixDelegationPool.objects.get(
            scope=_resolve_scope(self.server_name, self.prefix),
            prefix=self.pd_prefix,
            prefix_length=self.prefix_length,
            delegated_length=self.delegated_length,
        )

    def update(self, attrs: dict[str, Any]):
        fields = (
            "excluded_prefix",
            "excluded_prefix_length",
            "description",
            "require_client_classes",
            *_CONTEXT_FIELDS,
        )
        drift = {k: v for k, v in attrs.items() if k in fields}
        if "excluded_prefix" in drift:
            drift["excluded_prefix"] = drift["excluded_prefix"] or None
        if drift:
            self._resolve().amend(**drift)
        return super().update(attrs)

    def delete(self):
        self._resolve().delete()
        super().delete()
        return self


class NautobotDhcpDelegatedPrefixReservation(DhcpDelegatedPrefixReservation):
    @classmethod
    def create(cls, adapter, ids: dict[str, Any], attrs: dict[str, Any]):
        from nautobot_dhcp_models.models import DHCPDelegatedPrefixReservation

        DHCPDelegatedPrefixReservation.objects.create(
            scope=_resolve_scope(ids["server_name"], ids["prefix"]),
            delegated_prefix=ids["delegated_prefix"],
            delegated_prefix_length=ids["delegated_prefix_length"],
            identifier_type=attrs.get("identifier_type", "duid"),
            duid=attrs.get("duid", ""),
            mac_address=attrs.get("mac_address", ""),
            hostname=attrs.get("hostname", ""),
            excluded_prefix=attrs.get("excluded_prefix") or None,
            excluded_prefix_length=attrs.get("excluded_prefix_length"),
            description=attrs.get("description", ""),
            client_classes=attrs.get("client_classes", []),
            **_context_kwargs(attrs),
        )
        return super().create(adapter, ids, attrs)

    def _resolve(self):
        from nautobot_dhcp_models.models import DHCPDelegatedPrefixReservation

        return DHCPDelegatedPrefixReservation.objects.get(
            scope=_resolve_scope(self.server_name, self.prefix),
            delegated_prefix=self.delegated_prefix,
            delegated_prefix_length=self.delegated_prefix_length,
        )

    def update(self, attrs: dict[str, Any]):
        fields = (
            "identifier_type",
            "duid",
            "mac_address",
            "hostname",
            "excluded_prefix",
            "excluded_prefix_length",
            "description",
            "client_classes",
            *_CONTEXT_FIELDS,
        )
        drift = {k: v for k, v in attrs.items() if k in fields}
        if "excluded_prefix" in drift:
            drift["excluded_prefix"] = drift["excluded_prefix"] or None
        if drift:
            self._resolve().amend(**drift)
        return super().update(attrs)

    def delete(self):
        self._resolve().delete()
        super().delete()
        return self
