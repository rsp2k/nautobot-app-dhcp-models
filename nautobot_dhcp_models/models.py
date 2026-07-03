"""Models for Nautobot DHCP Models.

A vendor-neutral store for legacy IPv4 and IPv6 DHCP configuration (incl. IA_PD
prefix delegation), linked to Nautobot's core IPAM/DCIM objects. Synced-fact
models are bitemporal (see ``bitemporal.py``); infrastructure/catalog models
(``DHCPServer``, ``DHCPOptionDefinition``) are not.

NOTE on the ``family`` discriminator: it is ``editable=False`` and derived, NOT
user-set. DHCPScope/DHCPReservation derive it from their prefix/address; the
child models (Pool/Exclusion/Lease) inherit it from their scope; the PD models
hard-set IPv6. That derivation runs in ``clean()``/``save()`` -- so a caller that
uses ``bulk_create`` (which bypasses both) MUST set ``family`` explicitly, or the
rows land at the ``IPV4`` field default and silently mis-classify. The SSoT
adapters write through ``objects.create()``/``save()``/``amend()`` and are safe.
"""

import ipaddress
from functools import cached_property

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import connection, models
from django.db.models import (
    BigIntegerField,
    Case,
    Count,
    ExpressionWrapper,
    F,
    FloatField,
    Func,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Cast, Coalesce, Greatest, Round
from nautobot.apps.constants import CHARFIELD_MAX_LENGTH
from nautobot.apps.models import OrganizationalModel, PrimaryModel, extras_features
from nautobot.core.models.managers import BaseManager
from nautobot.extras.models import StatusField
from nautobot.ipam.choices import IPAddressVersionChoices
from nautobot.ipam.fields import VarbinaryIPField

from nautobot_dhcp_models.bitemporal import (
    BITEMPORAL_ENABLED,
    BitemporalMixin,
    BitemporalQuerySet,
)
from nautobot_dhcp_models.choices import (
    DHCPAllocatorChoices,
    DHCPClientClassMatchTypeChoices,
    DHCPDdnsConflictModeChoices,
    DHCPDdnsReplaceClientNameChoices,
    DHCPIdentifierTypeChoices,
    DHCPLeaseStateChoices,
    DHCPLeaseTypeChoices,
    DHCPOptionDataTypeChoices,
    DHCPRedundancyModeChoices,
    DHCPRedundancyRoleChoices,
    DHCPReservationTypeChoices,
    DHCPScopeStateChoices,
    DHCPVendorChoices,
)

IPV4 = IPAddressVersionChoices.VERSION_4
IPV6 = IPAddressVersionChoices.VERSION_6

# Utilization percent at/above which a scope is flagged "near capacity". Mirrored
# by the utilization_graph danger band and the tables.py near-full badge.
NEAR_FULL_THRESHOLD = 90

# Identifier types valid for a DHCPv6 reservation (no MS client-id/circuit-id).
V6_RESERVATION_IDENTIFIERS = (
    DHCPIdentifierTypeChoices.DUID,
    DHCPIdentifierTypeChoices.FLEX_ID,
    DHCPIdentifierTypeChoices.HW_ADDRESS,
)
# Prefix-length bounds: an IPv6 prefix is 0-128 bits.
PREFIX_LENGTH_VALIDATORS = [MinValueValidator(0), MaxValueValidator(128)]


def _ip_family(value):
    """Return 4 or 6 for an IP literal/value, or None if empty/unparseable.

    Used by clean() methods to confirm a raw (VarbinaryIP) address agrees with
    its scope's family. Tolerant: an unparseable value returns None so the family
    check is skipped rather than masking the real field-validation error.
    """
    if value in (None, ""):
        return None
    try:
        return ipaddress.ip_address(str(value)).version
    except ValueError:
        return None


def _validate_excluded_prefix(obj, base_length):
    """Shared RFC 6603 excluded-prefix checks for the PD pool + PD reservation.

    The pair must be set together (a length with no base, or vice versa, is
    meaningless), and an excluded prefix only makes sense if it is *more specific*
    than the delegation it is carved out of (its length must exceed ``base_length``).
    """
    has_prefix = bool(obj.excluded_prefix)
    has_len = obj.excluded_prefix_length is not None
    if has_prefix != has_len:
        raise ValidationError(
            {"excluded_prefix": "Set both excluded_prefix and excluded_prefix_length together, or neither."}
        )
    if has_len and base_length is not None and obj.excluded_prefix_length <= base_length:
        raise ValidationError(
            {"excluded_prefix_length": f"Excluded prefix must be more specific than the delegation (> {base_length})."}
        )


# Lease-time bounds (seconds): RFC 2131 uses a 32-bit unsigned field.
LEASE_TIME_VALIDATORS = [MinValueValidator(1), MaxValueValidator(4294967295)]

COMMON_EXTRAS = (
    "custom_fields",
    "custom_links",
    "custom_validators",
    "export_templates",
    "graphql",
    "relationships",
    "webhooks",
)


class VendorContextMixin(models.Model):
    """Two JSON escape hatches so a vendor config round-trips without loss.

    - ``user_context`` maps 1:1 to a vendor's explicit metadata field (ISC Kea's
      ``user-context``); also a handy place for operator-attached annotations.
    - ``extra`` is a passthrough bucket for config keys this app does not yet
      model as first-class columns. A source adapter dumps the keys it didn't
      consume here; the exporter spreads them back into the emitted element (only
      filling gaps, never overriding a modeled field). This keeps a sync lossless
      while the normalized columns still drive the cross-vendor diff.

    Abstract; mixed into the config-bearing models. Both default to ``{}`` and are
    safe on MySQL (JSONField is supported on both backends).
    """

    user_context = models.JSONField(
        blank=True,
        default=dict,
        help_text="Vendor metadata (Kea 'user-context'); arbitrary JSON.",
    )
    extra = models.JSONField(
        blank=True,
        default=dict,
        help_text="Unmodeled vendor config keys, preserved verbatim for lossless round-trip.",
    )

    class Meta:
        abstract = True


# ---------------------------------------------------------------------------
# Infrastructure / catalog (NOT bitemporal)
# ---------------------------------------------------------------------------


@extras_features(*COMMON_EXTRAS, "statuses")
class DHCPServer(VendorContextMixin, PrimaryModel):
    """A DHCP server instance (Microsoft AD DHCP, ISC Kea, ISC dhcpd, dnsmasq, ...).

    Infrastructure, not a synced fact -- declared/discovered once and edited in
    place, so it is intentionally non-bitemporal. The per-config beliefs live on
    the scopes/pools/reservations this server owns.
    """

    natural_key_field_names = ("name",)

    name = models.CharField(max_length=CHARFIELD_MAX_LENGTH, unique=True, help_text="Server name or FQDN.")
    vendor = models.CharField(
        max_length=20,
        choices=DHCPVendorChoices,
        default=DHCPVendorChoices.MICROSOFT,
        db_index=True,
        help_text="DHCP server implementation.",
    )
    device = models.ForeignKey(
        to="dcim.Device",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="dhcp_servers",
        help_text="Nautobot Device running this DHCP server.",
    )
    ip_address = models.ForeignKey(
        to="ipam.IPAddress",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="dhcp_servers",
        verbose_name="IP Address",
        help_text="Management or service IP of the DHCP server.",
    )
    status = StatusField(
        null=False,
        on_delete=models.PROTECT,
        to="extras.status",
        help_text="Operational status of the DHCP server.",
    )
    tenant = models.ForeignKey(
        to="tenancy.Tenant",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="dhcp_servers",
    )
    # Capture-only server-level attributes (vendor-specific, informational).
    ad_authorized = models.BooleanField(
        null=True,
        blank=True,
        verbose_name="AD authorized",
        help_text="Microsoft only: server is authorized in Active Directory.",
    )
    match_client_id_default = models.BooleanField(null=True, blank=True)
    authoritative_default = models.BooleanField(null=True, blank=True)
    # Daemon-level settings promoted from the config blob for queryability + diffing.
    # Vendor-neutral: every DHCP server has a DNS-update target, a set of serviced
    # interfaces, and an order in which it matches client identifiers to reservations.
    # Kea-specific tuning with no cross-vendor analog (lease/host DB backends,
    # expired-leases-processing, multi-threading, hooks) stays in the ``extra``
    # passthrough, which already round-trips it losslessly.
    ddns_enabled = models.BooleanField(
        null=True,
        blank=True,
        help_text="Server performs dynamic DNS updates (Kea dhcp-ddns enable-updates).",
    )
    ddns_server_ip = models.CharField(
        max_length=CHARFIELD_MAX_LENGTH,
        blank=True,
        help_text="Address of the DNS-update server the per-scope ddns_* updates are sent to (Kea dhcp-ddns server-ip).",
    )
    ddns_server_port = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MaxValueValidator(65535)],
        help_text="Port of the DNS-update server (Kea dhcp-ddns server-port).",
    )
    listen_interfaces = models.JSONField(
        blank=True,
        default=list,
        help_text="Interfaces the daemon services (Kea interfaces-config interfaces).",
    )
    host_identifier_priority = models.JSONField(
        blank=True,
        default=list,
        help_text="Ordered identifier types used to match host reservations (Kea host-reservation-identifiers).",
    )
    description = models.TextField(blank=True)

    class Meta:
        verbose_name = "DHCP Server"
        verbose_name_plural = "DHCP Servers"
        ordering = ("name",)

    def __str__(self):
        return self.name

    # --- Server-wide capacity rollups (at-a-glance panel) --------------------
    # One SQL aggregate over this server's scopes via the with_utilization()
    # annotation, so a server with hundreds of scopes rolls up in a single query
    # instead of a Python walk. IPv6 / pool-less scopes contribute NULL capacity
    # and are ignored by Sum/Count, matching DHCPScope.utilization's contract.

    @cached_property
    def scope_rollup(self):
        """Aggregate scope_count / pool_capacity / active_leases / near_full for this server."""
        return (
            DHCPScope.objects.filter(server=self)
            .with_utilization()
            .aggregate(
                scope_count=Count("pk"),
                pool_capacity=Coalesce(Sum("pool_capacity_anno"), Value(0)),
                active_leases=Coalesce(Sum("active_leases_anno"), Value(0)),
                near_full=Count("pk", filter=Q(utilization_anno__gte=NEAR_FULL_THRESHOLD)),
            )
        )

    @property
    def overall_utilization(self):
        """Server-wide active-leases-over-capacity percent, or None when no IPv4 pool."""
        rollup = self.scope_rollup
        if not rollup["pool_capacity"]:
            return None
        return round(rollup["active_leases"] / rollup["pool_capacity"] * 100, 1)

    @property
    def scope_capacity_display(self):
        """Human-readable server capacity line, e.g. '31.2% (1,204 / 3,858 addresses)'."""
        if self.overall_utilization is None:
            return "No IPv4 pools defined"
        rollup = self.scope_rollup
        return f"{self.overall_utilization}% ({rollup['active_leases']:,} / {rollup['pool_capacity']:,} addresses)"

    @property
    def near_full_scope_count(self):
        """Number of this server's scopes at or above NEAR_FULL_THRESHOLD."""
        return self.scope_rollup["near_full"]

    @property
    def near_full_scope_display(self):
        """Readable near-full rollup for the capacity panel."""
        n = self.near_full_scope_count
        if n:
            return f"{n} scope(s) at or above {NEAR_FULL_THRESHOLD}%"
        return f"All scopes below {NEAR_FULL_THRESHOLD}%"


@extras_features("custom_fields", "custom_validators", "export_templates", "graphql", "relationships", "webhooks")
class DHCPOptionDefinition(OrganizationalModel):
    """Catalog of (custom) option codes -- MS option definitions / Kea option-def.

    Reference data keyed by ``(space, code)``; not bitemporal.
    """

    natural_key_field_names = ("space", "code")

    code = models.PositiveSmallIntegerField(help_text="Numeric option code (0-255 for dhcp4).")
    name = models.CharField(max_length=CHARFIELD_MAX_LENGTH, help_text="Human/Kea option name.")
    space = models.CharField(
        max_length=CHARFIELD_MAX_LENGTH,
        default="dhcp4",
        help_text="Option space (e.g. dhcp4, vendor-encapsulated-options, custom vendor space).",
    )
    data_type = models.CharField(
        max_length=20,
        choices=DHCPOptionDataTypeChoices,
        default=DHCPOptionDataTypeChoices.STRING,
    )
    array = models.BooleanField(default=False, help_text="Value is an array of data_type.")
    record_types = models.CharField(
        max_length=CHARFIELD_MAX_LENGTH,
        blank=True,
        help_text="Comma-separated field types when data_type is 'record'.",
    )
    encapsulate = models.CharField(
        max_length=CHARFIELD_MAX_LENGTH,
        blank=True,
        help_text="Option space this option encapsulates (Kea).",
    )
    description = models.TextField(blank=True)

    class Meta:
        verbose_name = "DHCP Option Definition"
        verbose_name_plural = "DHCP Option Definitions"
        ordering = ("space", "code")
        unique_together = [["space", "code"]]

    def __str__(self):
        return f"{self.space}/{self.code} ({self.name})"


@extras_features(*COMMON_EXTRAS)
class DHCPRedundancyGroup(PrimaryModel):
    """A vendor-neutral DHCP server redundancy / failover relationship.

    The shared abstraction over Microsoft DHCP Failover, ISC Kea High
    Availability, and ISC dhcpd failover: a named relationship between two or
    more servers (its members) that share a set of scopes, with a ``mode`` and
    some protocol tuning. The tuning fields are vendor-specific and nullable --
    each vendor's adapter populates only the subset it uses. Not bitemporal: like
    ``DHCPServer`` it is declared/discovered infrastructure, not a per-subnet
    fact, so FKs to it stay stable across scope amends.
    """

    natural_key_field_names = ("name",)

    name = models.CharField(max_length=CHARFIELD_MAX_LENGTH, unique=True, help_text="Relationship name.")
    mode = models.CharField(
        max_length=16,
        choices=DHCPRedundancyModeChoices,
        default=DHCPRedundancyModeChoices.HOT_STANDBY,
        db_index=True,
    )
    mclt = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="MCLT",
        help_text="Max client lead time (seconds). Microsoft / ISC dhcpd.",
    )
    load_balance_percent = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Primary server's share in load-balance mode (percent). Microsoft / ISC dhcpd split.",
    )
    max_response_delay = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Max peer response delay before failover (ms). Kea / ISC dhcpd.",
    )
    max_unacked_clients = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Unacked clients tolerated before declaring the peer down. Kea / ISC dhcpd.",
    )
    heartbeat_delay = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Heartbeat interval (ms). Kea.",
    )
    state_switch_interval = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Auto state-switchover interval (seconds). Microsoft.",
    )
    enabled = models.BooleanField(default=True)
    description = models.TextField(blank=True)

    class Meta:
        verbose_name = "DHCP Redundancy Group"
        verbose_name_plural = "DHCP Redundancy Groups"
        ordering = ("name",)

    def __str__(self):
        return self.name


@extras_features(*COMMON_EXTRAS)
class DHCPRedundancyGroupMember(PrimaryModel):
    """One server's participation (role + peer endpoint) in a redundancy group."""

    natural_key_field_names = ("group", "server")

    group = models.ForeignKey(to=DHCPRedundancyGroup, on_delete=models.CASCADE, related_name="members")
    server = models.ForeignKey(to=DHCPServer, on_delete=models.PROTECT, related_name="redundancy_memberships")
    role = models.CharField(
        max_length=16,
        choices=DHCPRedundancyRoleChoices,
        default=DHCPRedundancyRoleChoices.PRIMARY,
        db_index=True,
    )
    url = models.CharField(
        max_length=CHARFIELD_MAX_LENGTH,
        blank=True,
        help_text="Peer communication endpoint (Kea 'url' / partner address:port).",
    )
    description = models.TextField(blank=True)

    class Meta:
        verbose_name = "DHCP Redundancy Group Member"
        verbose_name_plural = "DHCP Redundancy Group Members"
        ordering = ("group", "server")
        unique_together = [["group", "server"]]

    def __str__(self):
        return f"{self.server} ({self.role}) in {self.group}"


# ---------------------------------------------------------------------------
# Bitemporal config models
# ---------------------------------------------------------------------------


@extras_features(*COMMON_EXTRAS)
class DHCPClientClass(VendorContextMixin, BitemporalMixin, PrimaryModel):
    """Client classification -- Kea client-class / MS DHCP policy + vendor/user class."""

    natural_key_field_names = ("server", "name")

    server = models.ForeignKey(to=DHCPServer, on_delete=models.PROTECT, related_name="client_classes")
    name = models.CharField(max_length=CHARFIELD_MAX_LENGTH, help_text="Class/policy name.")
    match_type = models.CharField(
        max_length=20,
        choices=DHCPClientClassMatchTypeChoices,
        default=DHCPClientClassMatchTypeChoices.EXPRESSION,
    )
    test_expression = models.TextField(blank=True, help_text="Kea 'test' expression.")
    conditions = models.JSONField(
        blank=True,
        default=list,
        help_text="Microsoft policy conditions: list of {field, operator, value}.",
    )
    next_server = models.GenericIPAddressField(protocol="IPv4", null=True, blank=True)
    server_hostname = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True)
    boot_file_name = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True)
    valid_lifetime = models.PositiveIntegerField(null=True, blank=True, validators=LEASE_TIME_VALIDATORS)
    only_if_required = models.BooleanField(default=False, help_text="Kea: evaluate only when required.")
    processing_order = models.PositiveIntegerField(null=True, blank=True, help_text="Microsoft policy order.")
    enabled = models.BooleanField(default=True)
    description = models.TextField(blank=True)

    class Meta:
        if not BITEMPORAL_ENABLED:
            unique_together = [["server", "name"]]
        verbose_name = "DHCP Client Class"
        verbose_name_plural = "DHCP Client Classes"
        ordering = ("server", "name")

    def __str__(self):
        return f"{self.name} @ {self.server}"


@extras_features(*COMMON_EXTRAS)
class DHCPSharedNetwork(VendorContextMixin, BitemporalMixin, PrimaryModel):
    """Grouping of subnets on one physical link -- Kea shared-network / MS superscope."""

    natural_key_field_names = ("server", "name")
    # Amending a shared network rotates its pk; re-parent member scopes onto the
    # successor belief (see BitemporalMixin._reparent_amend_children).
    _amend_child_relations = ("scopes",)

    server = models.ForeignKey(to=DHCPServer, on_delete=models.PROTECT, related_name="shared_networks")
    name = models.CharField(max_length=CHARFIELD_MAX_LENGTH, help_text="Shared-network / superscope name.")
    client_class = models.ForeignKey(
        to="DHCPClientClass",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="shared_networks",
    )
    # Settings Kea member subnets inherit (Microsoft superscopes have no inheritance).
    # These mirror the per-scope operational fields so a Kea shared-network's own
    # relay/interface/allocator/lifetime settings round-trip with parity; a member
    # subnet that omits a key inherits the shared-network's value at runtime.
    min_lease_time = models.PositiveIntegerField(null=True, blank=True, validators=LEASE_TIME_VALIDATORS)
    default_lease_time = models.PositiveIntegerField(null=True, blank=True, validators=LEASE_TIME_VALIDATORS)
    max_lease_time = models.PositiveIntegerField(null=True, blank=True, validators=LEASE_TIME_VALIDATORS)
    renew_timer = models.PositiveIntegerField(null=True, blank=True, help_text="T1 (seconds).")
    rebind_timer = models.PositiveIntegerField(null=True, blank=True, help_text="T2 (seconds).")
    min_preferred_lifetime = models.PositiveIntegerField(null=True, blank=True, validators=LEASE_TIME_VALIDATORS)
    preferred_lifetime = models.PositiveIntegerField(null=True, blank=True, validators=LEASE_TIME_VALIDATORS)
    max_preferred_lifetime = models.PositiveIntegerField(null=True, blank=True, validators=LEASE_TIME_VALIDATORS)
    match_client_id = models.BooleanField(null=True, blank=True)
    authoritative = models.BooleanField(null=True, blank=True)
    rapid_commit = models.BooleanField(null=True, blank=True, help_text="DHCPv6 rapid-commit for member subnets.")
    # DHCPv6 subnet selection applied to the whole shared-network.
    relay_addresses = models.JSONField(
        blank=True,
        default=list,
        help_text="Kea 'relay' ip-addresses selecting this shared-network.",
    )
    interface = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True, help_text="Kea 'interface'.")
    interface_id = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True, help_text="Kea 'interface-id'.")
    allocator = models.CharField(max_length=16, choices=DHCPAllocatorChoices, blank=True)
    pd_allocator = models.CharField(max_length=16, choices=DHCPAllocatorChoices, blank=True)
    reservations_in_subnet = models.BooleanField(null=True, blank=True)
    reservations_out_of_pool = models.BooleanField(null=True, blank=True)
    description = models.TextField(blank=True)

    require_client_classes = models.JSONField(
        blank=True,
        default=list,
        help_text="Classes to additionally evaluate (Kea require-client-classes / evaluate-additional-classes).",
    )

    class Meta:
        if not BITEMPORAL_ENABLED:
            unique_together = [["server", "name"]]
        verbose_name = "DHCP Shared Network"
        verbose_name_plural = "DHCP Shared Networks"
        ordering = ("server", "name")

    def __str__(self):
        return f"{self.name} @ {self.server}"


# --- SQL-side utilization annotation helpers -------------------------------
# VarbinaryIPField stores addresses as Postgres ``bytea`` -- 4 bytes for IPv4,
# 16 for IPv6. These build the same capacity/utilization figures the DHCPScope
# Python properties compute, but in SQL so a list view annotates them in one
# query instead of firing per-row property lookups. Only IPv4 (4-byte) rows are
# well-defined here; IPv6 and pool-less scopes annotate NULL by design.


def _ipv4_bytea_to_int(field_name):
    """Big-endian 4-byte ``bytea`` IPv4 address -> integer expression.

    The high byte is cast to ``bigint`` BEFORE the ``* 16777216`` shift; left in
    ``int4`` it overflows Postgres' signed 32-bit integer for any first octet
    above 127 (``NumericValueOutOfRange``).
    """

    def octet(i):
        return Cast(
            Func(F(field_name), Value(i), function="get_byte", output_field=BigIntegerField()),
            BigIntegerField(),
        )

    return octet(0) * Value(16777216) + octet(1) * Value(65536) + octet(2) * Value(256) + octet(3)


def _ipv4_range_size_expr():
    """Inclusive address count of a (start_address, end_address) IPv4 range."""
    return ExpressionWrapper(
        _ipv4_bytea_to_int("end_address") - _ipv4_bytea_to_int("start_address") + Value(1),
        output_field=BigIntegerField(),
    )


def _ipv4_range_sum_subquery(model):
    """Per-scope Sum of IPv4 range sizes for a start/end-address child model.

    ``model.objects`` carries the bitemporal current-belief filter, matching the
    reverse-relation traversal the Python properties use. Only 4-byte rows are
    summed; a v6 scope's pools contribute nothing here (the scope-level Case
    gates the whole result to NULL anyway).
    """
    return Subquery(
        model.objects.filter(scope=OuterRef("pk"))
        .annotate(_addr_len=Func(F("start_address"), function="length", output_field=BigIntegerField()))
        .filter(_addr_len=4)
        .values("scope")
        .annotate(_total=Sum(_ipv4_range_size_expr()))
        .values("_total"),
        output_field=BigIntegerField(),
    )


class DHCPScopeQuerySet(BitemporalQuerySet):
    """Scope queryset with the SQL-side operational-rollup annotation."""

    def with_utilization(self):
        """Annotate ``active_leases_anno``, ``pool_capacity_anno``, ``utilization_anno``.

        Mirrors the ``DHCPScope.active_lease_count`` / ``pool_capacity`` /
        ``utilization`` properties in SQL:

        - ``active_leases_anno`` -- count of current ACTIVE leases (0 if none).
        - ``pool_capacity_anno`` -- sum of pool sizes minus exclusion sizes,
          clamped at 0; NULL for IPv6 scopes (only IPv4 is computed in SQL).
        - ``utilization_anno``   -- ``round(active / capacity * 100, 1)``, or
          NULL when capacity is 0 / undefined (no pool) or the scope is IPv6.

        The capacity math uses Postgres ``get_byte``/``length``; on any other
        backend annotate all three columns NULL so sort/filter/rollup paths still
        find the fields instead of raising.
        """
        if connection.vendor != "postgresql":
            return self.annotate(
                active_leases_anno=Value(None, output_field=BigIntegerField()),
                pool_capacity_anno=Value(None, output_field=BigIntegerField()),
                utilization_anno=Value(None, output_field=FloatField()),
            )
        active_leases = Subquery(
            DHCPLease.objects.filter(scope=OuterRef("pk"), lease_state=DHCPLeaseStateChoices.ACTIVE)
            .values("scope")
            .annotate(_n=Count("pk"))
            .values("_n"),
            output_field=BigIntegerField(),
        )
        capacity = Greatest(
            Coalesce(_ipv4_range_sum_subquery(DHCPPool), Value(0))
            - Coalesce(_ipv4_range_sum_subquery(DHCPExclusion), Value(0)),
            Value(0),
            output_field=BigIntegerField(),
        )
        return self.annotate(
            active_leases_anno=Coalesce(active_leases, Value(0)),
            pool_capacity_anno=Case(
                When(family=IPV4, then=capacity),
                default=Value(None),
                output_field=BigIntegerField(),
            ),
        ).annotate(
            utilization_anno=Case(
                When(
                    Q(family=IPV4) & Q(pool_capacity_anno__gt=0),
                    then=Round(
                        Cast(F("active_leases_anno") * Value(100.0), FloatField())
                        / Cast(F("pool_capacity_anno"), FloatField()),
                        1,
                    ),
                ),
                default=Value(None),
                output_field=FloatField(),
            )
        )


class DHCPScopeManager(BaseManager.from_queryset(DHCPScopeQuerySet)):
    """Default manager: current-belief scopes plus ``with_utilization()``."""

    def get_queryset(self):
        """Return only current-belief rows (open ``recorded_during``) on Postgres."""
        qs = super().get_queryset()
        if BITEMPORAL_ENABLED:
            return qs.filter(recorded_during__upper_inf=True)
        return qs


class DHCPScopeAllVersionsManager(BaseManager.from_queryset(DHCPScopeQuerySet)):
    """Every belief row, with ``with_utilization()`` available too."""


@extras_features(*COMMON_EXTRAS)
class DHCPScope(VendorContextMixin, BitemporalMixin, PrimaryModel):
    """A DHCP scope/subnet -- Kea subnet4 / MS scope. The central model.

    Identity is ``(server, prefix)`` so the same subnet served by two vendors
    (e.g. during an MS->Kea migration) is two diffable rows.
    """

    natural_key_field_names = ("server", "prefix")
    # Children FK a scope belief-row pk; amend() rotates that pk, so re-parent them
    # onto the successor belief (see BitemporalMixin._reparent_amend_children).
    _amend_child_relations = (
        "pools",
        "exclusions",
        "reservations",
        "options",
        "leases",
        "pd_pools",
        "delegated_prefix_reservations",
    )

    server = models.ForeignKey(to=DHCPServer, on_delete=models.PROTECT, related_name="scopes")
    prefix = models.ForeignKey(
        to="ipam.Prefix",
        on_delete=models.PROTECT,
        related_name="dhcp_scopes",
        help_text="IPAM Prefix this scope serves.",
    )
    shared_network = models.ForeignKey(
        to="DHCPSharedNetwork",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="scopes",
    )
    redundancy_group = models.ForeignKey(
        to="DHCPRedundancyGroup",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="scopes",
        help_text="Failover / HA relationship protecting this scope.",
    )
    name = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True, help_text="Vendor scope name.")
    state = models.CharField(
        max_length=16,
        choices=DHCPScopeStateChoices,
        default=DHCPScopeStateChoices.ENABLED,
        db_index=True,
    )
    family = models.PositiveSmallIntegerField(
        default=IPV4,
        editable=False,
        db_index=True,
        help_text="IP family (4 or 6), derived from the prefix.",
    )
    # Lease timers. The valid triplet (min/default/max) and the v6 preferred
    # triplet (min/preferred/max) map to Kea's min-/max-valid-lifetime and
    # min-/max-preferred-lifetime; the min/max bounds are nullable (Microsoft has
    # only the single lease duration, so its adapter leaves them unset).
    min_lease_time = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=LEASE_TIME_VALIDATORS,
        help_text="Minimum valid lease lifetime (seconds). Kea min-valid-lifetime.",
    )
    default_lease_time = models.PositiveIntegerField(
        default=86400,
        validators=LEASE_TIME_VALIDATORS,
        help_text="Default/valid lease lifetime (seconds). Kea valid-lifetime.",
    )
    max_lease_time = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=LEASE_TIME_VALIDATORS,
        help_text="Maximum valid lease lifetime (seconds). Kea max-valid-lifetime.",
    )
    renew_timer = models.PositiveIntegerField(null=True, blank=True, help_text="T1 (seconds).")
    rebind_timer = models.PositiveIntegerField(null=True, blank=True, help_text="T2 (seconds).")
    min_preferred_lifetime = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=LEASE_TIME_VALIDATORS,
        help_text="DHCPv6 minimum preferred lifetime (seconds). Kea min-preferred-lifetime.",
    )
    preferred_lifetime = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=LEASE_TIME_VALIDATORS,
        help_text="DHCPv6 preferred lifetime (seconds); the address/prefix is preferred until this elapses.",
    )
    max_preferred_lifetime = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=LEASE_TIME_VALIDATORS,
        help_text="DHCPv6 maximum preferred lifetime (seconds). Kea max-preferred-lifetime.",
    )
    # Selection / behavior.
    match_client_id = models.BooleanField(null=True, blank=True)
    authoritative = models.BooleanField(null=True, blank=True)
    rapid_commit = models.BooleanField(
        null=True,
        blank=True,
        help_text="DHCPv6 2-message (Solicit/Reply) rapid-commit exchange.",
    )
    # DHCPv6 subnet selection -- how a relayed/PD request reaches this subnet.
    relay_addresses = models.JSONField(
        blank=True,
        default=list,
        help_text="Kea subnet 'relay' ip-addresses: list of relay agent addresses that select this subnet.",
    )
    interface = models.CharField(
        max_length=CHARFIELD_MAX_LENGTH,
        blank=True,
        help_text="Server interface this subnet is reachable on (Kea 'interface'; directly-connected clients).",
    )
    interface_id = models.CharField(
        max_length=CHARFIELD_MAX_LENGTH,
        blank=True,
        help_text="DHCPv6 interface-id (option 18) selecting this subnet for relayed traffic (Kea 'interface-id').",
    )
    # Allocation strategy (Kea allocator / pd-allocator).
    allocator = models.CharField(
        max_length=16,
        choices=DHCPAllocatorChoices,
        blank=True,
        help_text="Address allocation strategy (Kea 'allocator').",
    )
    pd_allocator = models.CharField(
        max_length=16,
        choices=DHCPAllocatorChoices,
        blank=True,
        help_text="Prefix-delegation allocation strategy (Kea 'pd-allocator').",
    )
    # Reservation mode (controls whether in-subnet / out-of-pool reserved
    # addresses and prefixes are honored; required for out-of-pool PD reservations).
    reservations_in_subnet = models.BooleanField(
        null=True,
        blank=True,
        help_text="Honor host reservations for addresses/prefixes inside this subnet (Kea 'reservations-in-subnet').",
    )
    reservations_out_of_pool = models.BooleanField(
        null=True,
        blank=True,
        help_text="Reserved addresses/prefixes lie outside the dynamic pools (Kea 'reservations-out-of-pool').",
    )
    # PXE / boot.
    next_server = models.GenericIPAddressField(protocol="IPv4", null=True, blank=True, help_text="siaddr.")
    server_hostname = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True, help_text="sname.")
    boot_file_name = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True, help_text="file.")
    # DNS dynamic update (per-subnet ddns-* / MS scope DNS settings).
    ddns_send_updates = models.BooleanField(null=True, blank=True)
    ddns_override_client_update = models.BooleanField(null=True, blank=True)
    ddns_override_no_update = models.BooleanField(null=True, blank=True)
    ddns_qualifying_suffix = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True)
    ddns_generated_prefix = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True)
    ddns_replace_client_name = models.CharField(
        max_length=20,
        choices=DHCPDdnsReplaceClientNameChoices,
        blank=True,
    )
    ddns_conflict_resolution_mode = models.CharField(
        max_length=32,
        choices=DHCPDdnsConflictModeChoices,
        blank=True,
    )
    ddns_update_on_renew = models.BooleanField(
        null=True,
        blank=True,
        help_text="Re-send a DNS update on each lease renewal (Kea 'ddns-update-on-renew').",
    )
    ddns_ttl_percent = models.FloatField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="DNS record TTL as a fraction of the lease lifetime (Kea 'ddns-ttl-percent', e.g. 0.33).",
    )
    hostname_char_set = models.CharField(
        max_length=CHARFIELD_MAX_LENGTH,
        blank=True,
        help_text="Regex of characters to scrub from a client hostname (Kea 'hostname-char-set').",
    )
    hostname_char_replacement = models.CharField(
        max_length=CHARFIELD_MAX_LENGTH,
        blank=True,
        help_text="Replacement for scrubbed hostname characters (Kea 'hostname-char-replacement').",
    )
    tenant = models.ForeignKey(
        to="tenancy.Tenant",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="dhcp_scopes",
    )
    description = models.TextField(blank=True)

    require_client_classes = models.JSONField(
        blank=True,
        default=list,
        help_text="Classes to additionally evaluate (Kea require-client-classes / evaluate-additional-classes).",
    )

    objects = DHCPScopeManager()
    all_versions = DHCPScopeAllVersionsManager()

    class Meta:
        if not BITEMPORAL_ENABLED:
            unique_together = [["server", "prefix"]]
        verbose_name = "DHCP Scope"
        verbose_name_plural = "DHCP Scopes"
        ordering = ("server", "prefix")

    def __str__(self):
        return f"{self.name or self.prefix} @ {self.server}"

    def clean(self):
        """Derive the family discriminator and soft-validate family-specific fields."""
        super().clean()
        if self.prefix_id is None:
            return
        self.family = self.prefix.ip_version
        if self.family == IPV6:
            # BOOTP/PXE siaddr/sname/file are DHCPv4-only; v6 network boot uses
            # option 59 (Boot File URL), carried as a DHCPOption, not these columns.
            v4_only = {
                "next_server": self.next_server,
                "server_hostname": self.server_hostname,
                "boot_file_name": self.boot_file_name,
            }
            offenders = [name for name, value in v4_only.items() if value]
            if offenders:
                raise ValidationError(
                    {name: "Not applicable to an IPv6 scope (DHCPv4 BOOTP/PXE field)." for name in offenders}
                )

    def save(self, *args, **kwargs):
        """Ensure model validation runs on direct ORM writes (mirrors ARecord)."""
        self.clean()
        return super().save(*args, **kwargs)

    # --- Operational rollups (capacity / utilization / lease health) ---------
    # Computed on demand. For list views, prefetch ``pools``/``exclusions`` and
    # annotate the lease counts so these don't fire a query per row.

    @staticmethod
    def _range_size(ranges):
        """Total inclusive address count across a list of (start, end) IP pairs."""
        total = 0
        for start, end in ranges:
            try:
                total += int(ipaddress.ip_address(str(end))) - int(ipaddress.ip_address(str(start))) + 1
            except ValueError:
                continue
        return total

    @property
    def pool_capacity(self):
        """Dynamically-assignable address count: pool ranges minus exclusions.

        The denominator for utilization. Exclusions normally carve out of the pool
        (MS scope range with reserved gaps), so subtracting their size is a good
        estimate; clamped at zero in case exclusions reach beyond the pools.
        """
        pools = self._range_size((p.start_address, p.end_address) for p in self.pools.all())
        excluded = self._range_size((e.start_address, e.end_address) for e in self.exclusions.all())
        return max(pools - excluded, 0)

    @property
    def active_lease_count(self):
        """Count of current ACTIVE leases (uses an annotation when present)."""
        annotated = getattr(self, "_active_lease_count", None)
        if annotated is not None:
            return annotated
        return self.leases.filter(lease_state=DHCPLeaseStateChoices.ACTIVE).count()

    @property
    def utilization(self):
        """Active leases as a percentage of pool capacity (0-100), or None if no pool."""
        capacity = self.pool_capacity
        if not capacity:
            return None
        return round(self.active_lease_count / capacity * 100, 1)

    @property
    def lease_state_counts(self):
        """Map of lease_state -> count for this scope's current leases."""
        from django.db.models import Count

        return {row["lease_state"]: row["n"] for row in self.leases.values("lease_state").annotate(n=Count("pk"))}

    def get_utilization(self):
        """Return active-leases-over-capacity as Nautobot's UtilizationData namedtuple.

        Drives the same ``{% utilization_graph %}`` bar IPAM prefixes use, so the
        scope list and detail show a familiar capacity widget.
        """
        from nautobot.core.utils.data import UtilizationData

        return UtilizationData(numerator=self.active_lease_count, denominator=self.pool_capacity)

    @property
    def utilization_display(self):
        """Human-readable capacity line for the detail page, e.g. '12.3% (471 / 3838)'."""
        capacity = self.pool_capacity
        if not capacity:
            return "No pool defined"
        return f"{self.utilization}% ({self.active_lease_count} / {capacity})"

    @property
    def lease_health_summary(self):
        """Readable lease-state rollup, e.g. '471 active, 12 expired, 3 declined'."""
        counts = self.lease_state_counts
        if not counts:
            return "No leases"
        # Show active first, then the rest by descending count.
        ordered = sorted(counts.items(), key=lambda kv: (kv[0] != DHCPLeaseStateChoices.ACTIVE, -kv[1]))
        return ", ".join(f"{n} {state}" for state, n in ordered)


@extras_features(*COMMON_EXTRAS)
class DHCPPool(VendorContextMixin, BitemporalMixin, PrimaryModel):
    """An address range within a scope that hands out dynamic leases (Kea pool)."""

    natural_key_field_names = ("scope", "start_address", "end_address")

    scope = models.ForeignKey(to=DHCPScope, on_delete=models.PROTECT, related_name="pools")
    # Vendor-authoritative raw addresses -- always populated, never blocked by IPAM.
    # These fully capture the pool range; this Nautobot build has no ipam.IPRange
    # model to link to (it was assumed in the original design but isn't present in
    # 3.0). If a future Nautobot ships IPRange, a nullable FK can be added back.
    start_address = VarbinaryIPField(db_index=True, help_text="First address of the pool.")
    end_address = VarbinaryIPField(db_index=True, help_text="Last address of the pool.")
    client_class = models.ForeignKey(
        to="DHCPClientClass",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pools",
        help_text="Restrict this pool to a client class.",
    )
    family = models.PositiveSmallIntegerField(default=IPV4, editable=False, db_index=True)
    bootp_enabled = models.BooleanField(null=True, blank=True, help_text="Microsoft: BOOTP allowed in this range.")
    description = models.TextField(blank=True)

    require_client_classes = models.JSONField(
        blank=True,
        default=list,
        help_text="Classes to additionally evaluate (Kea require-client-classes / evaluate-additional-classes).",
    )

    class Meta:
        if not BITEMPORAL_ENABLED:
            unique_together = [["scope", "start_address", "end_address"]]
        verbose_name = "DHCP Pool"
        verbose_name_plural = "DHCP Pools"
        ordering = ("scope", "start_address")

    def __str__(self):
        return f"{self.start_address} - {self.end_address}"

    def clean(self):
        """Inherit family from the scope and confirm the addresses match it."""
        super().clean()
        if self.scope_id is None:
            return
        self.family = self.scope.family
        for field in ("start_address", "end_address"):
            fam = _ip_family(getattr(self, field))
            if fam is not None and fam != self.scope.family:
                raise ValidationError({field: f"Address is IPv{fam} but the scope is IPv{self.scope.family}."})

    def save(self, *args, **kwargs):
        """Validate (incl. family inheritance) on direct ORM writes."""
        self.clean()
        return super().save(*args, **kwargs)


@extras_features(*COMMON_EXTRAS)
class DHCPExclusion(BitemporalMixin, PrimaryModel):
    """An excluded address range inside a scope (MS exclusion / Kea pool gap)."""

    natural_key_field_names = ("scope", "start_address", "end_address")

    scope = models.ForeignKey(to=DHCPScope, on_delete=models.PROTECT, related_name="exclusions")
    start_address = VarbinaryIPField(db_index=True, help_text="First excluded address.")
    end_address = VarbinaryIPField(db_index=True, help_text="Last excluded address.")
    family = models.PositiveSmallIntegerField(default=IPV4, editable=False, db_index=True)
    description = models.TextField(blank=True)

    class Meta:
        if not BITEMPORAL_ENABLED:
            unique_together = [["scope", "start_address", "end_address"]]
        verbose_name = "DHCP Exclusion"
        verbose_name_plural = "DHCP Exclusions"
        ordering = ("scope", "start_address")

    def __str__(self):
        return f"exclude {self.start_address} - {self.end_address}"

    def clean(self):
        """Inherit family from the scope and confirm the addresses match it."""
        super().clean()
        if self.scope_id is None:
            return
        self.family = self.scope.family
        for field in ("start_address", "end_address"):
            fam = _ip_family(getattr(self, field))
            if fam is not None and fam != self.scope.family:
                raise ValidationError({field: f"Address is IPv{fam} but the scope is IPv{self.scope.family}."})

    def save(self, *args, **kwargs):
        """Validate (incl. family inheritance) on direct ORM writes."""
        self.clean()
        return super().save(*args, **kwargs)


@extras_features(*COMMON_EXTRAS)
class DHCPReservation(VendorContextMixin, BitemporalMixin, PrimaryModel):
    """A fixed IP<->identifier binding -- Kea host reservation / MS reservation."""

    natural_key_field_names = ("scope", "ip_address")

    scope = models.ForeignKey(to=DHCPScope, on_delete=models.PROTECT, related_name="reservations")
    ip_address = models.ForeignKey(
        to="ipam.IPAddress",
        on_delete=models.PROTECT,
        related_name="dhcp_reservations",
        verbose_name="IP Address",
        help_text="Reserved IPAM IPAddress.",
    )
    identifier_type = models.CharField(
        max_length=20,
        choices=DHCPIdentifierTypeChoices,
        default=DHCPIdentifierTypeChoices.HW_ADDRESS,
    )
    mac_address = models.CharField(max_length=17, blank=True, help_text="When identifier_type=hw-address.")
    client_id = models.CharField(
        max_length=255,
        blank=True,
        help_text="When identifier_type=client-id/flex-id/circuit-id.",
    )
    duid = models.CharField(
        max_length=255,
        blank=True,
        help_text="DHCPv6 DUID (identifier_type=duid). Kept distinct from client_id.",
    )
    hostname = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True)
    reservation_type = models.CharField(
        max_length=8,
        choices=DHCPReservationTypeChoices,
        default=DHCPReservationTypeChoices.DHCP,
        help_text="Microsoft supported-client type. Kea is DHCP-only.",
    )
    next_server = models.GenericIPAddressField(protocol="IPv4", null=True, blank=True)
    server_hostname = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True)
    boot_file_name = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True)
    family = models.PositiveSmallIntegerField(default=IPV4, editable=False, db_index=True)
    description = models.TextField(blank=True)

    client_classes = models.JSONField(
        blank=True,
        default=list,
        help_text="Client classes assigned to this host (Kea reservation client-classes).",
    )

    class Meta:
        if not BITEMPORAL_ENABLED:
            unique_together = [["scope", "ip_address"]]
        verbose_name = "DHCP Reservation"
        verbose_name_plural = "DHCP Reservations"
        ordering = ("scope", "ip_address")

    def __str__(self):
        return f"{self.ip_address} -> {self.mac_address or self.client_id}"

    def clean(self):
        """Derive the family discriminator and check the identifier type fits the family."""
        super().clean()
        if self.ip_address_id is None:
            return
        self.family = self.ip_address.ip_version
        # The reserved address must live in the scope it's reserved within.
        if self.scope_id is not None and self.scope.family != self.family:
            raise ValidationError(
                {"ip_address": f"Address is IPv{self.family} but the scope is IPv{self.scope.family}."}
            )
        if self.family == IPV6:
            if self.identifier_type not in V6_RESERVATION_IDENTIFIERS:
                raise ValidationError(
                    {"identifier_type": "An IPv6 reservation must be keyed by duid, flex-id, or hw-address."}
                )
            # siaddr/sname/file are DHCPv4 BOOTP/PXE only (v6 uses option 59).
            v4_only = {
                "next_server": self.next_server,
                "server_hostname": self.server_hostname,
                "boot_file_name": self.boot_file_name,
            }
            offenders = [name for name, value in v4_only.items() if value]
            if offenders:
                raise ValidationError(
                    {name: "Not applicable to an IPv6 reservation (DHCPv4 BOOTP/PXE field)." for name in offenders}
                )

    def save(self, *args, **kwargs):
        """Ensure model validation runs on direct ORM writes."""
        self.clean()
        return super().save(*args, **kwargs)


# Parent FKs a DHCPOption may attach to; exactly one is non-null per row.
DHCP_OPTION_PARENTS = ("server", "shared_network", "scope", "pool", "pd_pool", "reservation", "client_class")


def _exactly_one_option_parent_q():
    """Build the Q expression asserting exactly one parent FK is set."""
    q = models.Q()
    for parent in DHCP_OPTION_PARENTS:
        clause = {f"{other}__isnull": (other != parent) for other in DHCP_OPTION_PARENTS}
        q |= models.Q(**clause)
    return q


@extras_features("custom_fields", "custom_validators", "export_templates", "graphql", "relationships", "webhooks")
class DHCPOption(VendorContextMixin, BitemporalMixin, PrimaryModel):
    """An option value applied at one of six levels.

    Microsoft and Kea both attach options at server / shared-network / scope /
    pool / pd-pool / reservation / class scope. We model that as a single table
    with seven nullable parent FKs and an exactly-one-parent constraint, so
    options are queryable ("everywhere code 6 is set") and diffable across vendors.
    """

    natural_key_field_names = (*DHCP_OPTION_PARENTS, "option_definition")

    server = models.ForeignKey(to=DHCPServer, on_delete=models.PROTECT, null=True, blank=True, related_name="options")
    shared_network = models.ForeignKey(
        to="DHCPSharedNetwork", on_delete=models.PROTECT, null=True, blank=True, related_name="options"
    )
    scope = models.ForeignKey(to=DHCPScope, on_delete=models.PROTECT, null=True, blank=True, related_name="options")
    pool = models.ForeignKey(to=DHCPPool, on_delete=models.PROTECT, null=True, blank=True, related_name="options")
    pd_pool = models.ForeignKey(
        to="DHCPPrefixDelegationPool", on_delete=models.PROTECT, null=True, blank=True, related_name="options"
    )
    reservation = models.ForeignKey(
        to=DHCPReservation, on_delete=models.PROTECT, null=True, blank=True, related_name="options"
    )
    client_class = models.ForeignKey(
        to="DHCPClientClass", on_delete=models.PROTECT, null=True, blank=True, related_name="options"
    )
    option_definition = models.ForeignKey(
        to=DHCPOptionDefinition,
        on_delete=models.PROTECT,
        related_name="values",
        help_text="Which option this value is for.",
    )
    value = models.TextField(blank=True, help_text="Rendered option value (CSV per Kea option-data).")
    always_send = models.BooleanField(default=False)
    never_send = models.BooleanField(default=False)
    csv_format = models.BooleanField(default=True, help_text="Kea csv-format: value is comma-separated.")

    class Meta:
        verbose_name = "DHCP Option"
        verbose_name_plural = "DHCP Options"
        constraints = [
            models.CheckConstraint(
                check=_exactly_one_option_parent_q(),
                name="dhcpoption_exactly_one_parent",
            ),
        ]

    def __str__(self):
        return f"option {self.option_definition_id} on {self._parent() or '?'}"

    def _parent(self):
        """Return the single set parent instance, or None."""
        for field in DHCP_OPTION_PARENTS:
            value = getattr(self, field, None)
            if value is not None:
                return value
        return None

    @property
    def parent(self):
        """The object this option attaches to (server/scope/pool/...), or None.

        An option carries no meaning without its parent: the same code+value lives
        at many levels, so a flat list of options reads as duplicate rows. Surfacing
        the parent (and ``parent_level``) is what makes the list legible.
        """
        return self._parent()

    @property
    def parent_level(self):
        """The kind of parent this option attaches to, e.g. 'scope' or 'server'."""
        for field in DHCP_OPTION_PARENTS:
            if getattr(self, f"{field}_id", None) is not None:
                return field.replace("_", " ")
        return ""

    def clean(self):
        """Validate exactly one parent FK is set (friendly form-level error)."""
        super().clean()
        set_parents = [f for f in DHCP_OPTION_PARENTS if getattr(self, f"{f}_id", None) is not None]
        if len(set_parents) != 1:
            raise ValidationError(
                "A DHCP option must attach to exactly one parent "
                f"({', '.join(DHCP_OPTION_PARENTS)}); got {len(set_parents)}."
            )


# ---------------------------------------------------------------------------
# Bitemporal lease (operational/runtime, kept out of the config natural-key web)
# ---------------------------------------------------------------------------


class DHCPLeaseQuerySet(BitemporalQuerySet):
    """Bitemporal queryset with lease-specific helpers."""

    def for_wire_time(self, dt):
        """Rows whose wire-time window ``[starts, expires]`` contains ``dt``.

        Answers "who actually held this address at wire-time T", independent of
        when our sync observed it. Returns all beliefs; chain ``.current()`` or
        ``.as_of(T)`` to also scope by recording-time.
        """
        if not BITEMPORAL_ENABLED:
            return self
        return self.filter(valid_during__contains=dt)

    def active(self):
        """Only leases currently in the ACTIVE state."""
        return self.filter(lease_state=DHCPLeaseStateChoices.ACTIVE)


class DHCPLeaseManager(BaseManager.from_queryset(DHCPLeaseQuerySet)):
    """Default manager: current beliefs only, plus lease helpers."""

    def get_queryset(self):
        """Return only current-belief leases (open ``recorded_during``) on Postgres."""
        qs = super().get_queryset()
        if BITEMPORAL_ENABLED:
            return qs.filter(recorded_during__upper_inf=True)
        return qs


class DHCPLeaseAllVersionsManager(BaseManager.from_queryset(DHCPLeaseQuerySet)):
    """Every belief row, including superseded occupancies."""


@extras_features(*COMMON_EXTRAS)
class DHCPLease(VendorContextMixin, BitemporalMixin, PrimaryModel):
    """An observed DHCP lease.

    Bitemporal: ``valid_during`` is the lease's ``[starts, expires]`` wire-time
    window; ``recorded_during`` is when a sync run believed it. Natural key is
    ``(scope, ip_address)`` -- one current lease per address. A renewal of the
    same binding is an in-place ``save()`` (the window widens); a new holder is
    an ``.amend()`` (a fresh belief), so each address keeps a true occupancy
    timeline rather than one row per poll.

    ``ip_address`` is a raw value, NOT an ``ipam.IPAddress`` FK -- leases are
    high-volume and transient, and minting an IPAddress per lease would explode
    IPAM. ``ipam_ip_address`` is an optional best-effort link for operational
    cross-reference.
    """

    natural_key_field_names = ("scope", "ip_address")

    scope = models.ForeignKey(to=DHCPScope, on_delete=models.PROTECT, related_name="leases")
    ip_address = VarbinaryIPField(db_index=True, help_text="Leased address (raw, authoritative).")
    ipam_ip_address = models.ForeignKey(
        to="ipam.IPAddress",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="dhcp_leases",
        verbose_name="IPAM IP Address",
        help_text="Best-effort link to an IPAM IPAddress, if one exists.",
    )
    pool = models.ForeignKey(
        to=DHCPPool,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="leases",
        help_text="Pool this address belongs to (utilization).",
    )
    identifier_type = models.CharField(
        max_length=20,
        choices=DHCPIdentifierTypeChoices,
        default=DHCPIdentifierTypeChoices.HW_ADDRESS,
    )
    mac_address = models.CharField(max_length=17, blank=True)
    client_id = models.CharField(max_length=255, blank=True)
    duid = models.CharField(max_length=255, blank=True, help_text="DHCPv6 DUID of the leasing client.")
    iaid = models.CharField(
        max_length=32,
        blank=True,
        help_text="DHCPv6 Identity Association ID (IAID) -- distinguishes a client's multiple IAs.",
    )
    hostname = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True)
    lease_type = models.CharField(
        max_length=4,
        choices=DHCPLeaseTypeChoices,
        default=DHCPLeaseTypeChoices.NA,
        db_index=True,
        help_text="Binding type. v4 is always 'na'; v6 may be na/ta/pd. For pd, ip_address holds the prefix base.",
    )
    prefix_length = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=PREFIX_LENGTH_VALIDATORS,
        help_text="Delegated-prefix length when lease_type=pd (ip_address holds the prefix's base address).",
    )
    lease_state = models.CharField(
        max_length=16,
        choices=DHCPLeaseStateChoices,
        default=DHCPLeaseStateChoices.ACTIVE,
        db_index=True,
    )
    starts = models.DateTimeField(null=True, blank=True, help_text="Lease start (wire-time lower bound).")
    expires = models.DateTimeField(null=True, blank=True, help_text="Lease expiry (wire-time upper bound).")
    valid_lifetime = models.PositiveIntegerField(null=True, blank=True, validators=LEASE_TIME_VALIDATORS)
    preferred_lifetime = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=LEASE_TIME_VALIDATORS,
        help_text="DHCPv6 preferred lifetime (seconds).",
    )
    # Relay context (option 82), optional.
    circuit_id = models.CharField(max_length=255, blank=True)
    remote_id = models.CharField(max_length=255, blank=True)
    # DDNS bookkeeping.
    fqdn_fwd = models.BooleanField(null=True, blank=True, help_text="Forward (A) DNS update done.")
    fqdn_rev = models.BooleanField(null=True, blank=True, help_text="Reverse (PTR) DNS update done.")
    family = models.PositiveSmallIntegerField(default=IPV4, editable=False, db_index=True)
    description = models.TextField(blank=True)

    objects = DHCPLeaseManager()
    all_versions = DHCPLeaseAllVersionsManager()

    class Meta:
        if not BITEMPORAL_ENABLED:
            unique_together = [["scope", "ip_address"]]
        verbose_name = "DHCP Lease"
        verbose_name_plural = "DHCP Leases"
        ordering = ("scope", "ip_address")

    def __str__(self):
        return f"{self.ip_address} ({self.lease_state})"

    def clean(self):
        """Inherit family from the scope; sanity-check a prefix-delegation lease.

        Deliberately cheap (no IP parsing): leases are the highest-volume table,
        so this only compares already-set scalar fields.
        """
        super().clean()
        if self.scope_id is not None:
            self.family = self.scope.family
        if self.lease_type == DHCPLeaseTypeChoices.PD:
            if self.family != IPV6:
                raise ValidationError({"lease_type": "A prefix-delegation (pd) lease must be IPv6."})
            if self.prefix_length is None:
                raise ValidationError(
                    {"prefix_length": "A prefix-delegation (pd) lease requires the delegated prefix_length."}
                )

    def save(self, *args, **kwargs):
        """Validate (incl. family inheritance) on direct ORM writes."""
        self.clean()
        return super().save(*args, **kwargs)

    @property
    def ipam_ip(self):
        """Best-effort IPAM IPAddress for this lease's address, or None.

        Prefers the explicit ``ipam_ip_address`` link; otherwise LOOKS UP (never
        creates) a matching IPAddress by host within the scope's namespace. Most
        dynamic-lease addresses aren't in IPAM and resolve to None -- and that's
        intended: materializing every ephemeral lease as an IPAddress would pollute
        IPAM. A non-None result means the leased address is also tracked in IPAM
        (a reservation or documented host), which is the operationally useful case.
        """
        if self.ipam_ip_address_id:
            return self.ipam_ip_address
        from nautobot.ipam.models import IPAddress

        qs = IPAddress.objects.filter(host=str(self.ip_address))
        if self.scope_id and self.scope.prefix_id:
            qs = qs.filter(parent__namespace=self.scope.prefix.namespace)
        return qs.first()


# ---------------------------------------------------------------------------
# DHCPv6 prefix delegation (IA_PD). Address pools (DHCPPool) hand out single
# addresses; a PD pool hands out whole *prefixes*, carrying semantics an address
# range can't express -- hence a dedicated model rather than reusing DHCPPool.
# ---------------------------------------------------------------------------


@extras_features(*COMMON_EXTRAS)
class DHCPPrefixDelegationPool(VendorContextMixin, BitemporalMixin, PrimaryModel):
    """A DHCPv6 prefix-delegation pool -- Kea ``pd-pools`` entry.

    Defines the *capacity to delegate*: a delegating ``prefix``/``prefix_length``
    (e.g. 2001:db8::/48) carved into client prefixes of ``delegated_length``
    (e.g. /56). The owning scope supplies the routing/lifetime/allocation context
    (relay selection, ``pd_allocator``, ``preferred_lifetime``); this model holds
    only what gets delegated.
    """

    natural_key_field_names = ("scope", "prefix", "prefix_length", "delegated_length")

    scope = models.ForeignKey(to=DHCPScope, on_delete=models.PROTECT, related_name="pd_pools")
    prefix = VarbinaryIPField(db_index=True, help_text="Base address of the delegating prefix (e.g. 2001:db8::).")
    prefix_length = models.PositiveSmallIntegerField(
        validators=PREFIX_LENGTH_VALIDATORS,
        help_text="Length of the delegating prefix (Kea 'prefix-len', e.g. 48).",
    )
    delegated_length = models.PositiveSmallIntegerField(
        validators=PREFIX_LENGTH_VALIDATORS,
        help_text="Length of each delegated client prefix (Kea 'delegated-len', e.g. 56).",
    )
    excluded_prefix = VarbinaryIPField(
        null=True,
        blank=True,
        db_index=True,
        help_text="RFC 6603 excluded-prefix base carved out of each delegation (optional).",
    )
    excluded_prefix_length = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=PREFIX_LENGTH_VALIDATORS,
        help_text="Length of the excluded prefix (RFC 6603).",
    )
    client_class = models.ForeignKey(
        to="DHCPClientClass",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pd_pools",
        help_text="Restrict this PD pool to a client class.",
    )
    family = models.PositiveSmallIntegerField(default=IPV6, editable=False, db_index=True)
    description = models.TextField(blank=True)

    require_client_classes = models.JSONField(
        blank=True,
        default=list,
        help_text="Classes to additionally evaluate (Kea require-client-classes / evaluate-additional-classes).",
    )

    class Meta:
        if not BITEMPORAL_ENABLED:
            unique_together = [["scope", "prefix", "prefix_length", "delegated_length"]]
        verbose_name = "DHCP Prefix Delegation Pool"
        verbose_name_plural = "DHCP Prefix Delegation Pools"
        ordering = ("scope", "prefix", "prefix_length")

    def __str__(self):
        return f"{self.prefix}/{self.prefix_length} -> /{self.delegated_length}"

    def clean(self):
        """Validate prefix lengths, the excluded prefix, and the owning scope's family."""
        super().clean()
        if self.scope_id is not None and self.scope.family != IPV6:
            raise ValidationError({"scope": "Prefix delegation is IPv6-only; the scope must be an IPv6 scope."})
        if self.delegated_length is not None and self.prefix_length is not None:
            if self.delegated_length < self.prefix_length:
                raise ValidationError({"delegated_length": "Delegated length must be >= the delegating prefix length."})
        _validate_excluded_prefix(self, self.delegated_length)

    def save(self, *args, **kwargs):
        """Hard-set the v6 family and run validation on direct ORM writes."""
        self.family = IPV6
        self.clean()
        return super().save(*args, **kwargs)


@extras_features(*COMMON_EXTRAS)
class DHCPDelegatedPrefixReservation(VendorContextMixin, BitemporalMixin, PrimaryModel):
    """A reserved/known delegated prefix for a specific DHCPv6 client.

    The PD analogue of ``DHCPReservation``: instead of pinning an address to a
    client, it pins a whole delegated prefix (keyed by DUID, typically). Kept
    flat and one-row-per-prefix so each binding has its own belief timeline; the
    grouped "this DUID holds these prefixes" view is reconstructed at emit time.
    """

    natural_key_field_names = ("scope", "delegated_prefix", "delegated_prefix_length")

    scope = models.ForeignKey(to=DHCPScope, on_delete=models.PROTECT, related_name="delegated_prefix_reservations")
    delegated_prefix = VarbinaryIPField(db_index=True, help_text="Base address of the reserved delegated prefix.")
    delegated_prefix_length = models.PositiveSmallIntegerField(
        validators=PREFIX_LENGTH_VALIDATORS,
        help_text="Length of the reserved delegated prefix.",
    )
    identifier_type = models.CharField(
        max_length=20,
        choices=DHCPIdentifierTypeChoices,
        default=DHCPIdentifierTypeChoices.DUID,
    )
    duid = models.CharField(max_length=255, blank=True, help_text="When identifier_type=duid.")
    mac_address = models.CharField(max_length=17, blank=True, help_text="When identifier_type=hw-address.")
    client_id = models.CharField(max_length=255, blank=True, help_text="When identifier_type=flex-id.")
    hostname = models.CharField(max_length=CHARFIELD_MAX_LENGTH, blank=True)
    excluded_prefix = VarbinaryIPField(
        null=True,
        blank=True,
        db_index=True,
        help_text="RFC 6603 excluded-prefix base within the delegation (optional).",
    )
    excluded_prefix_length = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=PREFIX_LENGTH_VALIDATORS,
        help_text="Length of the excluded prefix (RFC 6603).",
    )
    family = models.PositiveSmallIntegerField(default=IPV6, editable=False, db_index=True)
    description = models.TextField(blank=True)

    client_classes = models.JSONField(
        blank=True,
        default=list,
        help_text="Client classes assigned to this host (Kea reservation client-classes).",
    )

    class Meta:
        if not BITEMPORAL_ENABLED:
            unique_together = [["scope", "delegated_prefix", "delegated_prefix_length"]]
        verbose_name = "DHCP Delegated Prefix Reservation"
        verbose_name_plural = "DHCP Delegated Prefix Reservations"
        ordering = ("scope", "delegated_prefix", "delegated_prefix_length")

    def __str__(self):
        return f"{self.delegated_prefix}/{self.delegated_prefix_length} -> {self.duid or self.mac_address}"

    def clean(self):
        """Require a v6-capable identifier, an IPv6 scope, and a sane excluded prefix."""
        super().clean()
        if self.identifier_type not in V6_RESERVATION_IDENTIFIERS:
            raise ValidationError(
                {"identifier_type": "A delegated-prefix reservation must be keyed by duid, flex-id, or hw-address."}
            )
        if self.scope_id is not None and self.scope.family != IPV6:
            raise ValidationError({"scope": "Prefix delegation is IPv6-only; the scope must be an IPv6 scope."})
        _validate_excluded_prefix(self, self.delegated_prefix_length)

    def save(self, *args, **kwargs):
        """Hard-set the v6 family and run validation on direct ORM writes."""
        self.family = IPV6
        self.clean()
        return super().save(*args, **kwargs)
