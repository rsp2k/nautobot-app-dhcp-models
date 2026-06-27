"""Tests for diff_servers -- the MS-vs-Kea style config delta."""

import time
import unittest

from nautobot.apps.testing import TestCase
from nautobot.ipam.models import Prefix

from nautobot_dhcp_models import models
from nautobot_dhcp_models.bitemporal import BITEMPORAL_ENABLED
from nautobot_dhcp_models.diff import diff_servers
from nautobot_dhcp_models.tests import setup_dhcp_fixtures


class DiffServersTests(TestCase):
    """Two servers, same/different subnets, compared by prefix."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)  # server "ms01..." with scope on cls.prefix (10.0.0.0/24) + scope2 (10.0.1.0/24)
        # A second server with the SAME 10.0.0.0/24 (different lease) + a unique subnet.
        cls.server_b = models.DHCPServer.objects.create(name="kea01", vendor="kea", status=cls.status)
        cls.scope_b = models.DHCPScope.objects.create(
            server=cls.server_b, prefix=cls.prefix, name="LAN", default_lease_time=691200
        )
        cls.prefix3 = Prefix.objects.create(
            prefix="10.0.2.0/24", namespace=cls.namespace, type="Network", status=cls.status
        )
        cls.scope_b2 = models.DHCPScope.objects.create(server=cls.server_b, prefix=cls.prefix3, name="DMZ")

    def test_added_removed_changed(self):
        d = diff_servers(self.server, self.server_b)
        self.assertEqual({f.prefix for f in d.added}, {"10.0.2.0/24"})  # only on B
        self.assertEqual({f.prefix for f in d.removed}, {"10.0.1.0/24"})  # only on A
        self.assertEqual([c.prefix for c in d.changed], ["10.0.0.0/24"])  # both, differ
        self.assertIn("default_lease_time", d.changed[0].fields_changed)
        self.assertTrue(d.has_drift)

    def test_pool_and_reservation_diffs_surface(self):
        models.DHCPPool.objects.create(scope=self.scope, start_address="10.0.0.10", end_address="10.0.0.100")
        models.DHCPPool.objects.create(scope=self.scope_b, start_address="10.0.0.10", end_address="10.0.0.200")
        models.DHCPReservation.objects.create(scope=self.scope, ip_address=self.ip1, mac_address="aa:bb:cc:dd:ee:01")
        d = diff_servers(self.server, self.server_b)
        change = next(c for c in d.changed if c.prefix == "10.0.0.0/24")
        self.assertIn("pools", change.fields_changed)
        self.assertIn("reservations", change.fields_changed)
        # Pool end address differs between the two servers.
        self.assertNotEqual(change.before.pools, change.after.pools)

    def test_identical_servers_have_no_drift(self):
        # Compare a server to itself -> every subnet matches.
        d = diff_servers(self.server, self.server)
        self.assertFalse(d.has_drift)
        self.assertEqual(d.unchanged_count, 2)

    @unittest.skipUnless(BITEMPORAL_ENABLED, "as_of requires PostgreSQL")
    def test_as_of_reproduces_prior_belief(self):
        # Capture an instant, then amend B's lease so "now" differs from "then".
        time.sleep(0.01)
        anchor = __import__("django.utils.timezone", fromlist=["now"]).now()
        time.sleep(0.01)
        self.scope_b.amend(default_lease_time=43200)

        now_diff = diff_servers(self.server, self.server_b)
        then_diff = diff_servers(self.server, self.server_b, as_of=anchor)
        # Both still see 10.0.0.0/24 as changed, but the *after* lease differs by anchor.
        now_change = next(c for c in now_diff.changed if c.prefix == "10.0.0.0/24")
        then_change = next(c for c in then_diff.changed if c.prefix == "10.0.0.0/24")
        self.assertEqual(now_change.after.default_lease_time, 43200)
        self.assertEqual(then_change.after.default_lease_time, 691200)
