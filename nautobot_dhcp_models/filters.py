"""Filtering for nautobot_dhcp_models."""

import ipaddress

import django_filters
from django.db.models import Q
from nautobot.apps.filters import NautobotFilterSet, SearchFilter

from nautobot_dhcp_models import models
from nautobot_dhcp_models.bitemporal import BITEMPORAL_ENABLED


def _ip_aware_search(text_fields, ip_lookup, mac_field=None):
    """Build a ``q`` search method: text icontains OR an exact address / MAC match.

    A lease/reservation address is a binary (or related) field the default text
    SearchFilter can't reach, so typing an IP into the search box -- "who has
    10.0.129.5?", the most common service-desk lookup -- returned nothing. This
    ORs the usual text fields with an exact address match, but only when the term
    parses as an IP: packing a non-IP string into the binary field would raise, so
    a plain hostname term skips the address clause.

    When ``mac_field`` is given, the term is also matched in its canonical MAC form,
    so a MAC pasted with any separator style (``AA-BB-CC-DD-EE-FF``, ``aabb.ccdd.eeff``)
    finds the colon-lowercase value the store keeps.
    """

    def _search(queryset, name, value):  # noqa: ARG001
        value = (value or "").strip()
        if not value:
            return queryset
        condition = Q()
        for field in text_fields:
            condition |= Q(**{f"{field}__icontains": value})
        try:
            ipaddress.ip_address(value)
            condition |= Q(**{ip_lookup: value})
        except ValueError:
            pass
        if mac_field:
            from nautobot_dhcp_models.ssot.helpers import normalize_mac  # noqa: PLC0415

            normalized = normalize_mac(value)
            if normalized != value.lower():
                condition |= Q(**{f"{mac_field}__icontains": normalized})
        return queryset.filter(condition)

    return _search


def _exact_ip_filter(ip_lookup):
    """Build a filter method matching an exact IP string against a binary/FK address."""

    def _filter(queryset, name, value):  # noqa: ARG001
        value = (value or "").strip()
        if not value:
            return queryset
        try:
            ipaddress.ip_address(value)
        except ValueError:
            return queryset.none()
        return queryset.filter(**{ip_lookup: value})

    return _filter


# django-filter cannot auto-generate a Filter for DateTimeRangeField -- it
# raises AssertionError at FilterSet class-definition time if `fields="__all__"`
# tries to include `valid_during` / `recorded_during`. We exclude them here so
# autogen succeeds; point-in-time querying is provided by the viewset-level
# `?as_of=<iso8601>` param in `BitemporalAPIMixin` (api/views.py), which runs
# before the filterset processes any params. On MySQL the bitemporal fields
# don't exist on the model, so this tuple resolves empty and the `exclude`
# entry is harmless.
BITEMPORAL_FILTERSET_EXCLUDE = ("valid_during", "recorded_during", "entry_id") if BITEMPORAL_ENABLED else ()


class BitemporalFilterSetMixin(django_filters.FilterSet):
    """Declare ``?as_of=<iso8601>`` as a no-op filter so strict mode accepts it.

    The actual as_of belief-window switch happens in
    ``BitemporalAPIMixin.get_queryset()`` (api/views.py) -- but Nautobot
    enables django-filter's strict mode globally, so the filterset
    validates query params first and rejects any param it doesn't
    declare with HTTP 400. Declaring `as_of` here as a method-only
    filter that returns the queryset unchanged lets the param pass
    validation; the viewset's mixin then consumes it for real.

    NOTE: Must inherit from ``django_filters.FilterSet`` (not a plain
    ``object`` mixin) so the FilterSetMetaclass picks up the declared
    ``as_of`` filter -- the metaclass only walks bases that have a
    ``declared_filters`` attribute, which only ``FilterSet`` subclasses do.
    """

    as_of = django_filters.IsoDateTimeFilter(method="_noop_as_of")

    def _noop_as_of(self, queryset, name, value):  # pylint: disable=unused-argument
        # Handled at the viewset layer in BitemporalAPIMixin.get_queryset().
        return queryset


# ---------------------------------------------------------------------------
# Non-bitemporal
# ---------------------------------------------------------------------------


class DHCPServerFilterSet(NautobotFilterSet):
    """Filter for DHCPServer."""

    q = SearchFilter(
        filter_predicates={
            "name": "icontains",
            "description": "icontains",
        }
    )

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPServer
        fields = "__all__"


class DHCPOptionDefinitionFilterSet(NautobotFilterSet):
    """Filter for DHCPOptionDefinition."""

    q = SearchFilter(
        filter_predicates={
            "name": "icontains",
            "space": "icontains",
            "description": "icontains",
        }
    )

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPOptionDefinition
        fields = "__all__"


class DHCPRedundancyGroupFilterSet(NautobotFilterSet):
    """Filter for DHCPRedundancyGroup."""

    q = SearchFilter(
        filter_predicates={
            "name": "icontains",
            "description": "icontains",
        }
    )

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPRedundancyGroup
        fields = "__all__"


class DHCPRedundancyGroupMemberFilterSet(NautobotFilterSet):
    """Filter for DHCPRedundancyGroupMember."""

    q = SearchFilter(
        filter_predicates={
            "group__name": "icontains",
            "server__name": "icontains",
            "url": "icontains",
        }
    )

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPRedundancyGroupMember
        fields = "__all__"


# ---------------------------------------------------------------------------
# Bitemporal
# ---------------------------------------------------------------------------


class DHCPSharedNetworkFilterSet(BitemporalFilterSetMixin, NautobotFilterSet):
    """Filter for DHCPSharedNetwork."""

    q = SearchFilter(
        filter_predicates={
            "name": "icontains",
            "description": "icontains",
            "server__name": "icontains",
        }
    )

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPSharedNetwork
        fields = "__all__"
        exclude = BITEMPORAL_FILTERSET_EXCLUDE


class DHCPScopeFilterSet(BitemporalFilterSetMixin, NautobotFilterSet):
    """Filter for DHCPScope."""

    q = SearchFilter(
        filter_predicates={
            "name": "icontains",
            "description": "icontains",
            "server__name": "icontains",
        }
    )

    min_utilization = django_filters.NumberFilter(method="filter_min_utilization", label="Min utilization %")
    max_utilization = django_filters.NumberFilter(method="filter_max_utilization", label="Max utilization %")

    def _annotated_util(self, queryset):
        # The API viewset binds this same filterset to an un-annotated queryset,
        # so annotate on demand; a plain field_name='utilization_anno' would raise.
        if "utilization_anno" in queryset.query.annotations:
            return queryset
        return queryset.with_utilization()

    def filter_min_utilization(self, queryset, name, value):  # noqa: ARG002
        """Keep scopes at or above ``value`` percent utilization."""
        # NULL utilization (IPv6 / pool-less v4) fails __gte in SQL and drops out.
        if value in (None, "") or not BITEMPORAL_ENABLED:
            return queryset
        return self._annotated_util(queryset).filter(utilization_anno__gte=value)

    def filter_max_utilization(self, queryset, name, value):  # noqa: ARG002
        """Keep scopes at or below ``value`` percent utilization."""
        if value in (None, "") or not BITEMPORAL_ENABLED:
            return queryset
        return self._annotated_util(queryset).filter(utilization_anno__lte=value)

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPScope
        fields = "__all__"
        exclude = BITEMPORAL_FILTERSET_EXCLUDE


class DHCPPoolFilterSet(BitemporalFilterSetMixin, NautobotFilterSet):
    """Filter for DHCPPool."""

    q = SearchFilter(
        filter_predicates={
            "description": "icontains",
            "scope__server__name": "icontains",
            "client_class__name": "icontains",
        }
    )

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPPool
        # start_address / end_address are VarbinaryIPField (BinaryField), which
        # django-filter cannot autogenerate a filter for -- exclude them.
        fields = "__all__"
        exclude = BITEMPORAL_FILTERSET_EXCLUDE + ("start_address", "end_address")


class DHCPExclusionFilterSet(BitemporalFilterSetMixin, NautobotFilterSet):
    """Filter for DHCPExclusion."""

    q = SearchFilter(
        filter_predicates={
            "description": "icontains",
            "scope__server__name": "icontains",
        }
    )

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPExclusion
        fields = "__all__"
        exclude = BITEMPORAL_FILTERSET_EXCLUDE + ("start_address", "end_address")


class DHCPReservationFilterSet(BitemporalFilterSetMixin, NautobotFilterSet):
    """Filter for DHCPReservation."""

    # ip_address is a FK to IPAM's IPAddress; reach its host through __host so the
    # search box and the address filter work on the IP string, not the pk.
    q = django_filters.CharFilter(
        method=_ip_aware_search(
            ["hostname", "mac_address", "description"], "ip_address__host", mac_field="mac_address"
        ),
        label="Search",
    )
    address = django_filters.CharFilter(method=_exact_ip_filter("ip_address__host"), label="IP Address")

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPReservation
        fields = "__all__"
        exclude = BITEMPORAL_FILTERSET_EXCLUDE


class DHCPPrefixDelegationPoolFilterSet(BitemporalFilterSetMixin, NautobotFilterSet):
    """Filter for DHCPPrefixDelegationPool."""

    q = SearchFilter(
        filter_predicates={
            "description": "icontains",
            "scope__server__name": "icontains",
        }
    )

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPPrefixDelegationPool
        # prefix / excluded_prefix are VarbinaryIPField (BinaryField), which
        # django-filter cannot autogenerate a filter for -- exclude them.
        fields = "__all__"
        exclude = BITEMPORAL_FILTERSET_EXCLUDE + ("prefix", "excluded_prefix")


class DHCPDelegatedPrefixReservationFilterSet(BitemporalFilterSetMixin, NautobotFilterSet):
    """Filter for DHCPDelegatedPrefixReservation."""

    q = SearchFilter(
        filter_predicates={
            "hostname": "icontains",
            "duid": "icontains",
            "description": "icontains",
        }
    )

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPDelegatedPrefixReservation
        fields = "__all__"
        exclude = BITEMPORAL_FILTERSET_EXCLUDE + ("delegated_prefix", "excluded_prefix")


class DHCPClientClassFilterSet(BitemporalFilterSetMixin, NautobotFilterSet):
    """Filter for DHCPClientClass."""

    q = SearchFilter(
        filter_predicates={
            "name": "icontains",
            "description": "icontains",
            "server__name": "icontains",
        }
    )

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPClientClass
        fields = "__all__"
        exclude = BITEMPORAL_FILTERSET_EXCLUDE


class DHCPOptionFilterSet(BitemporalFilterSetMixin, NautobotFilterSet):
    """Filter for DHCPOption."""

    q = SearchFilter(
        filter_predicates={
            "value": "icontains",
            "option_definition__name": "icontains",
        }
    )

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPOption
        fields = "__all__"
        exclude = BITEMPORAL_FILTERSET_EXCLUDE


class DHCPLeaseFilterSet(BitemporalFilterSetMixin, NautobotFilterSet):
    """Filter for DHCPLease."""

    q = django_filters.CharFilter(
        method=_ip_aware_search(["hostname", "mac_address", "description"], "ip_address", mac_field="mac_address"),
        label="Search",
    )
    # Dedicated, combinable exact-IP filter (the search box handles IP too, but this
    # is discoverable in Add Filters and URL-addressable: ?address=10.0.129.5).
    address = django_filters.CharFilter(method=_exact_ip_filter("ip_address"), label="IP Address")

    class Meta:
        """Meta attributes for filter."""

        model = models.DHCPLease
        # ip_address is a VarbinaryIPField (BinaryField), which django-filter
        # cannot autogenerate a filter for -- exclude it (searched via q/address above).
        fields = "__all__"
        exclude = BITEMPORAL_FILTERSET_EXCLUDE + ("ip_address",)
