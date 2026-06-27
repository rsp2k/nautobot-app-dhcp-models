"""App declaration for nautobot_dhcp_models."""

from importlib import metadata

from nautobot.apps import ConstanceConfigItem, NautobotAppConfig

try:
    __version__ = metadata.version("nautobot-dhcp-models")
except metadata.PackageNotFoundError:  # pragma: no cover -- running from source (e.g. adapter unit tests)
    __version__ = "0.0.0+unknown"

# nautobot.core.cli places preprocessed settings in a nautobot_config module before
# loading Django. Mirroring the DNS-models app, we reach into it to register an extra
# Constance field type before NautobotAppConfig.constance_config is processed.
try:
    import nautobot_config as settings

    NAUTOBOT_CONFIG_LOADED = True
except ImportError:
    NAUTOBOT_CONFIG_LOADED = False

constance_additional_fields = {
    "show_dhcp_panel": [
        "django.forms.fields.ChoiceField",
        {
            "widget": "django.forms.Select",
            "choices": [
                ("always", "Always"),
                ("if_present", "If records are present"),
                ("never", "Never"),
            ],
        },
    ],
}

if NAUTOBOT_CONFIG_LOADED:
    # pylint:disable=no-member
    settings.CONSTANCE_ADDITIONAL_FIELDS |= constance_additional_fields


class NautobotDhcpModelsConfig(NautobotAppConfig):
    """App configuration for the nautobot_dhcp_models app."""

    name = "nautobot_dhcp_models"
    verbose_name = "Nautobot DHCP Models"
    version = __version__
    author = "Ryan Malloy"
    author_email = "ryan@supported.systems"
    description = "Legacy IPv4 DHCP configuration models with bitemporal records."
    base_url = "dhcp"
    required_settings = []
    default_settings = {}
    docs_view_name = "plugins:nautobot_dhcp_models:docs"
    searchable_models = [
        "DHCPServer",
        "DHCPOptionDefinition",
        "DHCPSharedNetwork",
        "DHCPScope",
        "DHCPPool",
        "DHCPExclusion",
        "DHCPReservation",
        "DHCPClientClass",
        "DHCPOption",
        "DHCPLease",
    ]
    constance_config = {
        "SHOW_SCOPE_PANEL": ConstanceConfigItem(
            default="Always",
            help_text="Show DHCP scopes/reservations panel in Prefix and IP Address detail views.",
            field_type="show_dhcp_panel",
        ),
    }


config = NautobotDhcpModelsConfig  # pylint:disable=invalid-name
