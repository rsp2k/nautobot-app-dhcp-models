"""API serializers for nautobot_dhcp_models."""

from nautobot.apps.api import NautobotModelSerializer
from rest_framework import serializers

from nautobot_dhcp_models import models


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


class DHCPSharedNetworkSerializer(NautobotModelSerializer):
    """DHCPSharedNetwork Serializer."""

    url = serializers.HyperlinkedIdentityField(
        view_name="plugins-api:nautobot_dhcp_models-api:dhcpsharednetwork-detail"
    )

    class Meta:
        """Meta attributes."""

        model = models.DHCPSharedNetwork
        fields = "__all__"


class DHCPScopeSerializer(NautobotModelSerializer):
    """DHCPScope Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcpscope-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPScope
        fields = "__all__"


class DHCPPoolSerializer(NautobotModelSerializer):
    """DHCPPool Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcppool-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPPool
        fields = "__all__"


class DHCPExclusionSerializer(NautobotModelSerializer):
    """DHCPExclusion Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcpexclusion-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPExclusion
        fields = "__all__"


class DHCPReservationSerializer(NautobotModelSerializer):
    """DHCPReservation Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcpreservation-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPReservation
        fields = "__all__"


class DHCPClientClassSerializer(NautobotModelSerializer):
    """DHCPClientClass Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcpclientclass-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPClientClass
        fields = "__all__"


class DHCPOptionSerializer(NautobotModelSerializer):
    """DHCPOption Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcpoption-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPOption
        fields = "__all__"


class DHCPLeaseSerializer(NautobotModelSerializer):
    """DHCPLease Serializer."""

    url = serializers.HyperlinkedIdentityField(view_name="plugins-api:nautobot_dhcp_models-api:dhcplease-detail")

    class Meta:
        """Meta attributes."""

        model = models.DHCPLease
        fields = "__all__"
