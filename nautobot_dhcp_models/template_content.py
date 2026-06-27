"""Template extensions for nautobot_dhcp_models."""

from django.urls import reverse
from django.utils.html import format_html
from nautobot.apps.ui import TemplateExtension


class DHCPServerCompareButton(TemplateExtension):  # pylint: disable=abstract-method
    """Add a 'Compare config' button to the DHCP Server detail page.

    Entry point to the server-vs-server diff (the MS-vs-Kea migration delta).
    """

    model = "nautobot_dhcp_models.dhcpserver"

    def buttons(self):
        """Render the compare button in the detail-page button bar."""
        obj = self.context["object"]
        url = reverse("plugins:nautobot_dhcp_models:dhcpserver_diff", kwargs={"pk": obj.pk})
        return format_html(
            '<a href="{}" class="btn btn-primary"><i class="mdi mdi-compare-horizontal"></i> Compare config</a>',
            url,
        )


template_extensions = [DHCPServerCompareButton]
