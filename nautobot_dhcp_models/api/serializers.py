"""API serializers for nautobot_dhcp_models."""

from drf_spectacular.utils import extend_schema_field
from nautobot.apps.api import NautobotModelSerializer
from rest_framework import serializers

from nautobot_dhcp_models import models
from nautobot_dhcp_models.bitemporal import BITEMPORAL_ENABLED


@extend_schema_field(
    {
        "type": "object",
        "nullable": True,
        "readOnly": True,
        "description": "A half-open time window [lower, upper). A null bound is unbounded (-inf / +inf).",
        "properties": {
            "lower": {"type": "string", "format": "date-time", "nullable": True},
            "upper": {"type": "string", "format": "date-time", "nullable": True},
        },
    }
)
class BeliefWindowField(serializers.Field):
    """Read-only representation of a PostgreSQL ``tstzrange`` window.

    ``valid_during`` and ``recorded_during`` are managed by the bitemporal
    sequenced-amend logic, never written through the API, so this field is
    read-only. drf-spectacular cannot infer a schema for ``DateTimeRangeField``
    (it logs a W002 and falls back to "string"); annotating the field gives the
    OpenAPI schema an accurate object type.
    """

    def to_representation(self, value):
        """Render the range as ``{lower, upper}`` ISO-8601 timestamps."""
        if value is None:
            return None
        return {
            "lower": value.lower.isoformat() if value.lower is not None else None,
            "upper": value.upper.isoformat() if value.upper is not None else None,
        }

    def to_internal_value(self, data):
        """Read-only: never accept inbound values."""
        raise serializers.SkipField()


class BitemporalSerializerMixin(NautobotModelSerializer):
    """Base serializer that types the bitemporal belief-window fields for OpenAPI.

    The two range fields only exist on the model on PostgreSQL, so they are only
    declared there; on the MySQL no-op path they are absent and ``__all__``
    simply doesn't include them.
    """

    if BITEMPORAL_ENABLED:
        valid_during = BeliefWindowField(read_only=True)
        recorded_during = BeliefWindowField(read_only=True)


class DHCPServerSerializer(NautobotModelSerializer):
    """DHCPServer Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcpserver-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPServer
        fields = "__all__"


class DHCPOptionDefinitionSerializer(NautobotModelSerializer):
    """DHCPOptionDefinition Serializer."""

    url = serializers.HyperlinkedIdentityField(
        view_name="plugins-api:nautobot_dhcp_models-api:dhcpoptiondefinition-detail"
    )

    class Meta:
        """Meta attributes."""

        model = models.DHCPOptionDefinition
        fields = "__all__"


class DHCPRedundancyGroupSerializer(NautobotModelSerializer):
    """DHCPRedundancyGroup Serializer."""

    url = serializers.HyperlinkedIdentityField(
        view_name="plugins-api:nautobot_dhcp_models-api:dhcpredundancygroup-detail"
    )

    class Meta:
        """Meta attributes."""

        model = models.DHCPRedundancyGroup
        fields = "__all__"


class DHCPRedundancyGroupMemberSerializer(NautobotModelSerializer):
    """DHCPRedundancyGroupMember Serializer."""

    url = serializers.HyperlinkedIdentityField(
        view_name="plugins-api:nautobot_dhcp_models-api:dhcpredundancygroupmember-detail"
    )

    class Meta:
        """Meta attributes."""

        model = models.DHCPRedundancyGroupMember
        fields = "__all__"


class DHCPSharedNetworkSerializer(BitemporalSerializerMixin):
    """DHCPSharedNetwork Serializer."""

    url = serializers.HyperlinkedIdentityField(
        view_name="plugins-api:nautobot_dhcp_models-api:dhcpsharednetwork-detail"
    )

    class Meta:
        """Meta attributes."""

        model = models.DHCPSharedNetwork
        fields = "__all__"


class DHCPScopeSerializer(BitemporalSerializerMixin):
    """DHCPScope Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcpscope-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPScope
        fields = "__all__"


class DHCPPoolSerializer(BitemporalSerializerMixin):
    """DHCPPool Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcppool-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPPool
        fields = "__all__"


class DHCPExclusionSerializer(BitemporalSerializerMixin):
    """DHCPExclusion Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcpexclusion-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPExclusion
        fields = "__all__"


class DHCPReservationSerializer(BitemporalSerializerMixin):
    """DHCPReservation Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcpreservation-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPReservation
        fields = "__all__"


class DHCPPrefixDelegationPoolSerializer(BitemporalSerializerMixin):
    """DHCPPrefixDelegationPool Serializer."""

    url = serializers.HyperlinkedIdentityField(
        view_name="plugins-api:nautobot_dhcp_models-api:dhcpprefixdelegationpool-detail"
    )

    class Meta:
        """Meta attributes."""

        model = models.DHCPPrefixDelegationPool
        fields = "__all__"


class DHCPDelegatedPrefixReservationSerializer(BitemporalSerializerMixin):
    """DHCPDelegatedPrefixReservation Serializer."""

    url = serializers.HyperlinkedIdentityField(
        view_name="plugins-api:nautobot_dhcp_models-api:dhcpdelegatedprefixreservation-detail"
    )

    class Meta:
        """Meta attributes."""

        model = models.DHCPDelegatedPrefixReservation
        fields = "__all__"


class DHCPClientClassSerializer(BitemporalSerializerMixin):
    """DHCPClientClass Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcpclientclass-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPClientClass
        fields = "__all__"


class DHCPOptionSerializer(BitemporalSerializerMixin):
    """DHCPOption Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcpoption-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPOption
        fields = "__all__"


class DHCPLeaseSerializer(BitemporalSerializerMixin):
    """DHCPLease Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcplease-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPLease
        fields = "__all__"
