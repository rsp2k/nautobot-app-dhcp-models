"""DHCP Plugin Views."""

from django.db.models import F
from nautobot.apps import views
from nautobot.apps.ui import (
    ObjectDetailContent,
    ObjectFieldsPanel,
    ObjectsTablePanel,
    SectionChoices,
    StatsPanel,
)

from nautobot_dhcp_models.api.serializers import (
    DHCPClientClassSerializer,
    DHCPDelegatedPrefixReservationSerializer,
    DHCPExclusionSerializer,
    DHCPLeaseSerializer,
    DHCPOptionDefinitionSerializer,
    DHCPOptionSerializer,
    DHCPPoolSerializer,
    DHCPPrefixDelegationPoolSerializer,
    DHCPRedundancyGroupMemberSerializer,
    DHCPRedundancyGroupSerializer,
    DHCPReservationSerializer,
    DHCPScopeSerializer,
    DHCPServerSerializer,
    DHCPSharedNetworkSerializer,
)
from nautobot_dhcp_models.filters import (
    DHCPClientClassFilterSet,
    DHCPDelegatedPrefixReservationFilterSet,
    DHCPExclusionFilterSet,
    DHCPLeaseFilterSet,
    DHCPOptionDefinitionFilterSet,
    DHCPOptionFilterSet,
    DHCPPoolFilterSet,
    DHCPPrefixDelegationPoolFilterSet,
    DHCPRedundancyGroupFilterSet,
    DHCPRedundancyGroupMemberFilterSet,
    DHCPReservationFilterSet,
    DHCPScopeFilterSet,
    DHCPServerFilterSet,
    DHCPSharedNetworkFilterSet,
)
from nautobot_dhcp_models.forms import (
    DHCPClientClassBulkEditForm,
    DHCPClientClassFilterForm,
    DHCPClientClassForm,
    DHCPDelegatedPrefixReservationBulkEditForm,
    DHCPDelegatedPrefixReservationFilterForm,
    DHCPDelegatedPrefixReservationForm,
    DHCPExclusionBulkEditForm,
    DHCPExclusionFilterForm,
    DHCPExclusionForm,
    DHCPLeaseBulkEditForm,
    DHCPLeaseFilterForm,
    DHCPLeaseForm,
    DHCPOptionBulkEditForm,
    DHCPOptionDefinitionBulkEditForm,
    DHCPOptionDefinitionFilterForm,
    DHCPOptionDefinitionForm,
    DHCPOptionFilterForm,
    DHCPOptionForm,
    DHCPPoolBulkEditForm,
    DHCPPoolFilterForm,
    DHCPPoolForm,
    DHCPPrefixDelegationPoolBulkEditForm,
    DHCPPrefixDelegationPoolFilterForm,
    DHCPPrefixDelegationPoolForm,
    DHCPRedundancyGroupBulkEditForm,
    DHCPRedundancyGroupFilterForm,
    DHCPRedundancyGroupForm,
    DHCPRedundancyGroupMemberBulkEditForm,
    DHCPRedundancyGroupMemberFilterForm,
    DHCPRedundancyGroupMemberForm,
    DHCPReservationBulkEditForm,
    DHCPReservationFilterForm,
    DHCPReservationForm,
    DHCPScopeBulkEditForm,
    DHCPScopeFilterForm,
    DHCPScopeForm,
    DHCPServerBulkEditForm,
    DHCPServerFilterForm,
    DHCPServerForm,
    DHCPSharedNetworkBulkEditForm,
    DHCPSharedNetworkFilterForm,
    DHCPSharedNetworkForm,
)
from nautobot_dhcp_models.models import (
    DHCPClientClass,
    DHCPDelegatedPrefixReservation,
    DHCPExclusion,
    DHCPLease,
    DHCPOption,
    DHCPOptionDefinition,
    DHCPPool,
    DHCPPrefixDelegationPool,
    DHCPRedundancyGroup,
    DHCPRedundancyGroupMember,
    DHCPReservation,
    DHCPScope,
    DHCPServer,
    DHCPSharedNetwork,
)
from nautobot_dhcp_models.tables import (
    DHCPClientClassTable,
    DHCPDelegatedPrefixReservationTable,
    DHCPExclusionTable,
    DHCPLeaseTable,
    DHCPOptionDefinitionTable,
    DHCPOptionTable,
    DHCPPoolTable,
    DHCPPrefixDelegationPoolTable,
    DHCPRedundancyGroupMemberTable,
    DHCPRedundancyGroupTable,
    DHCPReservationTable,
    DHCPScopeTable,
    DHCPServerTable,
    DHCPSharedNetworkTable,
)

# The bitemporal belief-window columns are internal plumbing and render as ugly
# raw tstzrange strings; keep them off the detail field panels. The dedicated
# per-object history page presents them (formatted) where they actually matter.
_BITEMPORAL_EXCLUDE = ("valid_during", "recorded_during", "entry_id")


class DHCPServerUIViewSet(views.NautobotUIViewSet):
    """DHCPServer UI ViewSet."""

    form_class = DHCPServerForm
    bulk_update_form_class = DHCPServerBulkEditForm
    filterset_class = DHCPServerFilterSet
    filterset_form_class = DHCPServerFilterForm
    serializer_class = DHCPServerSerializer
    lookup_field = "pk"
    queryset = DHCPServer.objects.all()
    table_class = DHCPServerTable
    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="DHCP Server",
                fields="__all__",
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
            # Right column rollups: clickable child-object counts, then the
            # one-query IPv4 capacity aggregate off the SQL utilization annotation.
            StatsPanel(
                section=SectionChoices.RIGHT_HALF,
                weight=150,
                label="At a Glance",
                filter_name="server",
                related_models=[DHCPScope, DHCPSharedNetwork, DHCPClientClass],
            ),
            ObjectFieldsPanel(
                section=SectionChoices.RIGHT_HALF,
                weight=160,
                label="Capacity",
                # @property names are valid in an explicit fields list.
                fields=["scope_capacity_display", "near_full_scope_display"],
                ignore_nonexistent_fields=True,
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=200,
                table_title="Scopes",
                table_class=DHCPScopeTable,
                table_filter="server",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=300,
                table_title="Shared Networks",
                table_class=DHCPSharedNetworkTable,
                table_filter="server",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=400,
                table_title="Client Classes",
                table_class=DHCPClientClassTable,
                table_filter="server",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=500,
                table_title="Server-level Options",
                table_class=DHCPOptionTable,
                table_filter="server",
            ),
        ),
    )


class DHCPOptionDefinitionUIViewSet(views.NautobotUIViewSet):
    """DHCPOptionDefinition UI ViewSet."""

    form_class = DHCPOptionDefinitionForm
    bulk_update_form_class = DHCPOptionDefinitionBulkEditForm
    filterset_class = DHCPOptionDefinitionFilterSet
    filterset_form_class = DHCPOptionDefinitionFilterForm
    serializer_class = DHCPOptionDefinitionSerializer
    lookup_field = "pk"
    queryset = DHCPOptionDefinition.objects.all()
    table_class = DHCPOptionDefinitionTable
    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="Option Definition",
                fields="__all__",
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=200,
                table_title="Values Using This Option",
                table_class=DHCPOptionTable,
                table_filter="option_definition",
            ),
        ),
    )


class DHCPRedundancyGroupUIViewSet(views.NautobotUIViewSet):
    """DHCPRedundancyGroup UI ViewSet."""

    form_class = DHCPRedundancyGroupForm
    bulk_update_form_class = DHCPRedundancyGroupBulkEditForm
    filterset_class = DHCPRedundancyGroupFilterSet
    filterset_form_class = DHCPRedundancyGroupFilterForm
    serializer_class = DHCPRedundancyGroupSerializer
    lookup_field = "pk"
    queryset = DHCPRedundancyGroup.objects.all()
    table_class = DHCPRedundancyGroupTable
    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="Redundancy Group",
                fields="__all__",
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=200,
                table_title="Members",
                table_class=DHCPRedundancyGroupMemberTable,
                table_filter="group",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=300,
                table_title="Protected Scopes",
                table_class=DHCPScopeTable,
                table_filter="redundancy_group",
            ),
        ),
    )


class DHCPRedundancyGroupMemberUIViewSet(views.NautobotUIViewSet):
    """DHCPRedundancyGroupMember UI ViewSet."""

    form_class = DHCPRedundancyGroupMemberForm
    bulk_update_form_class = DHCPRedundancyGroupMemberBulkEditForm
    filterset_class = DHCPRedundancyGroupMemberFilterSet
    filterset_form_class = DHCPRedundancyGroupMemberFilterForm
    serializer_class = DHCPRedundancyGroupMemberSerializer
    lookup_field = "pk"
    queryset = DHCPRedundancyGroupMember.objects.all()
    table_class = DHCPRedundancyGroupMemberTable
    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="Redundancy Group Member",
                fields="__all__",
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
        ),
    )


class DHCPSharedNetworkUIViewSet(views.NautobotUIViewSet):
    """DHCPSharedNetwork UI ViewSet."""

    form_class = DHCPSharedNetworkForm
    bulk_update_form_class = DHCPSharedNetworkBulkEditForm
    filterset_class = DHCPSharedNetworkFilterSet
    filterset_form_class = DHCPSharedNetworkFilterForm
    serializer_class = DHCPSharedNetworkSerializer
    lookup_field = "pk"
    queryset = DHCPSharedNetwork.objects.all()
    table_class = DHCPSharedNetworkTable
    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="Shared Network",
                fields="__all__",
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=200,
                table_title="Member Scopes",
                table_class=DHCPScopeTable,
                table_filter="shared_network",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=300,
                table_title="Options",
                table_class=DHCPOptionTable,
                table_filter="shared_network",
            ),
        ),
    )


class DHCPScopeUIViewSet(views.NautobotUIViewSet):
    """DHCPScope UI ViewSet."""

    form_class = DHCPScopeForm
    bulk_update_form_class = DHCPScopeBulkEditForm
    filterset_class = DHCPScopeFilterSet
    filterset_form_class = DHCPScopeFilterForm
    serializer_class = DHCPScopeSerializer
    lookup_field = "pk"
    # Prefetch pools + exclusions so the utilization column's pool_capacity reads
    # from the prefetch cache instead of querying per row; select_related the FKs
    # the detail/list show. (The active-lease count is still one query per row --
    # fine at scope-list scale; it stays correct against current-belief leases.)
    queryset = DHCPScope.objects.select_related("server", "prefix", "shared_network").prefetch_related(
        "pools", "exclusions"
    )

    def get_queryset(self):
        """Annotate the SQL utilization so list/filter/sort read it without a per-row walk.

        ``with_utilization`` adds pool_capacity/active_leases/utilization columns
        (all NULL off Postgres, matching the Python properties). Aliasing
        ``_active_lease_count`` from the annotation lets DHCPScope.active_lease_count
        serve the utilization bar in O(1) instead of one lease query per row.
        """
        return super().get_queryset().with_utilization().annotate(_active_lease_count=F("active_leases_anno"))

    table_class = DHCPScopeTable
    object_detail_content = ObjectDetailContent(
        panels=(
            # --- Config, grouped by concern so a v4 scope's empty v6/PD fields are
            # isolated in one skippable panel instead of a 50-row union of dashes. ---
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="DHCP Scope",
                fields=[
                    "name",
                    "server",
                    "prefix",
                    "shared_network",
                    "redundancy_group",
                    "state",
                    "family",
                    "tenant",
                    "description",
                ],
                ignore_nonexistent_fields=True,
            ),
            ObjectFieldsPanel(
                section=SectionChoices.RIGHT_HALF,
                weight=100,
                label="Capacity & Health",
                # @property names are valid in an explicit fields list.
                fields=["utilization_display", "lease_health_summary"],
                ignore_nonexistent_fields=True,
            ),
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=200,
                label="Leasing",
                fields=[
                    "default_lease_time",
                    "min_lease_time",
                    "max_lease_time",
                    "renew_timer",
                    "rebind_timer",
                    "match_client_id",
                    "authoritative",
                ],
                ignore_nonexistent_fields=True,
            ),
            ObjectFieldsPanel(
                section=SectionChoices.RIGHT_HALF,
                weight=200,
                label="Dynamic DNS",
                fields=[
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
                ],
                ignore_nonexistent_fields=True,
            ),
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=300,
                label="IPv6 & Prefix Delegation",
                fields=[
                    "min_preferred_lifetime",
                    "preferred_lifetime",
                    "max_preferred_lifetime",
                    "rapid_commit",
                    "relay_addresses",
                    "interface",
                    "interface_id",
                    "allocator",
                    "pd_allocator",
                    "reservations_in_subnet",
                    "reservations_out_of_pool",
                ],
                ignore_nonexistent_fields=True,
            ),
            ObjectFieldsPanel(
                section=SectionChoices.RIGHT_HALF,
                weight=300,
                label="Boot / PXE (DHCPv4)",
                fields=["next_server", "server_hostname", "boot_file_name"],
                ignore_nonexistent_fields=True,
            ),
            ObjectFieldsPanel(
                # Right column, to balance the two stacks: the left column (Scope +
                # Leasing + IPv6/PD) is otherwise much taller than the right, leaving
                # a large empty gap below the shorter column.
                section=SectionChoices.RIGHT_HALF,
                weight=400,
                label="Advanced",
                fields=["require_client_classes", "user_context", "extra"],
                ignore_nonexistent_fields=True,
            ),
            # --- Child objects: leases first (the operational view), then the
            # config children; the usually-empty v6/PD tables sink to the bottom. ---
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=500,
                table_title="Leases",
                table_class=DHCPLeaseTable,
                table_filter="scope",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=600,
                table_title="Pools",
                table_class=DHCPPoolTable,
                table_filter="scope",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=700,
                table_title="Reservations",
                table_class=DHCPReservationTable,
                table_filter="scope",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=800,
                table_title="Exclusions",
                table_class=DHCPExclusionTable,
                table_filter="scope",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=900,
                table_title="Options",
                table_class=DHCPOptionTable,
                table_filter="scope",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=1000,
                table_title="Prefix Delegation Pools",
                table_class=DHCPPrefixDelegationPoolTable,
                table_filter="scope",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=1100,
                table_title="Delegated Prefix Reservations",
                table_class=DHCPDelegatedPrefixReservationTable,
                table_filter="scope",
            ),
        ),
    )


class DHCPPoolUIViewSet(views.NautobotUIViewSet):
    """DHCPPool UI ViewSet."""

    form_class = DHCPPoolForm
    bulk_update_form_class = DHCPPoolBulkEditForm
    filterset_class = DHCPPoolFilterSet
    filterset_form_class = DHCPPoolFilterForm
    serializer_class = DHCPPoolSerializer
    lookup_field = "pk"
    queryset = DHCPPool.objects.all()
    table_class = DHCPPoolTable
    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="DHCP Pool",
                fields="__all__",
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=200,
                table_title="Options",
                table_class=DHCPOptionTable,
                table_filter="pool",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=300,
                table_title="Leases in this Pool",
                table_class=DHCPLeaseTable,
                table_filter="pool",
            ),
        ),
    )


class DHCPExclusionUIViewSet(views.NautobotUIViewSet):
    """DHCPExclusion UI ViewSet."""

    form_class = DHCPExclusionForm
    bulk_update_form_class = DHCPExclusionBulkEditForm
    filterset_class = DHCPExclusionFilterSet
    filterset_form_class = DHCPExclusionFilterForm
    serializer_class = DHCPExclusionSerializer
    lookup_field = "pk"
    queryset = DHCPExclusion.objects.all()
    table_class = DHCPExclusionTable
    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="Exclusion",
                fields="__all__",
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
        ),
    )


class DHCPReservationUIViewSet(views.NautobotUIViewSet):
    """DHCPReservation UI ViewSet."""

    form_class = DHCPReservationForm
    bulk_update_form_class = DHCPReservationBulkEditForm
    filterset_class = DHCPReservationFilterSet
    filterset_form_class = DHCPReservationFilterForm
    serializer_class = DHCPReservationSerializer
    lookup_field = "pk"
    queryset = DHCPReservation.objects.all()
    table_class = DHCPReservationTable
    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="Reservation",
                fields="__all__",
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=200,
                table_title="Reservation-level Options",
                table_class=DHCPOptionTable,
                table_filter="reservation",
            ),
        ),
    )


class DHCPPrefixDelegationPoolUIViewSet(views.NautobotUIViewSet):
    """DHCPPrefixDelegationPool UI ViewSet."""

    form_class = DHCPPrefixDelegationPoolForm
    bulk_update_form_class = DHCPPrefixDelegationPoolBulkEditForm
    filterset_class = DHCPPrefixDelegationPoolFilterSet
    filterset_form_class = DHCPPrefixDelegationPoolFilterForm
    serializer_class = DHCPPrefixDelegationPoolSerializer
    lookup_field = "pk"
    queryset = DHCPPrefixDelegationPool.objects.all()
    table_class = DHCPPrefixDelegationPoolTable
    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="Prefix Delegation Pool",
                fields="__all__",
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=200,
                table_title="PD-pool Options",
                table_class=DHCPOptionTable,
                table_filter="pd_pool",
            ),
        ),
    )


class DHCPDelegatedPrefixReservationUIViewSet(views.NautobotUIViewSet):
    """DHCPDelegatedPrefixReservation UI ViewSet."""

    form_class = DHCPDelegatedPrefixReservationForm
    bulk_update_form_class = DHCPDelegatedPrefixReservationBulkEditForm
    filterset_class = DHCPDelegatedPrefixReservationFilterSet
    filterset_form_class = DHCPDelegatedPrefixReservationFilterForm
    serializer_class = DHCPDelegatedPrefixReservationSerializer
    lookup_field = "pk"
    queryset = DHCPDelegatedPrefixReservation.objects.all()
    table_class = DHCPDelegatedPrefixReservationTable
    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="Delegated Prefix Reservation",
                fields="__all__",
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
        ),
    )


class DHCPClientClassUIViewSet(views.NautobotUIViewSet):
    """DHCPClientClass UI ViewSet."""

    form_class = DHCPClientClassForm
    bulk_update_form_class = DHCPClientClassBulkEditForm
    filterset_class = DHCPClientClassFilterSet
    filterset_form_class = DHCPClientClassFilterForm
    serializer_class = DHCPClientClassSerializer
    lookup_field = "pk"
    queryset = DHCPClientClass.objects.all()
    table_class = DHCPClientClassTable
    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="Client Class",
                fields="__all__",
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=200,
                table_title="Pools Restricted to this Class",
                table_class=DHCPPoolTable,
                table_filter="client_class",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=300,
                table_title="PD Pools Restricted to this Class",
                table_class=DHCPPrefixDelegationPoolTable,
                table_filter="client_class",
            ),
            ObjectsTablePanel(
                section=SectionChoices.FULL_WIDTH,
                weight=400,
                table_title="Options",
                table_class=DHCPOptionTable,
                table_filter="client_class",
            ),
        ),
    )


class DHCPOptionUIViewSet(views.NautobotUIViewSet):
    """DHCPOption UI ViewSet."""

    form_class = DHCPOptionForm
    bulk_update_form_class = DHCPOptionBulkEditForm
    filterset_class = DHCPOptionFilterSet
    filterset_form_class = DHCPOptionFilterForm
    serializer_class = DHCPOptionSerializer
    lookup_field = "pk"
    # Prefetch the option definition + all seven possible parents so the table's
    # "Attached To" column does not fire a query per row.
    queryset = DHCPOption.objects.select_related(
        "option_definition",
        "server",
        "shared_network",
        "scope",
        "pool",
        "pd_pool",
        "reservation",
        "client_class",
    )
    table_class = DHCPOptionTable
    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="DHCP Option",
                fields="__all__",
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
        ),
    )


class DHCPLeaseUIViewSet(views.NautobotUIViewSet):
    """DHCPLease UI ViewSet."""

    form_class = DHCPLeaseForm
    bulk_update_form_class = DHCPLeaseBulkEditForm
    filterset_class = DHCPLeaseFilterSet
    filterset_form_class = DHCPLeaseFilterForm
    serializer_class = DHCPLeaseSerializer
    lookup_field = "pk"
    queryset = DHCPLease.objects.select_related("scope", "scope__prefix", "scope__prefix__namespace", "ipam_ip_address")
    table_class = DHCPLeaseTable

    def get_queryset(self):
        """Annotate each lease's resolved IPAM IPAddress pk in ONE correlated subquery.

        Replaces the per-row ``ipam_ip`` property lookup (an N+1 across the leases
        list) with a single SQL subquery: prefer the explicit ``ipam_ip_address``
        link, else match an IPAddress by host within the scope's namespace. The
        table renders the link from this ``ipam_ip_pk`` annotation; the detail page
        still uses the property (one row, one lookup is fine).
        """
        from django.db.models import OuterRef, Subquery
        from django.db.models.functions import Coalesce
        from nautobot.ipam.models import IPAddress

        ipam_pk = IPAddress.objects.filter(
            host=OuterRef("ip_address"),
            parent__namespace=OuterRef("scope__prefix__namespace"),
        ).values("pk")[:1]
        return super().get_queryset().annotate(ipam_ip_pk=Coalesce("ipam_ip_address_id", Subquery(ipam_pk)))

    object_detail_content = ObjectDetailContent(
        panels=(
            ObjectFieldsPanel(
                section=SectionChoices.LEFT_HALF,
                weight=100,
                label="Lease",
                fields="__all__",
                # Surface the best-effort IPAM link (a @property, not a column).
                additional_fields=["ipam_ip"],
                exclude_fields=_BITEMPORAL_EXCLUDE,
                ignore_nonexistent_fields=True,
            ),
        ),
    )


# ---------------------------------------------------------------- BitemporalHistoryView

from django.http import Http404  # noqa: E402  -- grouped with the history view it serves
from django.shortcuts import get_object_or_404, render  # noqa: E402
from django.views import View  # noqa: E402

from nautobot_dhcp_models.bitemporal import BITEMPORAL_ENABLED  # noqa: E402

# Map of URL slug -> model class. Kept here (not in urls.py) so the view can
# do a single import-time lookup without importing every model individually
# in the URL conf.
_HISTORY_MODELS = {}


def _register_history_models():
    """Populate _HISTORY_MODELS lazily to avoid circular imports at module load."""
    if _HISTORY_MODELS:
        return
    from nautobot_dhcp_models import models as m

    _HISTORY_MODELS.update(
        {
            "dhcp-shared-network": m.DHCPSharedNetwork,
            "dhcp-scope": m.DHCPScope,
            "dhcp-pool": m.DHCPPool,
            "dhcp-exclusion": m.DHCPExclusion,
            "dhcp-reservation": m.DHCPReservation,
            "dhcp-prefix-delegation-pool": m.DHCPPrefixDelegationPool,
            "dhcp-delegated-prefix-reservation": m.DHCPDelegatedPrefixReservation,
            "dhcp-client-class": m.DHCPClientClass,
            "dhcp-option": m.DHCPOption,
            "dhcp-lease": m.DHCPLease,
        }
    )


class BitemporalHistoryView(View):
    """
    Render every belief row for one logical object (matched by natural key).

    Compliance/forensics view: "show me everything Nautobot ever believed
    about this DHCP object." Returns rows ordered by `recorded_during.lower`
    ascending so the audit trail reads top-to-bottom.

    Disabled on non-Postgres backends -- on MySQL we never produced more than
    one belief row per natural key, so there's nothing meaningful to show.
    """

    def get(self, request, model_slug, pk):
        """Render the belief history for one object, resolved by ``model_slug``."""
        if not BITEMPORAL_ENABLED:
            raise Http404("Bitemporal history is only available on PostgreSQL deployments.")
        _register_history_models()
        model = _HISTORY_MODELS.get(model_slug)
        if model is None:
            raise Http404(f"Unknown bitemporal model: {model_slug}")

        # Walk natural key off the current row -- if the row is amended-away
        # we still want the history.
        obj = get_object_or_404(model.all_versions, pk=pk)
        rows = list(obj.history())

        natural_key = getattr(model, "natural_key_field_names", ())
        context = {
            "obj": obj,
            "model_name": model._meta.verbose_name,
            "rows": rows,
            "natural_key": natural_key,
            "natural_key_values": {field: getattr(obj, field) for field in natural_key},
        }
        return render(request, "nautobot_dhcp_models/bitemporal_history.html", context)


class DHCPServerDiffView(View):
    """Compare two DHCP servers' config, subnet by subnet -- the migration delta.

    ``GET dhcp-servers/<pk>/diff/?vs=<other_pk>[&as_of=<iso8601>]``. Without
    ``vs`` it renders a server picker. ``as_of`` anchors the comparison at a
    recording-time instant (current beliefs by default), so you can reproduce an
    earlier migration delta after later re-syncs.
    """

    def get(self, request, pk):
        """Render the server picker and, when ``?vs=`` is set, the diff."""
        from django.utils.dateparse import parse_datetime

        from nautobot_dhcp_models import models as m
        from nautobot_dhcp_models.diff import diff_servers

        server_a = get_object_or_404(m.DHCPServer, pk=pk)
        others = m.DHCPServer.objects.exclude(pk=pk).order_by("name")

        vs_pk = request.GET.get("vs")
        as_of_raw = (request.GET.get("as_of") or "").strip()
        anchor = parse_datetime(as_of_raw) if as_of_raw else None

        diff = server_b = None
        if vs_pk:
            server_b = get_object_or_404(m.DHCPServer, pk=vs_pk)
            diff = diff_servers(server_a, server_b, as_of=anchor)

        context = {
            "object": server_a,
            "server_a": server_a,
            "server_b": server_b,
            "others": others,
            "diff": diff,
            "as_of": as_of_raw,
        }
        return render(request, "nautobot_dhcp_models/dhcp_server_diff.html", context)


class DHCPLeaseReserveView(View):
    """Pre-fill a reservation form from a dynamic lease -- the 'make this static' shortcut.

    ``GET dhcp-leases/<pk>/reserve/``. Materializes the leased IP as an
    ``ipam.IPAddress`` (reusing the lease's resolved IPAM address if it already has
    one) and redirects to the reservation add form with the scope, IP, identifier,
    and hostname pre-filled. The IP get-or-create is idempotent: re-running finds
    the existing address rather than duplicating it.
    """

    def get(self, request, pk):
        """Materialize the leased IP and redirect to a pre-filled reservation form."""
        from django.shortcuts import redirect
        from django.urls import reverse
        from django.utils.http import urlencode
        from nautobot.extras.models import Status
        from nautobot.ipam.models import IPAddress, Namespace

        from nautobot_dhcp_models.models import DHCPLease

        lease = get_object_or_404(DHCPLease, pk=pk)
        host = str(lease.ip_address)

        ip = lease.ipam_ip_address
        if ip is None:
            namespace = Namespace.objects.get(name="Global")
            ip = IPAddress.objects.filter(host=host, parent__namespace=namespace).first()
            if ip is None:
                mask = "/128" if ":" in host else "/32"
                ip = IPAddress.objects.create(
                    address=f"{host}{mask}",
                    namespace=namespace,
                    status=Status.objects.get(name="Active"),
                )

        params = {
            "scope": str(lease.scope_id),
            "ip_address": str(ip.pk),
            "return_url": reverse("plugins:nautobot_dhcp_models:dhcpscope", args=[lease.scope_id]),
        }
        if lease.hostname:
            params["hostname"] = lease.hostname
        # Carry the identifier the lease actually has into the matching reservation field.
        if lease.mac_address:
            params["identifier_type"] = "hw-address"
            params["mac_address"] = lease.mac_address
        elif lease.duid:
            params["identifier_type"] = "duid"
            params["duid"] = lease.duid

        add_url = reverse("plugins:nautobot_dhcp_models:dhcpreservation_add")
        return redirect(f"{add_url}?{urlencode(params)}")
