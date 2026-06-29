"""Choice sets for Nautobot DHCP Models.

Values are wire-stable strings (never integers) so they survive serialization to
SSOT adapters and round-trip cleanly between Microsoft AD DHCP and ISC Kea.
"""

from nautobot.apps.choices import ChoiceSet


class DHCPVendorChoices(ChoiceSet):
    """DHCP server implementation.

    Deliberately open-ended -- each value pairs with a future per-vendor SSOT
    adapter. Adding a backend is a one-line addition here (CharField-backed
    choices are not DB-enforced, so no migration is required). The neutral
    schema is a superset that already covers ISC dhcpd (Kea's predecessor,
    near 1:1) and dnsmasq (a simpler subset).
    """

    MICROSOFT = "microsoft"
    KEA = "kea"
    ISC_DHCPD = "isc-dhcpd"
    DNSMASQ = "dnsmasq"
    OTHER = "other"

    CHOICES = (
        (MICROSOFT, "Microsoft AD DHCP"),
        (KEA, "ISC Kea"),
        (ISC_DHCPD, "ISC dhcpd"),
        (DNSMASQ, "dnsmasq"),
        (OTHER, "Other"),
    )


class DHCPScopeStateChoices(ChoiceSet):
    """Administrative state of a scope/subnet (MS active/inactive)."""

    ENABLED = "enabled"
    DISABLED = "disabled"

    CHOICES = (
        (ENABLED, "Enabled"),
        (DISABLED, "Disabled"),
    )


class DHCPIdentifierTypeChoices(ChoiceSet):
    """Client identifier type used by a reservation or lease.

    Microsoft reservations use only hardware address or a raw client-id; Kea
    distinguishes the identifier type explicitly. DUID is reserved for the
    later IPv6 phase.
    """

    HW_ADDRESS = "hw-address"
    CLIENT_ID = "client-id"
    CIRCUIT_ID = "circuit-id"
    FLEX_ID = "flex-id"
    DUID = "duid"

    CHOICES = (
        (HW_ADDRESS, "Hardware address (MAC)"),
        (CLIENT_ID, "Client identifier"),
        (CIRCUIT_ID, "Circuit ID"),
        (FLEX_ID, "Flex ID"),
        (DUID, "DUID (IPv6)"),
    )


class DHCPOptionDataTypeChoices(ChoiceSet):
    """Option value data type, mirroring Kea option-def types.

    The IPv6 types are present so option definitions can be shared once the
    IPv6 phase lands; v1 IPv4 data only exercises the v4 subset.
    """

    EMPTY = "empty"
    BOOLEAN = "boolean"
    UINT8 = "uint8"
    UINT16 = "uint16"
    UINT32 = "uint32"
    INT8 = "int8"
    INT16 = "int16"
    INT32 = "int32"
    IPV4_ADDRESS = "ipv4-address"
    IPV6_ADDRESS = "ipv6-address"
    IPV6_PREFIX = "ipv6-prefix"
    STRING = "string"
    TUPLE = "tuple"
    FQDN = "fqdn"
    BINARY = "binary"
    RECORD = "record"

    CHOICES = (
        (EMPTY, "empty"),
        (BOOLEAN, "boolean"),
        (UINT8, "uint8"),
        (UINT16, "uint16"),
        (UINT32, "uint32"),
        (INT8, "int8"),
        (INT16, "int16"),
        (INT32, "int32"),
        (IPV4_ADDRESS, "ipv4-address"),
        (IPV6_ADDRESS, "ipv6-address"),
        (IPV6_PREFIX, "ipv6-prefix"),
        (STRING, "string"),
        (TUPLE, "tuple"),
        (FQDN, "fqdn"),
        (BINARY, "binary"),
        (RECORD, "record"),
    )


class DHCPClientClassMatchTypeChoices(ChoiceSet):
    """How a client class matches, spanning MS policy conditions and Kea tests."""

    VENDOR_CLASS = "vendor-class"
    USER_CLASS = "user-class"
    MAC_ADDRESS = "mac-address"
    CLIENT_ID = "client-id"
    RELAY_AGENT = "relay-agent"
    FQDN = "fqdn"
    EXPRESSION = "expression"

    CHOICES = (
        (VENDOR_CLASS, "Vendor class (option 60)"),
        (USER_CLASS, "User class (option 77)"),
        (MAC_ADDRESS, "MAC address"),
        (CLIENT_ID, "Client identifier (option 61)"),
        (RELAY_AGENT, "Relay agent info (option 82)"),
        (FQDN, "FQDN"),
        (EXPRESSION, "Raw expression (Kea test)"),
    )


class DHCPDdnsReplaceClientNameChoices(ChoiceSet):
    """Kea ddns-replace-client-name modes."""

    NEVER = "never"
    ALWAYS = "always"
    WHEN_PRESENT = "when-present"
    WHEN_NOT_PRESENT = "when-not-present"

    CHOICES = (
        (NEVER, "never"),
        (ALWAYS, "always"),
        (WHEN_PRESENT, "when-present"),
        (WHEN_NOT_PRESENT, "when-not-present"),
    )


class DHCPDdnsConflictModeChoices(ChoiceSet):
    """Kea ddns-conflict-resolution-mode values."""

    CHECK_WITH_DHCID = "check-with-dhcid"
    NO_CHECK_WITH_DHCID = "no-check-with-dhcid"
    CHECK_EXISTS_WITH_DHCID = "check-exists-with-dhcid"
    NO_CHECK_WITHOUT_DHCID = "no-check-without-dhcid"

    CHOICES = (
        (CHECK_WITH_DHCID, "check-with-dhcid"),
        (NO_CHECK_WITH_DHCID, "no-check-with-dhcid"),
        (CHECK_EXISTS_WITH_DHCID, "check-exists-with-dhcid"),
        (NO_CHECK_WITHOUT_DHCID, "no-check-without-dhcid"),
    )


class DHCPReservationTypeChoices(ChoiceSet):
    """Microsoft reservation supported-client type. Kea is DHCP-only."""

    DHCP = "dhcp"
    BOOTP = "bootp"
    BOTH = "both"

    CHOICES = (
        (DHCP, "DHCP"),
        (BOOTP, "BOOTP"),
        (BOTH, "Both"),
    )


class DHCPLeaseTypeChoices(ChoiceSet):
    """DHCPv6 lease/binding type.

    DHCPv4 leases are always address leases; the wire has no notion of type, so
    v4 rows use ``NA`` (non-temporary address) as the neutral default. DHCPv6
    distinguishes IA_NA (non-temporary address), IA_TA (temporary address), and
    IA_PD (delegated prefix) -- a PD lease's ``ip_address`` holds the delegated
    prefix's base address and ``prefix_length`` its length.
    """

    NA = "na"
    TA = "ta"
    PD = "pd"

    CHOICES = (
        (NA, "Non-temporary address (IA_NA)"),
        (TA, "Temporary address (IA_TA)"),
        (PD, "Delegated prefix (IA_PD)"),
    )


class DHCPAllocatorChoices(ChoiceSet):
    """Kea subnet allocation strategy (``allocator`` / ``pd-allocator``).

    Governs how the server picks the next free address (or delegated prefix)
    from a pool. ``iterative`` walks in order (Kea default); ``random`` scatters
    to reduce collision on concurrent allocation; ``flq`` (free-lease-queue)
    front-loads the scan cost for very fast allocation on large pools.
    """

    ITERATIVE = "iterative"
    RANDOM = "random"
    FLQ = "flq"

    CHOICES = (
        (ITERATIVE, "Iterative"),
        (RANDOM, "Random"),
        (FLQ, "Free Lease Queue"),
    )


class DHCPRedundancyModeChoices(ChoiceSet):
    """Vendor-neutral DHCP server redundancy mode.

    The shared modes across Microsoft DHCP Failover (load-balance / hot-standby),
    ISC Kea High Availability (load-balancing / hot-standby / passive-backup), and
    ISC dhcpd failover.
    """

    LOAD_BALANCE = "load-balance"
    HOT_STANDBY = "hot-standby"
    PASSIVE_BACKUP = "passive-backup"

    CHOICES = (
        (LOAD_BALANCE, "Load balancing (active/active)"),
        (HOT_STANDBY, "Hot standby (active/passive)"),
        (PASSIVE_BACKUP, "Passive backup"),
    )


class DHCPRedundancyRoleChoices(ChoiceSet):
    """A server's role within a redundancy relationship.

    Microsoft/ISC dhcpd use primary/secondary; Kea HA adds standby and backup
    roles (hot-standby and passive-backup modes).
    """

    PRIMARY = "primary"
    SECONDARY = "secondary"
    STANDBY = "standby"
    BACKUP = "backup"

    CHOICES = (
        (PRIMARY, "Primary"),
        (SECONDARY, "Secondary"),
        (STANDBY, "Standby"),
        (BACKUP, "Backup"),
    )


class DHCPLeaseStateChoices(ChoiceSet):
    """Lease lifecycle state.

    Union of Microsoft (active/expired) and Kea (default=0/declined=1/
    expired-reclaimed=2) lease states, plus released/reset and the HA
    backup state.
    """

    ACTIVE = "active"
    EXPIRED = "expired"
    DECLINED = "declined"
    RELEASED = "released"
    RESET = "reset"
    BACKUP = "backup"

    CHOICES = (
        (ACTIVE, "Active"),
        (EXPIRED, "Expired"),
        (DECLINED, "Declined"),
        (RELEASED, "Released"),
        (RESET, "Reset"),
        (BACKUP, "Backup"),
    )
