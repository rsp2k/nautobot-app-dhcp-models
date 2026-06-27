"""Unit tests for nautobot_dhcp_models app."""

from django.contrib.contenttypes.models import ContentType
from nautobot.extras.models import Status
from nautobot.ipam.models import IPAddress, Namespace, Prefix

from nautobot_dhcp_models import models


def setup_dhcp_fixtures(cls):
    """Populate a class with IPAM + a DHCP server + two scopes for reuse in tests.

    Sets: cls.status, cls.namespace, cls.prefix, cls.prefix2, cls.ip1, cls.ip2,
    cls.server, cls.scope, cls.scope2.
    """
    cls.status = Status.objects.get(name="Active")
    cls.status.content_types.add(ContentType.objects.get_for_model(models.DHCPServer))

    cls.namespace = Namespace.objects.get(name="Global")
    cls.prefix = Prefix.objects.create(prefix="10.0.0.0/24", namespace=cls.namespace, type="Network", status=cls.status)
    cls.prefix2 = Prefix.objects.create(
        prefix="10.0.1.0/24", namespace=cls.namespace, type="Network", status=cls.status
    )
    cls.ip1 = IPAddress.objects.create(address="10.0.0.10/32", namespace=cls.namespace, status=cls.status)
    cls.ip2 = IPAddress.objects.create(address="10.0.0.11/32", namespace=cls.namespace, status=cls.status)

    cls.server = models.DHCPServer.objects.create(name="ms01.example", vendor="microsoft", status=cls.status)
    cls.scope = models.DHCPScope.objects.create(server=cls.server, prefix=cls.prefix, name="LAN")
    cls.scope2 = models.DHCPScope.objects.create(server=cls.server, prefix=cls.prefix2, name="LAN2")
