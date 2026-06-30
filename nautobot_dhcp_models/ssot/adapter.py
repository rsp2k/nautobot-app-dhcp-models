"""Target adapter: load existing dhcp-models records for one server.

Reads the *current beliefs* (the default manager) scoped to a single DHCP server
by name, so the diff is against what Nautobot currently believes that server's
config + leases to be. Shared by every vendor source adapter. Handles both IPv4
and IPv6 (incl. prefix-delegation) records uniformly via the ``family``
discriminator -- the loaders read whatever family the stored scope carries.
"""

from __future__ import annotations

from diffsync import Adapter

from nautobot_dhcp_models.ssot.helpers import canonical_dt
from nautobot_dhcp_models.ssot.nautobot import (
    NautobotDhcpDelegatedPrefixReservation,
    NautobotDhcpExclusion,
    NautobotDhcpLease,
    NautobotDhcpOption,
    NautobotDhcpPool,
    NautobotDhcpPrefixDelegationPool,
    NautobotDhcpRedundancyGroup,
    NautobotDhcpRedundancyGroupMember,
    NautobotDhcpReservation,
    NautobotDhcpScope,
    NautobotDhcpServer,
    NautobotDhcpSharedNetwork,
)


def _pd_pool_key(pdp) -> str:
    """Build the DiffSync pd_pool identity string ``<prefix>/<prefix_len>-<delegated_len>``."""
    return f"{pdp.prefix}/{pdp.prefix_length}-{pdp.delegated_length}"


def _excl(value) -> str:
    """Render a nullable VarbinaryIP excluded-prefix as a string ('' when unset)."""
    return str(value) if value else ""


class NautobotAdapter(Adapter):
    """Load dhcp-models current beliefs for a single server."""

    dhcpserver = NautobotDhcpServer
    dhcpredundancygroup = NautobotDhcpRedundancyGroup
    dhcpredundancygroupmember = NautobotDhcpRedundancyGroupMember
    dhcpsharednetwork = NautobotDhcpSharedNetwork
    dhcpscope = NautobotDhcpScope
    dhcppool = NautobotDhcpPool
    dhcpexclusion = NautobotDhcpExclusion
    dhcpreservation = NautobotDhcpReservation
    dhcpprefixdelegationpool = NautobotDhcpPrefixDelegationPool
    dhcpdelegatedprefixreservation = NautobotDhcpDelegatedPrefixReservation
    dhcpoption = NautobotDhcpOption
    dhcplease = NautobotDhcpLease

    top_level = (
        "dhcpserver",
        "dhcpredundancygroup",
        "dhcpredundancygroupmember",
        "dhcpsharednetwork",
        "dhcpscope",
        "dhcppool",
        "dhcpexclusion",
        "dhcpreservation",
        "dhcpprefixdelegationpool",
        "dhcpdelegatedprefixreservation",
        "dhcpoption",
        "dhcplease",
    )

    def __init__(self, *args, server_name: str, job=None, sync=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.server_name = server_name
        self.job = job
        self.sync = sync

    def load(self) -> None:
        """Pull this server's current-belief records out of dhcp-models."""
        from nautobot_dhcp_models.models import (
            DHCPDelegatedPrefixReservation,
            DHCPExclusion,
            DHCPLease,
            DHCPOption,
            DHCPPool,
            DHCPPrefixDelegationPool,
            DHCPRedundancyGroupMember,
            DHCPReservation,
            DHCPScope,
            DHCPServer,
            DHCPSharedNetwork,
        )

        for server in DHCPServer.objects.filter(name=self.server_name):
            self.add(
                self.dhcpserver(
                    name=server.name,
                    vendor=server.vendor,
                    ad_authorized=server.ad_authorized,
                    ddns_enabled=server.ddns_enabled,
                    ddns_server_ip=server.ddns_server_ip,
                    ddns_server_port=server.ddns_server_port,
                    listen_interfaces=list(server.listen_interfaces or []),
                    host_identifier_priority=list(server.host_identifier_priority or []),
                    user_context=server.user_context,
                    extra=server.extra,
                )
            )

        # Redundancy is a CROSS-server entity. Load ONLY the groups this server is a
        # member of (via its own memberships) and ONLY this server's member rows --
        # never all groups globally, or syncing another source would diff-delete them.
        memberships = list(
            DHCPRedundancyGroupMember.objects.filter(server__name=self.server_name).select_related(
                "group", "server"
            )
        )
        seen_groups = set()
        for member in memberships:
            grp = member.group
            if grp.pk not in seen_groups:
                seen_groups.add(grp.pk)
                self.add(
                    self.dhcpredundancygroup(
                        name=grp.name,
                        mode=grp.mode,
                        mclt=grp.mclt,
                        load_balance_percent=grp.load_balance_percent,
                        max_response_delay=grp.max_response_delay,
                        max_unacked_clients=grp.max_unacked_clients,
                        heartbeat_delay=grp.heartbeat_delay,
                        state_switch_interval=grp.state_switch_interval,
                        enabled=grp.enabled,
                        description=grp.description,
                    )
                )
            self.add(
                self.dhcpredundancygroupmember(
                    group_name=grp.name,
                    server_name=self.server_name,
                    role=member.role,
                    url=member.url,
                    description=member.description,
                )
            )

        for sn in DHCPSharedNetwork.objects.filter(server__name=self.server_name).select_related("server"):
            self.add(
                self.dhcpsharednetwork(
                    server_name=self.server_name,
                    name=sn.name,
                    min_lease_time=sn.min_lease_time,
                    default_lease_time=sn.default_lease_time,
                    max_lease_time=sn.max_lease_time,
                    renew_timer=sn.renew_timer,
                    rebind_timer=sn.rebind_timer,
                    min_preferred_lifetime=sn.min_preferred_lifetime,
                    preferred_lifetime=sn.preferred_lifetime,
                    max_preferred_lifetime=sn.max_preferred_lifetime,
                    match_client_id=sn.match_client_id,
                    authoritative=sn.authoritative,
                    rapid_commit=sn.rapid_commit,
                    relay_addresses=list(sn.relay_addresses or []),
                    interface=sn.interface,
                    interface_id=sn.interface_id,
                    allocator=sn.allocator,
                    pd_allocator=sn.pd_allocator,
                    reservations_in_subnet=sn.reservations_in_subnet,
                    reservations_out_of_pool=sn.reservations_out_of_pool,
                    require_client_classes=list(sn.require_client_classes or []),
                    description=sn.description,
                    user_context=sn.user_context,
                    extra=sn.extra,
                )
            )

        for scope in DHCPScope.objects.filter(server__name=self.server_name).select_related(
            "prefix", "server", "shared_network", "redundancy_group"
        ):
            self.add(
                self.dhcpscope(
                    server_name=self.server_name,
                    prefix=str(scope.prefix.prefix),
                    shared_network=scope.shared_network.name if scope.shared_network else "",
                    redundancy_group=scope.redundancy_group.name if scope.redundancy_group else "",
                    name=scope.name,
                    state=scope.state,
                    min_lease_time=scope.min_lease_time,
                    default_lease_time=scope.default_lease_time,
                    max_lease_time=scope.max_lease_time,
                    description=scope.description,
                    min_preferred_lifetime=scope.min_preferred_lifetime,
                    preferred_lifetime=scope.preferred_lifetime,
                    max_preferred_lifetime=scope.max_preferred_lifetime,
                    rapid_commit=scope.rapid_commit,
                    allocator=scope.allocator,
                    pd_allocator=scope.pd_allocator,
                    relay_addresses=list(scope.relay_addresses or []),
                    interface=scope.interface,
                    interface_id=scope.interface_id,
                    reservations_in_subnet=scope.reservations_in_subnet,
                    reservations_out_of_pool=scope.reservations_out_of_pool,
                    require_client_classes=list(scope.require_client_classes or []),
                    ddns_send_updates=scope.ddns_send_updates,
                    ddns_override_client_update=scope.ddns_override_client_update,
                    ddns_override_no_update=scope.ddns_override_no_update,
                    ddns_qualifying_suffix=scope.ddns_qualifying_suffix,
                    ddns_generated_prefix=scope.ddns_generated_prefix,
                    ddns_replace_client_name=scope.ddns_replace_client_name,
                    ddns_conflict_resolution_mode=scope.ddns_conflict_resolution_mode,
                    ddns_update_on_renew=scope.ddns_update_on_renew,
                    ddns_ttl_percent=scope.ddns_ttl_percent,
                    hostname_char_set=scope.hostname_char_set,
                    hostname_char_replacement=scope.hostname_char_replacement,
                    user_context=scope.user_context,
                    extra=scope.extra,
                )
            )

        for pool in DHCPPool.objects.filter(scope__server__name=self.server_name).select_related("scope__prefix"):
            self.add(
                self.dhcppool(
                    server_name=self.server_name,
                    prefix=str(pool.scope.prefix.prefix),
                    start_address=str(pool.start_address),
                    end_address=str(pool.end_address),
                    description=pool.description,
                    require_client_classes=list(pool.require_client_classes or []),
                    user_context=pool.user_context,
                    extra=pool.extra,
                )
            )

        for excl in DHCPExclusion.objects.filter(scope__server__name=self.server_name).select_related("scope__prefix"):
            self.add(
                self.dhcpexclusion(
                    server_name=self.server_name,
                    prefix=str(excl.scope.prefix.prefix),
                    start_address=str(excl.start_address),
                    end_address=str(excl.end_address),
                    description=excl.description,
                )
            )

        for res in DHCPReservation.objects.filter(scope__server__name=self.server_name).select_related(
            "scope__prefix", "ip_address"
        ):
            self.add(
                self.dhcpreservation(
                    server_name=self.server_name,
                    prefix=str(res.scope.prefix.prefix),
                    ip_address=str(res.ip_address.host),
                    identifier_type=res.identifier_type,
                    mac_address=res.mac_address,
                    client_id=res.client_id,
                    duid=res.duid,
                    hostname=res.hostname,
                    reservation_type=res.reservation_type,
                    description=res.description,
                    client_classes=list(res.client_classes or []),
                    user_context=res.user_context,
                    extra=res.extra,
                )
            )

        for pdp in DHCPPrefixDelegationPool.objects.filter(scope__server__name=self.server_name).select_related(
            "scope__prefix"
        ):
            self.add(
                self.dhcpprefixdelegationpool(
                    server_name=self.server_name,
                    prefix=str(pdp.scope.prefix.prefix),
                    pd_prefix=str(pdp.prefix),
                    prefix_length=pdp.prefix_length,
                    delegated_length=pdp.delegated_length,
                    excluded_prefix=_excl(pdp.excluded_prefix),
                    excluded_prefix_length=pdp.excluded_prefix_length,
                    description=pdp.description,
                    require_client_classes=list(pdp.require_client_classes or []),
                    user_context=pdp.user_context,
                    extra=pdp.extra,
                )
            )

        for dpr in DHCPDelegatedPrefixReservation.objects.filter(
            scope__server__name=self.server_name
        ).select_related("scope__prefix"):
            self.add(
                self.dhcpdelegatedprefixreservation(
                    server_name=self.server_name,
                    prefix=str(dpr.scope.prefix.prefix),
                    delegated_prefix=str(dpr.delegated_prefix),
                    delegated_prefix_length=dpr.delegated_prefix_length,
                    identifier_type=dpr.identifier_type,
                    duid=dpr.duid,
                    mac_address=dpr.mac_address,
                    hostname=dpr.hostname,
                    excluded_prefix=_excl(dpr.excluded_prefix),
                    excluded_prefix_length=dpr.excluded_prefix_length,
                    description=dpr.description,
                    client_classes=list(dpr.client_classes or []),
                    user_context=dpr.user_context,
                    extra=dpr.extra,
                )
            )

        self._load_options(DHCPOption)

        for lease in DHCPLease.objects.filter(scope__server__name=self.server_name).select_related("scope__prefix"):
            self.add(
                self.dhcplease(
                    server_name=self.server_name,
                    prefix=str(lease.scope.prefix.prefix),
                    ip_address=str(lease.ip_address),
                    mac_address=lease.mac_address,
                    duid=lease.duid,
                    hostname=lease.hostname,
                    lease_state=lease.lease_state,
                    lease_type=lease.lease_type,
                    prefix_length=lease.prefix_length,
                    expires=canonical_dt(lease.expires),
                    user_context=lease.user_context,
                    extra=lease.extra,
                )
            )

    def _load_options(self, DHCPOption) -> None:
        for opt in DHCPOption.objects.filter(server__name=self.server_name).select_related("option_definition"):
            self._add_option(opt, scope_prefix="", pd_pool_key="", reservation_ip="")
        for opt in DHCPOption.objects.filter(scope__server__name=self.server_name).select_related(
            "scope__prefix", "option_definition"
        ):
            self._add_option(opt, scope_prefix=str(opt.scope.prefix.prefix), pd_pool_key="", reservation_ip="")
        for opt in DHCPOption.objects.filter(pd_pool__scope__server__name=self.server_name).select_related(
            "pd_pool__scope__prefix", "option_definition"
        ):
            self._add_option(
                opt,
                scope_prefix=str(opt.pd_pool.scope.prefix.prefix),
                pd_pool_key=_pd_pool_key(opt.pd_pool),
                reservation_ip="",
            )
        for opt in DHCPOption.objects.filter(reservation__scope__server__name=self.server_name).select_related(
            "reservation__scope__prefix", "reservation__ip_address", "option_definition"
        ):
            self._add_option(
                opt,
                scope_prefix=str(opt.reservation.scope.prefix.prefix),
                pd_pool_key="",
                reservation_ip=str(opt.reservation.ip_address.host),
            )

    def _add_option(self, opt, scope_prefix: str, pd_pool_key: str, reservation_ip: str) -> None:
        # A code with no friendly name is stored with the synthetic "option-<code>"
        # name (the create-time fallback). Load that back as "" so it matches a source
        # that emits an empty name for an unnamed option, instead of churning forever.
        code = opt.option_definition.code
        option_name = opt.option_definition.name
        if option_name == f"option-{code}":
            option_name = ""
        self.add(
            self.dhcpoption(
                server_name=self.server_name,
                scope_prefix=scope_prefix,
                pd_pool_key=pd_pool_key,
                reservation_ip=reservation_ip,
                code=code,
                value=opt.value,
                option_name=option_name,
                data_type=opt.option_definition.data_type,
                space=opt.option_definition.space,
                user_context=opt.user_context,
                extra=opt.extra,
            )
        )
