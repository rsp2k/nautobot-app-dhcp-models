"""Smoke tests for the UI and REST surface: list/add/detail/history/API render."""

from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from nautobot.apps.testing import TestCase

from nautobot_dhcp_models import models
from nautobot_dhcp_models.bitemporal import BITEMPORAL_ENABLED
from nautobot_dhcp_models.tests import setup_dhcp_fixtures

# model_slug for list/add URL names = lowercased class name.
ALL_MODELS = [
    "dhcpserver",
    "dhcpoptiondefinition",
    "dhcpredundancygroup",
    "dhcpredundancygroupmember",
    "dhcpsharednetwork",
    "dhcpscope",
    "dhcppool",
    "dhcpexclusion",
    "dhcpreservation",
    "dhcpprefixdelegationpool",
    "dhcpdelegatedprefixreservation",
    "dhcpclientclass",
    "dhcpoption",
    "dhcplease",
]


class UISmokeTests(TestCase):
    """Each list and add view renders for a superuser, plus the API and history view."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)

    def setUp(self):
        super().setUp()
        self.user = get_user_model().objects.create_superuser(username="dhcp-admin", password="x")  # noqa: S106
        self.client = Client()
        self.client.force_login(self.user)

    def test_list_views_render(self):
        for slug in ALL_MODELS:
            url = reverse(f"plugins:nautobot_dhcp_models:{slug}_list")
            with self.subTest(view=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_add_views_render(self):
        for slug in ALL_MODELS:
            url = reverse(f"plugins:nautobot_dhcp_models:{slug}_add")
            with self.subTest(view=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_detail_view_renders(self):
        url = reverse("plugins:nautobot_dhcp_models:dhcpscope", kwargs={"pk": self.scope.pk})
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_api_list_endpoints_render(self):
        # Router basenames are the lowercased model class names.
        for basename in [
            "dhcpserver",
            "dhcpscope",
            "dhcplease",
            "dhcpoption",
            "dhcpprefixdelegationpool",
            "dhcpdelegatedprefixreservation",
            "dhcpredundancygroup",
            "dhcpredundancygroupmember",
        ]:
            url = reverse(f"plugins-api:nautobot_dhcp_models-api:{basename}-list")
            with self.subTest(api=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_bitemporal_history_view(self):
        if not BITEMPORAL_ENABLED:
            self.skipTest("history view is Postgres-only")
        self.scope.amend(description="v2")
        url = reverse(
            "plugins:nautobot_dhcp_models:bitemporal_history",
            kwargs={"model_slug": "dhcp-scope", "pk": self.scope.pk},
        )
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Belief History")

    def test_server_diff_view(self):
        # Picker (no ?vs) renders.
        url = reverse("plugins:nautobot_dhcp_models:dhcpserver_diff", kwargs={"pk": self.server.pk})
        self.assertEqual(self.client.get(url).status_code, 200)
        # With ?vs= a second server, the diff renders the delta.
        other = models.DHCPServer.objects.create(name="kea01", vendor="kea", status=self.status)
        models.DHCPScope.objects.create(server=other, prefix=self.prefix, default_lease_time=43200)
        resp = self.client.get(url, {"vs": str(other.pk)})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Configured differently")
