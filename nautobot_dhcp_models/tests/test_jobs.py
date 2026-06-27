"""Tests for the DHCPServerConfigDiff job."""

from nautobot.apps.testing import TestCase

from nautobot_dhcp_models import models
from nautobot_dhcp_models.diff import diff_servers
from nautobot_dhcp_models.jobs import ConfigDriftError, DHCPServerConfigDiff, summarize
from nautobot_dhcp_models.tests import setup_dhcp_fixtures


class DHCPServerConfigDiffJobTests(TestCase):
    """server (A) has 10.0.0.0/24 + 10.0.1.0/24; kea01 (B) has 10.0.0.0/24 (diff lease)."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)
        cls.server_b = models.DHCPServer.objects.create(name="kea01", vendor="kea", status=cls.status)
        cls.scope_b = models.DHCPScope.objects.create(server=cls.server_b, prefix=cls.prefix, default_lease_time=691200)

    def test_summarize(self):
        summary = summarize(diff_servers(self.server, self.server_b))
        self.assertTrue(summary["has_drift"])
        self.assertIn("10.0.0.0/24", summary["changed"])
        self.assertIn("default_lease_time", summary["changed"]["10.0.0.0/24"])
        self.assertIn("10.0.1.0/24", summary["removed"])

    def test_job_run_returns_summary(self):
        summary = DHCPServerConfigDiff().run(server_a=self.server, server_b=self.server_b)
        self.assertTrue(summary["has_drift"])
        self.assertIn("10.0.1.0/24", summary["removed"])
        self.assertEqual(list(summary["changed"]), ["10.0.0.0/24"])

    def test_fail_on_drift_raises(self):
        with self.assertRaises(ConfigDriftError):
            DHCPServerConfigDiff().run(server_a=self.server, server_b=self.server_b, fail_on_drift=True)

    def test_no_drift_does_not_raise(self):
        # Compare a server to itself -> no drift -> fail_on_drift is a no-op.
        summary = DHCPServerConfigDiff().run(server_a=self.server, server_b=self.server, fail_on_drift=True)
        self.assertFalse(summary["has_drift"])
