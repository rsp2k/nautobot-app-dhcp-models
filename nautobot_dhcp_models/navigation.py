"""Menu items to the Nautobot navigation menu."""

from nautobot.apps.ui import (
    NavigationWeightChoices,
    NavMenuGroup,
    NavMenuItem,
    NavMenuTab,
)

menu_items = (
    NavMenuTab(
        name="DHCP",
        icon="bus-globe",
        weight=NavigationWeightChoices.IPAM + 10,
        groups=(
            NavMenuGroup(
                name="Servers",
                weight=100,
                items=(
                    NavMenuItem(
                        link="plugins:nautobot_dhcp_models:dhcpserver_list",
                        name="DHCP Servers",
                        weight=100,
                        permissions=["nautobot_dhcp_models.view_dhcpserver"],
                    ),
                ),
            ),
            NavMenuGroup(
                name="Scopes",
                weight=200,
                items=(
                    NavMenuItem(
                        link="plugins:nautobot_dhcp_models:dhcpscope_list",
                        name="DHCP Scopes",
                        weight=100,
                        permissions=["nautobot_dhcp_models.view_dhcpscope"],
                    ),
                    NavMenuItem(
                        link="plugins:nautobot_dhcp_models:dhcpsharednetwork_list",
                        name="Shared Networks",
                        weight=200,
                        permissions=["nautobot_dhcp_models.view_dhcpsharednetwork"],
                    ),
                    NavMenuItem(
                        link="plugins:nautobot_dhcp_models:dhcppool_list",
                        name="Pools",
                        weight=300,
                        permissions=["nautobot_dhcp_models.view_dhcppool"],
                    ),
                    NavMenuItem(
                        link="plugins:nautobot_dhcp_models:dhcpexclusion_list",
                        name="Exclusions",
                        weight=400,
                        permissions=["nautobot_dhcp_models.view_dhcpexclusion"],
                    ),
                ),
            ),
            NavMenuGroup(
                name="Reservations",
                weight=300,
                items=(
                    NavMenuItem(
                        link="plugins:nautobot_dhcp_models:dhcpreservation_list",
                        name="Reservations",
                        weight=100,
                        permissions=["nautobot_dhcp_models.view_dhcpreservation"],
                    ),
                ),
            ),
            NavMenuGroup(
                name="Prefix Delegation",
                weight=350,
                items=(
                    NavMenuItem(
                        link="plugins:nautobot_dhcp_models:dhcpprefixdelegationpool_list",
                        name="PD Pools",
                        weight=100,
                        permissions=["nautobot_dhcp_models.view_dhcpprefixdelegationpool"],
                    ),
                    NavMenuItem(
                        link="plugins:nautobot_dhcp_models:dhcpdelegatedprefixreservation_list",
                        name="Delegated Prefix Reservations",
                        weight=200,
                        permissions=["nautobot_dhcp_models.view_dhcpdelegatedprefixreservation"],
                    ),
                ),
            ),
            NavMenuGroup(
                name="Options",
                weight=400,
                items=(
                    NavMenuItem(
                        link="plugins:nautobot_dhcp_models:dhcpoptiondefinition_list",
                        name="Option Definitions",
                        weight=100,
                        permissions=["nautobot_dhcp_models.view_dhcpoptiondefinition"],
                    ),
                    NavMenuItem(
                        link="plugins:nautobot_dhcp_models:dhcpoption_list",
                        name="Options",
                        weight=200,
                        permissions=["nautobot_dhcp_models.view_dhcpoption"],
                    ),
                ),
            ),
            NavMenuGroup(
                name="Classification",
                weight=500,
                items=(
                    NavMenuItem(
                        link="plugins:nautobot_dhcp_models:dhcpclientclass_list",
                        name="Client Classes",
                        weight=100,
                        permissions=["nautobot_dhcp_models.view_dhcpclientclass"],
                    ),
                ),
            ),
            NavMenuGroup(
                name="Operational",
                weight=600,
                items=(
                    NavMenuItem(
                        link="plugins:nautobot_dhcp_models:dhcplease_list",
                        name="Leases",
                        weight=100,
                        permissions=["nautobot_dhcp_models.view_dhcplease"],
                    ),
                ),
            ),
        ),
    ),
)
