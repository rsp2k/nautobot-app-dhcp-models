"""Tables for nautobot_dhcp_models."""

import django_tables2 as tables
from nautobot.apps.tables import BaseTable, ButtonsColumn, ToggleColumn

from nautobot_dhcp_models import models

# Active leases over pool capacity, rendered as the same bar IPAM prefixes use.
SCOPE_UTILIZATION = """{% load helpers %}{% utilization_graph record.get_utilization %}"""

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


class DHCPServerTable(BaseTable):
    """Table for DHCPServer list view."""

    pk = ToggleColumn()
    name = tables.Column(linkify=True)
    status = tables.Column(linkify=True)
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
    utilization = tables.TemplateColumn(
        template_code=SCOPE_UTILIZATION,
        orderable=False,
        verbose_name="Utilization",
    )
    actions = ButtonsColumn(
        models.DHCPScope,
        buttons=("changelog", "edit", "delete"),
    )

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
    parent_level = tables.Column(verbose_name="Level", orderable=False)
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
