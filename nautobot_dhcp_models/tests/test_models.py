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

    def test_scope_accepts_ipv6_prefix_and_derives_family(self):
        v6 = Prefix.objects.create(prefix="2001:db8::/64", namespace=self.namespace, type="Network", status=self.status)
        scope = models.DHCPScope.objects.create(server=self.server, prefix=v6, name="v6-lan")
        self.assertEqual(scope.family, 6)

    def test_v6_scope_rejects_v4_pxe_fields(self):
        v6 = Prefix.objects.create(
            prefix="2001:db8:1::/64", namespace=self.namespace, type="Network", status=self.status
        )
        scope = models.DHCPScope(server=self.server, prefix=v6, next_server="192.0.2.1")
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

    def test_redundancy_group_and_member(self):
        grp = models.DHCPRedundancyGroup.objects.create(
            name="failover-floor1", mode="hot-standby", mclt=3600, state_switch_interval=60
        )
        member = models.DHCPRedundancyGroupMember.objects.create(
            group=grp, server=self.server, role="primary", url="https://ms01.example:647"
        )
        # A scope can be protected by the relationship.
        self.scope.redundancy_group = grp
        self.scope.save()
        self.assertEqual(str(grp), "failover-floor1")
        self.assertIn("primary", str(member))
        self.assertEqual(self.scope.redundancy_group, grp)
        self.assertIn(member, grp.members.all())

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
        # v4 leases default to the neutral 'na' binding type.
        self.assertEqual(lease.lease_type, "na")


class DHCPv6ModelTests(TestCase):
    """DHCPv6 + prefix-delegation models, validation, and family inheritance."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)
        cls.prefix6 = Prefix.objects.create(
            prefix="2001:db8:100::/64", namespace=cls.namespace, type="Network", status=cls.status
        )
        cls.scope6 = models.DHCPScope.objects.create(
            server=cls.server,
            prefix=cls.prefix6,
            name="v6-lan",
            preferred_lifetime=3600,
            rapid_commit=True,
            relay_addresses=["2001:db8:100::1"],
            pd_allocator="iterative",
            reservations_out_of_pool=True,
        )

    def test_pool_and_lease_inherit_v6_family(self):
        pool = models.DHCPPool.objects.create(
            scope=self.scope6, start_address="2001:db8:100::1000", end_address="2001:db8:100::2000"
        )
        lease = models.DHCPLease.objects.create(
            scope=self.scope6, ip_address="2001:db8:100::1500", lease_type="na", duid="00:03:00:01:aa:bb:cc:dd:ee:01"
        )
        self.assertEqual(pool.family, 6)
        self.assertEqual(lease.family, 6)

    def test_pd_pool(self):
        pdp = models.DHCPPrefixDelegationPool.objects.create(
            scope=self.scope6, prefix="2001:db8:cafe::", prefix_length=48, delegated_length=56
        )
        self.assertEqual(pdp.family, 6)
        self.assertIn("/56", str(pdp))

    def test_pd_pool_rejects_shorter_delegation(self):
        pdp = models.DHCPPrefixDelegationPool(
            scope=self.scope6, prefix="2001:db8:dead::", prefix_length=56, delegated_length=48
        )
        with self.assertRaises(ValidationError):
            pdp.full_clean()

    def test_delegated_prefix_reservation_by_duid(self):
        pdr = models.DHCPDelegatedPrefixReservation.objects.create(
            scope=self.scope6,
            delegated_prefix="2001:db8:cafe:100::",
            delegated_prefix_length=56,
            identifier_type="duid",
            duid="00:03:00:01:aa:bb:cc:dd:ee:ff",
        )
        self.assertEqual(pdr.family, 6)
        self.assertIn("00:03:00:01", str(pdr))

    def test_delegated_prefix_reservation_rejects_v4_identifier(self):
        pdr = models.DHCPDelegatedPrefixReservation(
            scope=self.scope6,
            delegated_prefix="2001:db8:cafe:200::",
            delegated_prefix_length=56,
            identifier_type="client-id",
        )
        with self.assertRaises(ValidationError):
            pdr.full_clean()

    def test_v6_reservation_requires_v6_identifier(self):
        from nautobot.ipam.models import IPAddress

        v6ip = IPAddress.objects.create(
            address="2001:db8:100::55/128", namespace=self.namespace, status=self.status
        )
        res = models.DHCPReservation(scope=self.scope6, ip_address=v6ip, identifier_type="client-id")
        with self.assertRaises(ValidationError):
            res.full_clean()

    def test_option_on_pd_pool(self):
        pdp = models.DHCPPrefixDelegationPool.objects.create(
            scope=self.scope6, prefix="2001:db8:beef::", prefix_length=48, delegated_length=56
        )
        optdef = models.DHCPOptionDefinition.objects.create(
            code=23, name="dns-servers", space="dhcp6", data_type="ipv6-address"
        )
        opt = models.DHCPOption.objects.create(pd_pool=pdp, option_definition=optdef, value="2001:db8::53")
        self.assertEqual(opt._parent(), pdp)
