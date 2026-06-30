"""Vendor-neutral DiffSync models shared by every DHCP source + the target.

Identifiers are all strings so the same record loaded from a vendor export and
from the dhcp-models ORM produce identical keys. FKs are represented by their
natural string form: a server by name, a scope by its CIDR prefix, a
reservation/lease by its IP.
"""

from __future__ import annotations

from diffsync import DiffSyncModel


class DhcpServer(DiffSyncModel):
    """A DHCP server instance."""

    _modelname = "dhcpserver"
    _identifiers = ("name",)
    _attributes = (
        "vendor",
        "ad_authorized",
        "ddns_enabled",
        "ddns_server_ip",
        "ddns_server_port",
        "listen_interfaces",
        "host_identifier_priority",
        "user_context",
        "extra",
    )

    name: str
    vendor: str = "other"
    ad_authorized: bool | None = None
    ddns_enabled: bool | None = None
    ddns_server_ip: str = ""
    ddns_server_port: int | None = None
    listen_interfaces: list[str] = []
    host_identifier_priority: list[str] = []
    user_context: dict = {}
    extra: dict = {}


class DhcpRedundancyGroup(DiffSyncModel):
    """A vendor-neutral redundancy/failover relationship, keyed by its global name.

    A CROSS-server entity (unlike every other model, which belongs to one server):
    its members are servers. Each source emits the group plus ONLY its own server's
    membership, so two peers in one relationship each contribute their own member
    row. The target loader scopes groups to those THIS server is a member of, so a
    per-server sync never touches another server's membership. Infrastructure, not
    bitemporal -- the tuning fields are vendor-specific and nullable.
    """

    _modelname = "dhcpredundancygroup"
    _identifiers = ("name",)
    _attributes = (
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

    name: str
    mode: str = "hot-standby"
    mclt: int | None = None
    load_balance_percent: int | None = None
    max_response_delay: int | None = None
    max_unacked_clients: int | None = None
    heartbeat_delay: int | None = None
    state_switch_interval: int | None = None
    enabled: bool = True
    description: str = ""


class DhcpRedundancyGroupMember(DiffSyncModel):
    """One server's participation (role + peer endpoint) in a redundancy group."""

    _modelname = "dhcpredundancygroupmember"
    _identifiers = ("group_name", "server_name")
    _attributes = ("role", "url", "description")

    group_name: str
    server_name: str
    role: str = "primary"
    url: str = ""
    description: str = ""


class DhcpSharedNetwork(DiffSyncModel):
    """A shared-network / superscope grouping subnets on one link, keyed by (server, name).

    Synced before scopes (it appears earlier in ``top_level``) so a member scope's
    ``shared_network`` reference resolves on create. The operational fields mirror
    the per-scope ones for parity: a Kea shared-network can carry its own
    relay/interface/allocator/lifetime settings that member subnets inherit.
    Option-data on a shared-network rides the ``extra`` escape hatch (lossless)
    rather than being promoted to first-class DhcpOption rows.
    """

    _modelname = "dhcpsharednetwork"
    _identifiers = ("server_name", "name")
    _attributes = (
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

    server_name: str
    name: str
    min_lease_time: int | None = None
    default_lease_time: int | None = None
    max_lease_time: int | None = None
    renew_timer: int | None = None
    rebind_timer: int | None = None
    min_preferred_lifetime: int | None = None
    preferred_lifetime: int | None = None
    max_preferred_lifetime: int | None = None
    match_client_id: bool | None = None
    authoritative: bool | None = None
    rapid_commit: bool | None = None
    relay_addresses: list[str] = []
    interface: str = ""
    interface_id: str = ""
    allocator: str = ""
    pd_allocator: str = ""
    reservations_in_subnet: bool | None = None
    reservations_out_of_pool: bool | None = None
    require_client_classes: list[str] = []
    description: str = ""
    user_context: dict = {}
    extra: dict = {}


class DhcpScope(DiffSyncModel):
    """A scope/subnet, keyed by (server, prefix).

    The v6/PD operational fields default to neutral values, so an IPv4 scope (which
    never sets them) produces no diff churn against either adapter; they only carry
    signal for DHCPv6 subnets synced from a Kea ``Dhcp6`` config.
    """

    _modelname = "dhcpscope"
    _identifiers = ("server_name", "prefix")
    _attributes = (
        "shared_network",
        "redundancy_group",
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

    server_name: str
    prefix: str  # CIDR, e.g. "10.0.10.0/24"
    shared_network: str = ""  # name of the owning DhcpSharedNetwork, "" if standalone
    redundancy_group: str = ""  # name of the protecting DhcpRedundancyGroup, "" if none
    name: str = ""
    state: str = "enabled"
    min_lease_time: int | None = None
    default_lease_time: int = 86400
    max_lease_time: int | None = None
    description: str = ""
    # DHCPv6 / prefix-delegation operational fields.
    min_preferred_lifetime: int | None = None
    preferred_lifetime: int | None = None
    max_preferred_lifetime: int | None = None
    rapid_commit: bool | None = None
    allocator: str = ""
    pd_allocator: str = ""
    relay_addresses: list[str] = []
    interface: str = ""
    interface_id: str = ""
    reservations_in_subnet: bool | None = None
    reservations_out_of_pool: bool | None = None
    require_client_classes: list[str] = []
    # DNS dynamic-update settings (Kea ddns-* / hostname-char-*). Neutral defaults
    # so an IPv4/MS scope that never sets them produces no diff churn.
    ddns_send_updates: bool | None = None
    ddns_override_client_update: bool | None = None
    ddns_override_no_update: bool | None = None
    ddns_qualifying_suffix: str = ""
    ddns_generated_prefix: str = ""
    ddns_replace_client_name: str = ""
    ddns_conflict_resolution_mode: str = ""
    ddns_update_on_renew: bool | None = None
    ddns_ttl_percent: float | None = None
    hostname_char_set: str = ""
    hostname_char_replacement: str = ""
    user_context: dict = {}
    extra: dict = {}


class DhcpPool(DiffSyncModel):
    """An address pool/range within a scope."""

    _modelname = "dhcppool"
    _identifiers = ("server_name", "prefix", "start_address", "end_address")
    _attributes = ("description", "require_client_classes", "user_context", "extra")

    server_name: str
    prefix: str
    start_address: str
    end_address: str
    description: str = ""
    require_client_classes: list[str] = []
    user_context: dict = {}
    extra: dict = {}


class DhcpExclusion(DiffSyncModel):
    """An excluded address range within a scope."""

    _modelname = "dhcpexclusion"
    _identifiers = ("server_name", "prefix", "start_address", "end_address")
    _attributes = ("description",)

    server_name: str
    prefix: str
    start_address: str
    end_address: str
    description: str = ""


class DhcpReservation(DiffSyncModel):
    """A static host reservation, keyed by (server, prefix, ip).

    ``identifier_type``/``duid`` carry the DHCPv6 identity; for IPv4 reservations
    they stay at their hw-address defaults and produce no diff.
    """

    _modelname = "dhcpreservation"
    _identifiers = ("server_name", "prefix", "ip_address")
    _attributes = (
        "identifier_type",
        "mac_address",
        "client_id",
        "duid",
        "hostname",
        "reservation_type",
        "description",
        "client_classes",
        "user_context",
        "extra",
    )

    server_name: str
    prefix: str
    ip_address: str
    identifier_type: str = "hw-address"
    mac_address: str = ""
    client_id: str = ""
    duid: str = ""
    hostname: str = ""
    reservation_type: str = "dhcp"
    description: str = ""
    client_classes: list[str] = []
    user_context: dict = {}
    extra: dict = {}


class DhcpPrefixDelegationPool(DiffSyncModel):
    """A DHCPv6 prefix-delegation pool (Kea ``pd-pools``), scoped to a subnet.

    Keyed by the delegating prefix + its length + the delegated length within a
    scope, mirroring the ORM natural key.
    """

    _modelname = "dhcpprefixdelegationpool"
    _identifiers = ("server_name", "prefix", "pd_prefix", "prefix_length", "delegated_length")
    _attributes = (
        "excluded_prefix",
        "excluded_prefix_length",
        "description",
        "require_client_classes",
        "user_context",
        "extra",
    )

    server_name: str
    prefix: str  # the owning scope's CIDR
    pd_prefix: str  # the delegating prefix base, e.g. "2001:db8:cafe::"
    prefix_length: int
    delegated_length: int
    excluded_prefix: str = ""
    excluded_prefix_length: int | None = None
    description: str = ""
    require_client_classes: list[str] = []
    user_context: dict = {}
    extra: dict = {}


class DhcpDelegatedPrefixReservation(DiffSyncModel):
    """A reserved delegated prefix for a specific DHCPv6 client (keyed by DUID)."""

    _modelname = "dhcpdelegatedprefixreservation"
    _identifiers = ("server_name", "prefix", "delegated_prefix", "delegated_prefix_length")
    _attributes = (
        "identifier_type",
        "duid",
        "mac_address",
        "hostname",
        "excluded_prefix",
        "excluded_prefix_length",
        "description",
        "client_classes",
        "user_context",
        "extra",
    )

    server_name: str
    prefix: str  # the owning scope's CIDR
    delegated_prefix: str
    delegated_prefix_length: int
    identifier_type: str = "duid"
    duid: str = ""
    mac_address: str = ""
    hostname: str = ""
    excluded_prefix: str = ""
    excluded_prefix_length: int | None = None
    description: str = ""
    client_classes: list[str] = []
    user_context: dict = {}
    extra: dict = {}


class DhcpLease(DiffSyncModel):
    """An observed dynamic lease, keyed by (server, prefix, ip).

    For an IA_PD lease ``lease_type='pd'`` and ``ip_address`` holds the delegated
    prefix's base address with ``prefix_length`` its length.
    """

    _modelname = "dhcplease"
    _identifiers = ("server_name", "prefix", "ip_address")
    _attributes = (
        "mac_address",
        "duid",
        "hostname",
        "lease_state",
        "lease_type",
        "prefix_length",
        "expires",
        "user_context",
        "extra",
    )

    server_name: str
    prefix: str
    ip_address: str
    mac_address: str = ""
    duid: str = ""
    hostname: str = ""
    lease_state: str = "active"
    lease_type: str = "na"
    prefix_length: int | None = None
    expires: str = ""  # canonical ISO-8601, "" if unknown
    user_context: dict = {}
    extra: dict = {}


class DhcpOption(DiffSyncModel):
    """An option value applied at the server, scope, pd-pool, or reservation level.

    The parent level is encoded in the identifiers: ``scope_prefix``,
    ``pd_pool_key`` and ``reservation_ip`` are empty strings for levels that don't
    apply, so server-level = ("", "", ""), scope-level = (prefix, "", ""),
    pd-pool-level = (prefix, pd_pool_key, ""), reservation-level = (prefix, "", ip).
    Together with the server and option code that is a unique key.
    """

    _modelname = "dhcpoption"
    _identifiers = ("server_name", "scope_prefix", "pd_pool_key", "reservation_ip", "code")
    # data_type is intentionally NOT diffed: it's a catalog property of the shared
    # DHCPOptionDefinition (keyed by space+code), not a per-value fact, and a Kea
    # source can't know it (it always emits "string"). Diffing it would churn
    # forever against an optdef another vendor seeded with a real type. Since
    # DiffSync passes only _attributes to create(), the optdef get_or_create falls
    # back to its "string" default for a brand-new code -- matching what Kea sends.
    _attributes = ("value", "option_name", "space", "user_context", "extra")

    server_name: str
    scope_prefix: str
    pd_pool_key: str = ""  # "<pd_prefix>/<prefix_length>-<delegated_length>" for a pd-pool option
    reservation_ip: str
    code: int
    value: str = ""
    option_name: str = ""
    data_type: str = "string"
    # Option space ("dhcp4"/"dhcp6"). Must be an attribute (not just a declared
    # field): DiffSync only passes _identifiers + _attributes to create(), so a
    # bare field would never reach the target and v6 options would be mis-stored
    # in the dhcp4 space. It's still parent-determined, so it never actually drifts.
    space: str = "dhcp4"
    user_context: dict = {}
    extra: dict = {}
