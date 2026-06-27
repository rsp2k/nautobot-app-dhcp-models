"""Smoke tests: every model can be created and wired to its relations."""

from django.core.exceptions import ValidationError
from nautobot.apps.testing import TestCase
from nautobot.ipam.models import Prefix

from nautobot_dhcp_models import models
from nautobot_dhcp_models.tests import setup_dhcp_fixtures


class DHCPModelSmokeTests(TestCase):
    """Create one of each model and assert basic wiring."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)

    def test_server(self):
        self.assertEqual(str(self.server), "ms01.example")
        self.assertEqual(self.server.vendor, "microsoft")

    def test_scope_derives_family_and_str(self):
        self.assertEqual(self.scope.family, 4)
        self.assertIn("LAN", str(self.scope))

    def test_scope_rejects_ipv6_prefix(self):
        v6 = Prefix.objects.create(prefix="2001:db8::/64", namespace=self.namespace, type="Network", status=self.status)
        scope = models.DHCPScope(server=self.server, prefix=v6)
        with self.assertRaises(ValidationError):
            scope.full_clean()

    def test_shared_network(self):
        sn = models.DHCPSharedNetwork.objects.create(server=self.server, name="floor-1")
        self.scope.shared_network = sn
        self.scope.save()
        self.assertEqual(self.scope.shared_network, sn)

    def test_pool_and_exclusion(self):
        pool = models.DHCPPool.objects.create(scope=self.scope, start_address="10.0.0.100", end_address="10.0.0.200")
        excl = models.DHCPExclusion.objects.create(
            scope=self.scope, start_address="10.0.0.150", end_address="10.0.0.160"
        )
        self.assertIn("10.0.0.100", str(pool))
        self.assertIn("exclude", str(excl))

    def test_reservation(self):
        res = models.DHCPReservation.objects.create(
            scope=self.scope, ip_address=self.ip1, mac_address="aa:bb:cc:dd:ee:01", hostname="printer"
        )
        self.assertEqual(res.family, 4)
        self.assertIn("aa:bb:cc:dd:ee:01", str(res))

    def test_client_class(self):
        cc = models.DHCPClientClass.objects.create(
            server=self.server,
            name="voip",
            match_type="vendor-class",
            test_expression="substring(option[60].hex,0,3)=='abc'",
        )
        self.assertIn("voip", str(cc))

    def test_option_definition_and_option(self):
        optdef = models.DHCPOptionDefinition.objects.create(
            code=3, name="routers", space="dhcp4", data_type="ipv4-address"
        )
        opt = models.DHCPOption.objects.create(scope=self.scope, option_definition=optdef, value="10.0.0.1")
        self.assertEqual(opt._parent(), self.scope)

    def test_option_requires_exactly_one_parent(self):
        optdef = models.DHCPOptionDefinition.objects.create(code=3, name="routers")
        opt = models.DHCPOption(option_definition=optdef, value="10.0.0.1")  # no parent
        with self.assertRaises(ValidationError):
            opt.clean()

    def test_lease(self):
        lease = models.DHCPLease.objects.create(
            scope=self.scope, ip_address="10.0.0.80", mac_address="aa:bb:cc:00:00:80", lease_state="active"
        )
        self.assertIn("10.0.0.80", str(lease))
        self.assertEqual(lease.lease_state, "active")
