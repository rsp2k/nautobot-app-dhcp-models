"""API views for nautobot_dhcp_models."""

from django.utils.dateparse import parse_datetime
from nautobot.apps.api import NautobotModelViewSet
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ParseError
from rest_framework.response import Response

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
from nautobot_dhcp_models.bitemporal import BITEMPORAL_ENABLED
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


class BitemporalAPIMixin:
    """
    REST extensions for bitemporal models.

    - ``?as_of=<iso8601>`` on list endpoints returns the belief state
      Nautobot held at the given instant.
    - ``GET <detail>/history/`` returns every belief row sharing this row's
      natural key, oldest first.

    Both extensions are no-ops on MySQL (BITEMPORAL_ENABLED is False).
    """

    def get_queryset(self):
        """Apply the ``?as_of=<iso8601>`` belief-window switch when present."""
        qs = super().get_queryset()
        if not BITEMPORAL_ENABLED:
            return qs
        as_of = self.request.query_params.get("as_of") if hasattr(self, "request") else None
        if not as_of:
            return qs
        parsed = parse_datetime(as_of)
        if parsed is None:
            raise ParseError(detail="`as_of` must be an ISO 8601 datetime (e.g. 2026-05-27T12:00:00Z).")
        # Switch to the all-versions manager since we're reaching beyond
        # the current belief slice. Filter on recorded_during__contains.
        model = qs.model
        return model.all_versions.filter(recorded_during__contains=parsed)

    @action(detail=True, methods=["get"], url_path="history")
    def history(self, request, *args, **kwargs):
        """Return every belief row that shares this row's natural key, oldest first."""
        if not BITEMPORAL_ENABLED:
            return Response(
                {"detail": "Bitemporal history is only available on PostgreSQL."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        obj = self.get_object()
        rows = obj.history()
        serializer = self.get_serializer(rows, many=True)
        return Response(serializer.data)


# ---------------------------------------------------------------------------
# Non-bitemporal
# ---------------------------------------------------------------------------


class DHCPServerViewSet(NautobotModelViewSet):
    """DHCPServer API ViewSet."""

    queryset = DHCPServer.objects.all()
    serializer_class = DHCPServerSerializer
    filterset_class = DHCPServerFilterSet
    lookup_field = "pk"


class DHCPOptionDefinitionViewSet(NautobotModelViewSet):
    """DHCPOptionDefinition API ViewSet."""

    queryset = DHCPOptionDefinition.objects.all()
    serializer_class = DHCPOptionDefinitionSerializer
    filterset_class = DHCPOptionDefinitionFilterSet
    lookup_field = "pk"


class DHCPRedundancyGroupViewSet(NautobotModelViewSet):
    """DHCPRedundancyGroup API ViewSet."""

    queryset = DHCPRedundancyGroup.objects.all()
    serializer_class = DHCPRedundancyGroupSerializer
    filterset_class = DHCPRedundancyGroupFilterSet
    lookup_field = "pk"


class DHCPRedundancyGroupMemberViewSet(NautobotModelViewSet):
    """DHCPRedundancyGroupMember API ViewSet."""

    queryset = DHCPRedundancyGroupMember.objects.all()
    serializer_class = DHCPRedundancyGroupMemberSerializer
    filterset_class = DHCPRedundancyGroupMemberFilterSet
    lookup_field = "pk"


# ---------------------------------------------------------------------------
# Bitemporal
# ---------------------------------------------------------------------------


class DHCPSharedNetworkViewSet(BitemporalAPIMixin, NautobotModelViewSet):
    """DHCPSharedNetwork API ViewSet."""

    queryset = DHCPSharedNetwork.objects.all()
    serializer_class = DHCPSharedNetworkSerializer
    filterset_class = DHCPSharedNetworkFilterSet
    lookup_field = "pk"


class DHCPScopeViewSet(BitemporalAPIMixin, NautobotModelViewSet):
    """DHCPScope API ViewSet."""

    queryset = DHCPScope.objects.all()
    serializer_class = DHCPScopeSerializer
    filterset_class = DHCPScopeFilterSet
    lookup_field = "pk"


class DHCPPoolViewSet(BitemporalAPIMixin, NautobotModelViewSet):
    """DHCPPool API ViewSet."""

    queryset = DHCPPool.objects.all()
    serializer_class = DHCPPoolSerializer
    filterset_class = DHCPPoolFilterSet
    lookup_field = "pk"


class DHCPExclusionViewSet(BitemporalAPIMixin, NautobotModelViewSet):
    """DHCPExclusion API ViewSet."""

    queryset = DHCPExclusion.objects.all()
    serializer_class = DHCPExclusionSerializer
    filterset_class = DHCPExclusionFilterSet
    lookup_field = "pk"


class DHCPReservationViewSet(BitemporalAPIMixin, NautobotModelViewSet):
    """DHCPReservation API ViewSet."""

    queryset = DHCPReservation.objects.all()
    serializer_class = DHCPReservationSerializer
    filterset_class = DHCPReservationFilterSet
    lookup_field = "pk"


class DHCPPrefixDelegationPoolViewSet(BitemporalAPIMixin, NautobotModelViewSet):
    """DHCPPrefixDelegationPool API ViewSet."""

    queryset = DHCPPrefixDelegationPool.objects.all()
    serializer_class = DHCPPrefixDelegationPoolSerializer
    filterset_class = DHCPPrefixDelegationPoolFilterSet
    lookup_field = "pk"


class DHCPDelegatedPrefixReservationViewSet(BitemporalAPIMixin, NautobotModelViewSet):
    """DHCPDelegatedPrefixReservation API ViewSet."""

    queryset = DHCPDelegatedPrefixReservation.objects.all()
    serializer_class = DHCPDelegatedPrefixReservationSerializer
    filterset_class = DHCPDelegatedPrefixReservationFilterSet
    lookup_field = "pk"


class DHCPClientClassViewSet(BitemporalAPIMixin, NautobotModelViewSet):
    """DHCPClientClass API ViewSet."""

    queryset = DHCPClientClass.objects.all()
    serializer_class = DHCPClientClassSerializer
    filterset_class = DHCPClientClassFilterSet
    lookup_field = "pk"


class DHCPOptionViewSet(BitemporalAPIMixin, NautobotModelViewSet):
    """DHCPOption API ViewSet."""

    queryset = DHCPOption.objects.all()
    serializer_class = DHCPOptionSerializer
    filterset_class = DHCPOptionFilterSet
    lookup_field = "pk"


class DHCPLeaseViewSet(BitemporalAPIMixin, NautobotModelViewSet):
    """DHCPLease API ViewSet."""

    queryset = DHCPLease.objects.all()
    serializer_class = DHCPLeaseSerializer
    filterset_class = DHCPLeaseFilterSet
    lookup_field = "pk"
