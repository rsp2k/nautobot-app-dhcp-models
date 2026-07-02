"""Tables for nautobot_dhcp_models."""

import django_tables2 as tables
from django.db.models import F
from nautobot.apps.tables import BaseTable, ButtonsColumn, ColoredLabelColumn, ToggleColumn

from nautobot_dhcp_models import models

# Active leases over pool capacity, rendered as the same bar IPAM prefixes use.
# The bar already color-codes by band; the trailing badge is the explicit near-full
# cue (icon + label, never color alone). record.utilization is None for pool-less
# scopes, so the guard is required -- None >= 90 would raise. Literal 90 mirrors
# models.NEAR_FULL_THRESHOLD; keep in sync with models.NEAR_FULL_THRESHOLD.
SCOPE_UTILIZATION = """{% load helpers %}{% utilization_graph record.get_utilization %}{% if record.utilization and record.utilization >= 90 %} <span class="label label-danger" title="Near capacity (>=90%)"><span class="mdi mdi-alert-octagon"></span> Full</span>{% endif %}"""

# Link a lease's address to its IPAM IPAddress when one exists (best-effort);
# plain text otherwise (most dynamic-lease IPs aren't tracked in IPAM). Uses the
# ipam_ip_pk annotation the viewset adds in one subquery, not a per-row lookup.
LEASE_IPAM_LINK = """{% if record.ipam_ip_pk %}<a href="{% url 'ipam:ipaddress' pk=record.ipam_ip_pk %}" title="View in IPAM">{{ record.ip_address }}</a>{% else %}{{ record.ip_address }}{% endif %}"""

# "Reserve this lease" -- one click to a reservation form pre-filled from the lease.
LEASE_RESERVE_BUTTON = """
<a href="{% url 'plugins:nautobot_dhcp_models:dhcplease_reserve' pk=record.pk %}"
   class="btn btn-xs btn-success" title="Reserve this lease (make static)">
  <i class="mdi mdi-bookmark-plus-outline"></i> Reserve
</a>
"""

# Lease lifecycle state as a colored badge (icon + text, never color alone).
# Grey for expired/backup -- those are normal lifecycle, not faults.
LEASE_STATE_BADGE = """{% if record.lease_state == 'active' %}<span class="label label-success" title="Active"><span class="mdi mdi-check-circle"></span> Active</span>{% elif record.lease_state == 'expired' %}<span class="label label-default" title="Expired"><span class="mdi mdi-timer"></span> Expired</span>{% elif record.lease_state == 'declined' %}<span class="label label-danger" title="Declined (address conflict)"><span class="mdi mdi-alert-circle"></span> Declined</span>{% elif record.lease_state == 'released' %}<span class="label label-info" title="Released"><span class="mdi mdi-play-circle"></span> Released</span>{% elif record.lease_state == 'reset' %}<span class="label label-warning" title="Reset"><span class="mdi mdi-sync-circle"></span> Reset</span>{% elif record.lease_state == 'backup' %}<span class="label label-default" title="Backup (HA peer copy)"><span class="mdi mdi-archive"></span> Backup</span>{% else %}{{ record.get_lease_state_display }}{% endif %}"""

# Scope administrative state. Disabled is grey -- administratively off is not a fault.
SCOPE_STATE_BADGE = """{% if record.state == 'enabled' %}<span class="label label-success" title="Enabled"><span class="mdi mdi-check-circle"></span> Enabled</span>{% elif record.state == 'disabled' %}<span class="label label-default" title="Disabled"><span class="mdi mdi-pause-circle"></span> Disabled</span>{% else %}{{ record.get_state_display }}{% endif %}"""

# Redundancy role within an HA relationship.
REDUNDANCY_ROLE_BADGE = """{% if record.role == 'primary' %}<span class="label label-success" title="Primary"><span class="mdi mdi-server-security"></span> Primary</span>{% elif record.role == 'secondary' %}<span class="label label-info" title="Secondary"><span class="mdi mdi-server"></span> Secondary</span>{% elif record.role == 'standby' %}<span class="label label-default" title="Standby"><span class="mdi mdi-server-off"></span> Standby</span>{% elif record.role == 'backup' %}<span class="label label-default" title="Backup"><span class="mdi mdi-archive"></span> Backup</span>{% else %}{{ record.get_role_display }}{% endif %}"""

# Redundancy mode is descriptive, not health -- render neutral (info/grey), never an alarm color.
REDUNDANCY_MODE_BADGE = """{% if record.mode == 'load-balance' %}<span class="label label-info" title="Load balancing (active/active)"><span class="mdi mdi-scale-balance"></span> Load balancing</span>{% elif record.mode == 'hot-standby' %}<span class="label label-info" title="Hot standby (active/passive)"><span class="mdi mdi-swap-horizontal"></span> Hot standby</span>{% elif record.mode == 'passive-backup' %}<span class="label label-default" title="Passive backup"><span class="mdi mdi-shield-half-full"></span> Passive backup</span>{% else %}{{ record.get_mode_display }}{% endif %}"""

# Icon-only enabled flag. Grey (not red) false avoids implying every disabled row is broken;
# the icon stands alone so it carries title= and aria-label=.
ENABLED_BOOL_ICON = """{% if value %}<span class="mdi mdi-check-circle" style="color:#5cb85c" title="Enabled" aria-label="Enabled"></span>{% else %}<span class="mdi mdi-close-circle" style="color:#777777" title="Disabled" aria-label="Disabled"></span>{% endif %}"""

# Vendor is identity, not status: a neutral grey brand glyph prefixes the existing text.
# The Microsoft-vs-Kea glyph does the distinguishing, never color.
VENDOR_PREFIX = """{% if record.vendor == 'microsoft' %}<span class="mdi mdi-microsoft text-muted" title="Microsoft AD DHCP"></span> {% elif record.vendor == 'kea' %}<span class="mdi mdi-server-network text-muted" title="ISC Kea"></span> {% elif record.vendor == 'isc-dhcpd' %}<span class="mdi mdi-server text-muted" title="ISC dhcpd"></span> {% elif record.vendor == 'dnsmasq' %}<span class="mdi mdi-dns text-muted" title="dnsmasq"></span> {% elif record.vendor == 'other' %}<span class="mdi mdi-server-plus text-muted" title="Other"></span> {% endif %}{{ record.get_vendor_display }}"""

# Option attachment level reuses each parent model's own glyph as a neutral info badge,
# so the level cue and the model glyph read consistently. parent_level returns the field
# name with underscores swapped for spaces (e.g. "shared network", "pd pool").
OPTION_LEVEL_BADGE = """{% if record.parent_level == 'server' %}<span class="label label-info" title="Server-level option"><span class="mdi mdi-server-network"></span> Server</span>{% elif record.parent_level == 'shared network' %}<span class="label label-info" title="Shared-network option"><span class="mdi mdi-lan"></span> Shared Network</span>{% elif record.parent_level == 'scope' %}<span class="label label-info" title="Scope-level option"><span class="mdi mdi-ip-network"></span> Scope</span>{% elif record.parent_level == 'pool' %}<span class="label label-info" title="Pool-level option"><span class="mdi mdi-ip-outline"></span> Pool</span>{% elif record.parent_level == 'pd pool' %}<span class="label label-info" title="PD-pool option"><span class="mdi mdi-ip-network-outline"></span> PD Pool</span>{% elif record.parent_level == 'reservation' %}<span class="label label-info" title="Reservation-level option"><span class="mdi mdi-bookmark"></span> Reservation</span>{% elif record.parent_level == 'client class' %}<span class="label label-info" title="Client-class option"><span class="mdi mdi-account-group"></span> Client Class</span>{% else %}{{ record.parent_level }}{% endif %}"""


class DHCPServerTable(BaseTable):
    """Table for DHCPServer list view."""

    pk = ToggleColumn()
    name = tables.Column(linkify=True)
    # Neutral grey brand glyph prefix; identity, not status, so no color badge.
    vendor = tables.TemplateColumn(template_code=VENDOR_PREFIX, verbose_name="Vendor")
    # Native Nautobot colored status badge (uses the Status object's own color).
    status = ColoredLabelColumn()
    device = tables.Column(linkify=True)
    ip_address = tables.Column(linkify=True)
    actions = ButtonsColumn(
        models.DHCPServer,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPServer
        fields = (
            "pk",
            "name",
            "vendor",
            "status",
            "device",
            "ip_address",
            "description",
            "actions",
        )
        default_columns = (
            "pk",
            "name",
            "vendor",
            "status",
            "device",
            "ip_address",
            "actions",
        )


class DHCPOptionDefinitionTable(BaseTable):
    """Table for DHCPOptionDefinition list view."""

    pk = ToggleColumn()
    name = tables.Column(linkify=True)
    actions = ButtonsColumn(
        models.DHCPOptionDefinition,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPOptionDefinition
        fields = (
            "pk",
            "name",
            "space",
            "code",
            "data_type",
            "array",
            "actions",
        )
        default_columns = (
            "pk",
            "name",
            "space",
            "code",
            "data_type",
            "array",
            "actions",
        )


class DHCPRedundancyGroupTable(BaseTable):
    """Table for DHCPRedundancyGroup list view."""

    pk = ToggleColumn()
    name = tables.Column(linkify=True)
    mode = tables.TemplateColumn(template_code=REDUNDANCY_MODE_BADGE, verbose_name="Mode")
    enabled = tables.TemplateColumn(template_code=ENABLED_BOOL_ICON, verbose_name="Enabled")
    actions = ButtonsColumn(
        models.DHCPRedundancyGroup,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPRedundancyGroup
        fields = (
            "pk",
            "name",
            "mode",
            "mclt",
            "load_balance_percent",
            "enabled",
            "actions",
        )
        default_columns = (
            "pk",
            "name",
            "mode",
            "enabled",
            "actions",
        )


class DHCPRedundancyGroupMemberTable(BaseTable):
    """Table for DHCPRedundancyGroupMember list view."""

    pk = ToggleColumn()
    member = tables.Column(accessor="server", verbose_name="Member", linkify=True)
    group = tables.Column(linkify=True)
    server = tables.Column(linkify=True)
    role = tables.TemplateColumn(template_code=REDUNDANCY_ROLE_BADGE, verbose_name="Role")
    actions = ButtonsColumn(
        models.DHCPRedundancyGroupMember,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPRedundancyGroupMember
        fields = (
            "pk",
            "member",
            "group",
            "server",
            "role",
            "url",
            "actions",
        )
        default_columns = (
            "pk",
            "group",
            "server",
            "role",
            "url",
            "actions",
        )


class DHCPSharedNetworkTable(BaseTable):
    """Table for DHCPSharedNetwork list view."""

    pk = ToggleColumn()
    name = tables.Column(linkify=True)
    server = tables.Column(linkify=True)
    actions = ButtonsColumn(
        models.DHCPSharedNetwork,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPSharedNetwork
        fields = (
            "pk",
            "name",
            "server",
            "description",
            "actions",
        )
        default_columns = (
            "pk",
            "name",
            "server",
            "actions",
        )


class DHCPScopeTable(BaseTable):
    """Table for DHCPScope list view."""

    pk = ToggleColumn()
    # Show the prefix CIDR as the label, but link to the scope's OWN detail page --
    # linkify=True here would follow the accessed Prefix object to /ipam/prefixes/...
    # (same as the prefix column), leaving no way to open the scope itself.
    scope = tables.Column(
        accessor="prefix",
        verbose_name="Scope",
        linkify=lambda record: record.get_absolute_url(),
    )
    server = tables.Column(linkify=True)
    prefix = tables.Column(linkify=True)
    state = tables.TemplateColumn(template_code=SCOPE_STATE_BADGE, verbose_name="State")
    # Sort against the SQL annotation (TemplateColumn output isn't a real accessor).
    # order_utilization below takes precedence and pins NULLs last both directions;
    # this tuple stays as a harmless fallback.
    utilization = tables.TemplateColumn(
        template_code=SCOPE_UTILIZATION,
        order_by=("utilization_anno",),
        verbose_name="Utilization",
    )
    actions = ButtonsColumn(
        models.DHCPScope,
        buttons=("changelog", "edit", "delete"),
    )

    # NULL utilization (IPv6 / no-pool) sorts LAST in both directions -- Postgres
    # would otherwise float NULLs to the top on descending.
    def order_utilization(self, queryset, is_descending):
        """Sort by the utilization annotation, NULLs last in both directions."""
        f = F("utilization_anno")
        return queryset.order_by(f.desc(nulls_last=True) if is_descending else f.asc(nulls_last=True)), True

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPScope
        fields = (
            "pk",
            "scope",
            "server",
            "prefix",
            "state",
            "name",
            "utilization",
            "actions",
        )
        default_columns = (
            "pk",
            "scope",
            "name",
            "server",
            "prefix",
            "state",
            "utilization",
            "actions",
        )


class DHCPPoolTable(BaseTable):
    """Table for DHCPPool list view."""

    pk = ToggleColumn()
    pool = tables.Column(
        accessor="start_address",
        verbose_name="Pool",
        linkify=lambda record: record.get_absolute_url(),
    )
    scope = tables.Column(linkify=True)
    client_class = tables.Column(linkify=True)
    actions = ButtonsColumn(
        models.DHCPPool,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPPool
        fields = (
            "pk",
            "pool",
            "scope",
            "start_address",
            "end_address",
            "client_class",
            "actions",
        )
        default_columns = (
            "pk",
            "pool",
            "scope",
            "start_address",
            "end_address",
            "client_class",
            "actions",
        )


class DHCPExclusionTable(BaseTable):
    """Table for DHCPExclusion list view."""

    pk = ToggleColumn()
    exclusion = tables.Column(
        accessor="start_address",
        verbose_name="Exclusion",
        linkify=lambda record: record.get_absolute_url(),
    )
    scope = tables.Column(linkify=True)
    actions = ButtonsColumn(
        models.DHCPExclusion,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPExclusion
        fields = (
            "pk",
            "exclusion",
            "scope",
            "start_address",
            "end_address",
            "actions",
        )
        default_columns = (
            "pk",
            "exclusion",
            "scope",
            "start_address",
            "end_address",
            "actions",
        )


class DHCPReservationTable(BaseTable):
    """Table for DHCPReservation list view."""

    pk = ToggleColumn()
    reservation = tables.Column(
        accessor="ip_address",
        verbose_name="Reservation",
        linkify=lambda record: record.get_absolute_url(),
    )
    scope = tables.Column(linkify=True)
    ip_address = tables.Column(linkify=True)
    actions = ButtonsColumn(
        models.DHCPReservation,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPReservation
        fields = (
            "pk",
            "reservation",
            "scope",
            "ip_address",
            "mac_address",
            "hostname",
            "actions",
        )
        default_columns = (
            "pk",
            "reservation",
            "scope",
            "ip_address",
            "mac_address",
            "hostname",
            "actions",
        )


class DHCPPrefixDelegationPoolTable(BaseTable):
    """Table for DHCPPrefixDelegationPool list view."""

    pk = ToggleColumn()
    pd_pool = tables.Column(
        accessor="prefix",
        verbose_name="PD Pool",
        linkify=lambda record: record.get_absolute_url(),
    )
    scope = tables.Column(linkify=True)
    client_class = tables.Column(linkify=True)
    actions = ButtonsColumn(
        models.DHCPPrefixDelegationPool,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPPrefixDelegationPool
        fields = (
            "pk",
            "pd_pool",
            "scope",
            "prefix",
            "prefix_length",
            "delegated_length",
            "excluded_prefix",
            "client_class",
            "actions",
        )
        default_columns = (
            "pk",
            "pd_pool",
            "scope",
            "prefix_length",
            "delegated_length",
            "client_class",
            "actions",
        )


class DHCPDelegatedPrefixReservationTable(BaseTable):
    """Table for DHCPDelegatedPrefixReservation list view."""

    pk = ToggleColumn()
    reservation = tables.Column(
        accessor="delegated_prefix",
        verbose_name="Reservation",
        linkify=lambda record: record.get_absolute_url(),
    )
    scope = tables.Column(linkify=True)
    actions = ButtonsColumn(
        models.DHCPDelegatedPrefixReservation,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPDelegatedPrefixReservation
        fields = (
            "pk",
            "reservation",
            "scope",
            "delegated_prefix",
            "delegated_prefix_length",
            "identifier_type",
            "duid",
            "hostname",
            "actions",
        )
        default_columns = (
            "pk",
            "reservation",
            "scope",
            "delegated_prefix_length",
            "duid",
            "hostname",
            "actions",
        )


class DHCPClientClassTable(BaseTable):
    """Table for DHCPClientClass list view."""

    pk = ToggleColumn()
    name = tables.Column(linkify=True)
    server = tables.Column(linkify=True)
    enabled = tables.TemplateColumn(template_code=ENABLED_BOOL_ICON, verbose_name="Enabled")
    actions = ButtonsColumn(
        models.DHCPClientClass,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPClientClass
        fields = (
            "pk",
            "name",
            "server",
            "match_type",
            "enabled",
            "actions",
        )
        default_columns = (
            "pk",
            "name",
            "server",
            "match_type",
            "enabled",
            "actions",
        )


class DHCPOptionTable(BaseTable):
    """Table for DHCPOption list view."""

    pk = ToggleColumn()
    option_definition = tables.Column(verbose_name="Option", linkify=True)
    parent_level = tables.TemplateColumn(
        template_code=OPTION_LEVEL_BADGE,
        verbose_name="Level",
        orderable=False,
    )
    parent = tables.Column(verbose_name="Attached To", linkify=True, orderable=False)
    actions = ButtonsColumn(
        models.DHCPOption,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPOption
        fields = (
            "pk",
            "option_definition",
            "parent_level",
            "parent",
            "value",
            "actions",
        )
        default_columns = (
            "pk",
            "option_definition",
            "parent_level",
            "parent",
            "value",
            "actions",
        )


class DHCPLeaseTable(BaseTable):
    """Table for DHCPLease list view."""

    pk = ToggleColumn()
    lease = tables.Column(
        accessor="ip_address",
        verbose_name="Lease",
        linkify=lambda record: record.get_absolute_url(),
    )
    scope = tables.Column(linkify=True)
    # The IP links to its IPAM record when IPAM tracks the address.
    ip_address = tables.TemplateColumn(template_code=LEASE_IPAM_LINK, verbose_name="IP Address")
    lease_state = tables.TemplateColumn(template_code=LEASE_STATE_BADGE, verbose_name="State")
    reserve = tables.TemplateColumn(
        template_code=LEASE_RESERVE_BUTTON,
        orderable=False,
        verbose_name="",
    )
    actions = ButtonsColumn(
        models.DHCPLease,
        buttons=("changelog", "edit", "delete"),
    )

    class Meta(BaseTable.Meta):
        """Meta attributes."""

        model = models.DHCPLease
        fields = (
            "pk",
            "lease",
            "scope",
            "ip_address",
            "lease_state",
            "hostname",
            "expires",
            "reserve",
            "actions",
        )
        default_columns = (
            "pk",
            "lease",
            "scope",
            "ip_address",
            "lease_state",
            "hostname",
            "expires",
            "reserve",
            "actions",
        )
