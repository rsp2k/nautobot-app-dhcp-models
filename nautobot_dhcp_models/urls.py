"""Django urlpatterns declaration for nautobot_dhcp_models plugin."""

from django.templatetags.static import static
from django.urls import path
from django.views.generic import RedirectView
from nautobot.apps.urls import NautobotUIViewSetRouter

from nautobot_dhcp_models import views

app_name = "nautobot_dhcp_models"
router = NautobotUIViewSetRouter()

router.register("dhcp-servers", views.DHCPServerUIViewSet)
router.register("dhcp-option-definitions", views.DHCPOptionDefinitionUIViewSet)
router.register("dhcp-redundancy-groups", views.DHCPRedundancyGroupUIViewSet)
router.register("dhcp-redundancy-group-members", views.DHCPRedundancyGroupMemberUIViewSet)
router.register("dhcp-shared-networks", views.DHCPSharedNetworkUIViewSet)
router.register("dhcp-scopes", views.DHCPScopeUIViewSet)
router.register("dhcp-pools", views.DHCPPoolUIViewSet)
router.register("dhcp-exclusions", views.DHCPExclusionUIViewSet)
router.register("dhcp-reservations", views.DHCPReservationUIViewSet)
router.register("dhcp-prefix-delegation-pools", views.DHCPPrefixDelegationPoolUIViewSet)
router.register("dhcp-delegated-prefix-reservations", views.DHCPDelegatedPrefixReservationUIViewSet)
router.register("dhcp-client-classes", views.DHCPClientClassUIViewSet)
router.register("dhcp-options", views.DHCPOptionUIViewSet)
router.register("dhcp-leases", views.DHCPLeaseUIViewSet)

urlpatterns = [
    path("docs/", RedirectView.as_view(url=static("nautobot_dhcp_models/docs/index.html")), name="docs"),
    # Bitemporal history -- one route serves every bitemporal model. The slug
    # disambiguates which model the pk belongs to (the view's _HISTORY_MODELS
    # map resolves it).
    path(
        "bitemporal/<str:model_slug>/<uuid:pk>/history/",
        views.BitemporalHistoryView.as_view(),
        name="bitemporal_history",
    ),
    # Compare two servers' config (e.g. MS vs Kea) -- the migration delta.
    path(
        "dhcp-servers/<uuid:pk>/diff/",
        views.DHCPServerDiffView.as_view(),
        name="dhcpserver_diff",
    ),
    # "Reserve this lease" -- pre-fill a reservation form from a dynamic lease.
    path(
        "dhcp-leases/<uuid:pk>/reserve/",
        views.DHCPLeaseReserveView.as_view(),
        name="dhcplease_reserve",
    ),
]

urlpatterns += router.urls
