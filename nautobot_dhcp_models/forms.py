"""Forms for nautobot_dhcp_models."""

from django import forms
from nautobot.apps.forms import (
    DynamicModelChoiceField,
    NautobotBulkEditForm,
    NautobotFilterForm,
    NautobotModelForm,
    TagsBulkEditFormMixin,
)

from nautobot_dhcp_models import models
from nautobot_dhcp_models.bitemporal import BITEMPORAL_ENABLED
from nautobot_dhcp_models.choices import (
    DHCPLeaseStateChoices,
    DHCPRedundancyModeChoices,
    DHCPScopeStateChoices,
    DHCPVendorChoices,
)

# Hide the bitemporal columns from user-facing add/edit forms. These columns
# are managed by the sequenced-amend logic in `BitemporalMixin.save()`; users
# should never directly edit valid_during / recorded_during / entry_id. On
# MySQL the fields don't exist on the model, so this resolves empty and the
# `exclude` is harmless.
BITEMPORAL_FORM_EXCLUDE = ["valid_during", "recorded_during", "entry_id"] if BITEMPORAL_ENABLED else []


# ---------------------------------------------------------------------------
# DHCPServer
# ---------------------------------------------------------------------------


class DHCPServerForm(NautobotModelForm):
    """DHCPServer creation/edit form."""

    class Meta:
        """Meta attributes."""

        model = models.DHCPServer
        fields = "__all__"


class DHCPServerBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPServer bulk edit form."""

    pk = forms.ModelMultipleChoiceField(queryset=models.DHCPServer.objects.all(), widget=forms.MultipleHiddenInput)
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPServerFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Name and Description.",
    )
    name = forms.CharField(required=False, label="Name")
    vendor = forms.ChoiceField(
        required=False,
        choices=[("", "---------")] + list(DHCPVendorChoices.CHOICES),
        label="Vendor",
    )
    model = models.DHCPServer
    fields = [
        "q",
        "name",
        "vendor",
    ]


# ---------------------------------------------------------------------------
# DHCPOptionDefinition
# ---------------------------------------------------------------------------


class DHCPOptionDefinitionForm(NautobotModelForm):
    """DHCPOptionDefinition creation/edit form."""

    class Meta:
        """Meta attributes."""

        model = models.DHCPOptionDefinition
        fields = "__all__"


class DHCPOptionDefinitionBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPOptionDefinition bulk edit form."""

    pk = forms.ModelMultipleChoiceField(
        queryset=models.DHCPOptionDefinition.objects.all(), widget=forms.MultipleHiddenInput
    )
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPOptionDefinitionFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Name, Space, and Description.",
    )
    name = forms.CharField(required=False, label="Name")
    space = forms.CharField(required=False, label="Space")
    model = models.DHCPOptionDefinition
    fields = [
        "q",
        "name",
        "space",
    ]


# ---------------------------------------------------------------------------
# DHCPRedundancyGroup
# ---------------------------------------------------------------------------


class DHCPRedundancyGroupForm(NautobotModelForm):
    """DHCPRedundancyGroup creation/edit form."""

    class Meta:
        """Meta attributes."""

        model = models.DHCPRedundancyGroup
        fields = "__all__"


class DHCPRedundancyGroupBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPRedundancyGroup bulk edit form."""

    pk = forms.ModelMultipleChoiceField(
        queryset=models.DHCPRedundancyGroup.objects.all(), widget=forms.MultipleHiddenInput
    )
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPRedundancyGroupFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Name and Description.",
    )
    name = forms.CharField(required=False, label="Name")
    mode = forms.ChoiceField(
        required=False,
        choices=[("", "---------")] + list(DHCPRedundancyModeChoices.CHOICES),
        label="Mode",
    )
    model = models.DHCPRedundancyGroup
    fields = [
        "q",
        "name",
        "mode",
    ]


# ---------------------------------------------------------------------------
# DHCPRedundancyGroupMember
# ---------------------------------------------------------------------------


class DHCPRedundancyGroupMemberForm(NautobotModelForm):
    """DHCPRedundancyGroupMember creation/edit form."""

    group = DynamicModelChoiceField(queryset=models.DHCPRedundancyGroup.objects.all(), label="Redundancy group")
    server = DynamicModelChoiceField(queryset=models.DHCPServer.objects.all(), label="Server")

    class Meta:
        """Meta attributes."""

        model = models.DHCPRedundancyGroupMember
        fields = "__all__"


class DHCPRedundancyGroupMemberBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPRedundancyGroupMember bulk edit form."""

    pk = forms.ModelMultipleChoiceField(
        queryset=models.DHCPRedundancyGroupMember.objects.all(), widget=forms.MultipleHiddenInput
    )
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPRedundancyGroupMemberFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Group, Server, and URL.",
    )
    group = DynamicModelChoiceField(
        queryset=models.DHCPRedundancyGroup.objects.all(),
        required=False,
        label="Redundancy group",
    )
    server = DynamicModelChoiceField(
        queryset=models.DHCPServer.objects.all(),
        required=False,
        label="Server",
    )
    model = models.DHCPRedundancyGroupMember
    fields = [
        "q",
        "group",
        "server",
    ]


# ---------------------------------------------------------------------------
# DHCPSharedNetwork
# ---------------------------------------------------------------------------


class DHCPSharedNetworkForm(NautobotModelForm):
    """DHCPSharedNetwork creation/edit form."""

    class Meta:
        """Meta attributes."""

        model = models.DHCPSharedNetwork
        fields = "__all__"
        exclude = BITEMPORAL_FORM_EXCLUDE


class DHCPSharedNetworkBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPSharedNetwork bulk edit form."""

    pk = forms.ModelMultipleChoiceField(
        queryset=models.DHCPSharedNetwork.objects.all(), widget=forms.MultipleHiddenInput
    )
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPSharedNetworkFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Name and Description.",
    )
    name = forms.CharField(required=False, label="Name")
    server = DynamicModelChoiceField(
        queryset=models.DHCPServer.objects.all(),
        required=False,
        label="Server",
    )
    model = models.DHCPSharedNetwork
    fields = [
        "q",
        "name",
        "server",
    ]


# ---------------------------------------------------------------------------
# DHCPScope
# ---------------------------------------------------------------------------


class DHCPScopeForm(NautobotModelForm):
    """DHCPScope creation/edit form."""

    # Lead with the essentials a provisioner actually sets, group by concern, and
    # push the JSON escape hatches (user_context/extra) and v6/PD fields to the end
    # so creating a simple IPv4 scope isn't a wall of advanced fields up front.
    # (Unlisted fields, e.g. tags, are appended in their default order.)
    field_order = (
        "server",
        "prefix",
        "name",
        "state",
        "description",
        "shared_network",
        "redundancy_group",
        "tenant",
        # Leasing
        "default_lease_time",
        "min_lease_time",
        "max_lease_time",
        "renew_timer",
        "rebind_timer",
        "match_client_id",
        "authoritative",
        # Dynamic DNS
        "ddns_send_updates",
        "ddns_override_client_update",
        "ddns_override_no_update",
        "ddns_qualifying_suffix",
        "ddns_generated_prefix",
        "ddns_replace_client_name",
        "ddns_conflict_resolution_mode",
        "ddns_update_on_renew",
        "ddns_ttl_percent",
        "hostname_char_set",
        "hostname_char_replacement",
        # IPv6 & prefix delegation
        "min_preferred_lifetime",
        "preferred_lifetime",
        "max_preferred_lifetime",
        "rapid_commit",
        "relay_addresses",
        "interface",
        "interface_id",
        "allocator",
        "pd_allocator",
        "reservations_in_subnet",
        "reservations_out_of_pool",
        # Boot / PXE (DHCPv4)
        "next_server",
        "server_hostname",
        "boot_file_name",
        # Advanced / escape hatches -- last
        "require_client_classes",
        "user_context",
        "extra",
    )

    class Meta:
        """Meta attributes."""

        model = models.DHCPScope
        fields = "__all__"
        exclude = BITEMPORAL_FORM_EXCLUDE


class DHCPScopeBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPScope bulk edit form."""

    pk = forms.ModelMultipleChoiceField(queryset=models.DHCPScope.objects.all(), widget=forms.MultipleHiddenInput)
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPScopeFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Name and Description.",
    )
    name = forms.CharField(required=False, label="Name")
    server = DynamicModelChoiceField(
        queryset=models.DHCPServer.objects.all(),
        required=False,
        label="Server",
    )
    state = forms.ChoiceField(
        required=False,
        choices=[("", "---------")] + list(DHCPScopeStateChoices.CHOICES),
        label="State",
    )
    min_utilization = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=100,
        label="Min utilization %",
    )
    max_utilization = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=100,
        label="Max utilization %",
    )
    model = models.DHCPScope
    fields = [
        "q",
        "name",
        "server",
        "state",
        "min_utilization",
        "max_utilization",
    ]


# ---------------------------------------------------------------------------
# DHCPPool
# ---------------------------------------------------------------------------


class DHCPPoolForm(NautobotModelForm):
    """DHCPPool creation/edit form."""

    class Meta:
        """Meta attributes."""

        model = models.DHCPPool
        fields = "__all__"
        exclude = BITEMPORAL_FORM_EXCLUDE


class DHCPPoolBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPPool bulk edit form."""

    pk = forms.ModelMultipleChoiceField(queryset=models.DHCPPool.objects.all(), widget=forms.MultipleHiddenInput)
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPPoolFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Description.",
    )
    scope = DynamicModelChoiceField(
        queryset=models.DHCPScope.objects.all(),
        required=False,
        label="Scope",
    )
    model = models.DHCPPool
    fields = [
        "q",
        "scope",
    ]


# ---------------------------------------------------------------------------
# DHCPExclusion
# ---------------------------------------------------------------------------


class DHCPExclusionForm(NautobotModelForm):
    """DHCPExclusion creation/edit form."""

    class Meta:
        """Meta attributes."""

        model = models.DHCPExclusion
        fields = "__all__"
        exclude = BITEMPORAL_FORM_EXCLUDE


class DHCPExclusionBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPExclusion bulk edit form."""

    pk = forms.ModelMultipleChoiceField(queryset=models.DHCPExclusion.objects.all(), widget=forms.MultipleHiddenInput)
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPExclusionFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Description.",
    )
    scope = DynamicModelChoiceField(
        queryset=models.DHCPScope.objects.all(),
        required=False,
        label="Scope",
    )
    model = models.DHCPExclusion
    fields = [
        "q",
        "scope",
    ]


# ---------------------------------------------------------------------------
# DHCPReservation
# ---------------------------------------------------------------------------


class DHCPReservationForm(NautobotModelForm):
    """DHCPReservation creation/edit form."""

    class Meta:
        """Meta attributes."""

        model = models.DHCPReservation
        fields = "__all__"
        exclude = BITEMPORAL_FORM_EXCLUDE


class DHCPReservationBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPReservation bulk edit form."""

    pk = forms.ModelMultipleChoiceField(queryset=models.DHCPReservation.objects.all(), widget=forms.MultipleHiddenInput)
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPReservationFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Hostname, MAC Address, Description, and IP Address.",
    )
    address = forms.CharField(required=False, label="IP Address", help_text="Exact IP address.")
    scope = DynamicModelChoiceField(
        queryset=models.DHCPScope.objects.all(),
        required=False,
        label="Scope",
    )
    hostname = forms.CharField(required=False, label="Hostname")
    model = models.DHCPReservation
    fields = [
        "q",
        "address",
        "scope",
        "hostname",
    ]


# ---------------------------------------------------------------------------
# DHCPPrefixDelegationPool
# ---------------------------------------------------------------------------


class DHCPPrefixDelegationPoolForm(NautobotModelForm):
    """DHCPPrefixDelegationPool creation/edit form."""

    class Meta:
        """Meta attributes."""

        model = models.DHCPPrefixDelegationPool
        fields = "__all__"
        exclude = BITEMPORAL_FORM_EXCLUDE


class DHCPPrefixDelegationPoolBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPPrefixDelegationPool bulk edit form."""

    pk = forms.ModelMultipleChoiceField(
        queryset=models.DHCPPrefixDelegationPool.objects.all(), widget=forms.MultipleHiddenInput
    )
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPPrefixDelegationPoolFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Description.",
    )
    scope = DynamicModelChoiceField(
        queryset=models.DHCPScope.objects.all(),
        required=False,
        label="Scope",
    )
    model = models.DHCPPrefixDelegationPool
    fields = [
        "q",
        "scope",
    ]


# ---------------------------------------------------------------------------
# DHCPDelegatedPrefixReservation
# ---------------------------------------------------------------------------


class DHCPDelegatedPrefixReservationForm(NautobotModelForm):
    """DHCPDelegatedPrefixReservation creation/edit form."""

    class Meta:
        """Meta attributes."""

        model = models.DHCPDelegatedPrefixReservation
        fields = "__all__"
        exclude = BITEMPORAL_FORM_EXCLUDE


class DHCPDelegatedPrefixReservationBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPDelegatedPrefixReservation bulk edit form."""

    pk = forms.ModelMultipleChoiceField(
        queryset=models.DHCPDelegatedPrefixReservation.objects.all(), widget=forms.MultipleHiddenInput
    )
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPDelegatedPrefixReservationFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Hostname, DUID, and Description.",
    )
    scope = DynamicModelChoiceField(
        queryset=models.DHCPScope.objects.all(),
        required=False,
        label="Scope",
    )
    hostname = forms.CharField(required=False, label="Hostname")
    model = models.DHCPDelegatedPrefixReservation
    fields = [
        "q",
        "scope",
        "hostname",
    ]


# ---------------------------------------------------------------------------
# DHCPClientClass
# ---------------------------------------------------------------------------


class DHCPClientClassForm(NautobotModelForm):
    """DHCPClientClass creation/edit form."""

    class Meta:
        """Meta attributes."""

        model = models.DHCPClientClass
        fields = "__all__"
        exclude = BITEMPORAL_FORM_EXCLUDE


class DHCPClientClassBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPClientClass bulk edit form."""

    pk = forms.ModelMultipleChoiceField(queryset=models.DHCPClientClass.objects.all(), widget=forms.MultipleHiddenInput)
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPClientClassFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Name and Description.",
    )
    name = forms.CharField(required=False, label="Name")
    server = DynamicModelChoiceField(
        queryset=models.DHCPServer.objects.all(),
        required=False,
        label="Server",
    )
    model = models.DHCPClientClass
    fields = [
        "q",
        "name",
        "server",
    ]


# ---------------------------------------------------------------------------
# DHCPOption
# ---------------------------------------------------------------------------


class DHCPOptionForm(NautobotModelForm):
    """DHCPOption creation/edit form."""

    class Meta:
        """Meta attributes."""

        model = models.DHCPOption
        fields = "__all__"
        exclude = BITEMPORAL_FORM_EXCLUDE


class DHCPOptionBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPOption bulk edit form."""

    pk = forms.ModelMultipleChoiceField(queryset=models.DHCPOption.objects.all(), widget=forms.MultipleHiddenInput)

    class Meta:
        """Meta attributes."""

        nullable_fields = []


class DHCPOptionFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Value.",
    )
    option_definition = DynamicModelChoiceField(
        queryset=models.DHCPOptionDefinition.objects.all(),
        required=False,
        label="Option Definition",
    )
    model = models.DHCPOption
    fields = [
        "q",
        "option_definition",
    ]


# ---------------------------------------------------------------------------
# DHCPLease
# ---------------------------------------------------------------------------


class DHCPLeaseForm(NautobotModelForm):
    """DHCPLease creation/edit form."""

    class Meta:
        """Meta attributes."""

        model = models.DHCPLease
        fields = "__all__"
        exclude = BITEMPORAL_FORM_EXCLUDE


class DHCPLeaseBulkEditForm(TagsBulkEditFormMixin, NautobotBulkEditForm):
    """DHCPLease bulk edit form."""

    pk = forms.ModelMultipleChoiceField(queryset=models.DHCPLease.objects.all(), widget=forms.MultipleHiddenInput)
    description = forms.CharField(required=False)

    class Meta:
        """Meta attributes."""

        nullable_fields = [
            "description",
        ]


class DHCPLeaseFilterForm(NautobotFilterForm):
    """Filter form to filter searches."""

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Search within Hostname, MAC Address, Description, and IP Address.",
    )
    address = forms.CharField(required=False, label="IP Address", help_text="Exact IP address.")
    lease_state = forms.ChoiceField(
        required=False,
        label="State",
        choices=[("", "---------")] + list(DHCPLeaseStateChoices.CHOICES),
        help_text="Filter by lease state (e.g. Declined for address conflicts).",
    )
    scope = DynamicModelChoiceField(
        queryset=models.DHCPScope.objects.all(),
        required=False,
        label="Scope",
    )
    hostname = forms.CharField(required=False, label="Hostname")
    model = models.DHCPLease
    fields = [
        "q",
        "address",
        "lease_state",
        "scope",
        "hostname",
    ]
