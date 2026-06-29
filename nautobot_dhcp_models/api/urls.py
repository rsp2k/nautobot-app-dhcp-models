"""Django API urlpatterns declaration for nautobot_dhcp_models plugin."""

from nautobot.apps.api import OrderedDefaultRouter

from nautobot_dhcp_models.api import views

router = OrderedDefaultRouter()
router.register("dhcp-servers", views.DHCPServerViewSet)
router.register("dhcp-option-definitions", views.DHCPOptionDefinitionViewSet)
router.register("dhcp-redundancy-groups", views.DHCPRedundancyGroupViewSet)
router.register("dhcp-redundancy-group-members", views.DHCPRedundancyGroupMemberViewSet)
router.register("dhcp-shared-networks", views.DHCPSharedNetworkViewSet)
router.register("dhcp-scopes", views.DHCPScopeViewSet)
router.register("dhcp-pools", views.DHCPPoolViewSet)
router.register("dhcp-exclusions", views.DHCPExclusionViewSet)
router.register("dhcp-reservations", views.DHCPReservationViewSet)
router.register("dhcp-prefix-delegation-pools", views.DHCPPrefixDelegationPoolViewSet)
router.register("dhcp-delegated-prefix-reservations", views.DHCPDelegatedPrefixReservationViewSet)
router.register("dhcp-client-classes", views.DHCPClientClassViewSet)
router.register("dhcp-options", views.DHCPOptionViewSet)
router.register("dhcp-leases", views.DHCPLeaseViewSet)

app_name = "nautobot_dhcp_models-api"
urlpatterns = router.urls
