"""Vendor-neutral value helpers shared by DHCP SSoT source + target adapters.

No Django imports -- usable from a vendor adapter's pure unit tests.
"""

from __future__ import annotations

import datetime


def canonical_dt(value) -> str:
    """Canonicalize a timestamp (ISO string or datetime) to UTC isoformat.

    Both the source and target adapters run timestamps through this so the same
    instant compares equal regardless of source format (``...Z`` from an export
    vs ``...+00:00`` from the ORM) -- otherwise unchanged leases would diff every
    sync. Microseconds are dropped for stability. Returns "" for empty input.
    """
    if not value:
        return ""
    if isinstance(value, str):
        text = value.replace("Z", "+00:00")
        try:
            dt = datetime.datetime.fromisoformat(text)
        except ValueError:
            return ""
    else:
        dt = value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc).replace(microsecond=0).isoformat()


def normalize_mac(value: str) -> str:
    """Normalize a MAC to colon-separated lowercase.

    Accepts dash (``00-11-22-33-44-55``), colon, or bare-hex forms. Non-MAC
    identifiers (length != 12 hex chars) are returned lowercased but otherwise
    untouched, so a vendor's opaque client-id passes through.
    """
    hexstr = (value or "").replace("-", "").replace(":", "").replace(".", "").strip().lower()
    if len(hexstr) != 12 or any(c not in "0123456789abcdef" for c in hexstr):
        return (value or "").strip().lower()
    return ":".join(hexstr[i : i + 2] for i in range(0, 12, 2))


def join_option_value(value) -> str:
    """Join an option value (list or scalar) into a comma-separated string."""
    if isinstance(value, (list, tuple)):
        return ",".join(str(v) for v in value)
    return "" if value is None else str(value)
