"""Reusable SSoT building blocks for syncing DHCP sources into dhcp-models.

This subpackage is the **shared target** every per-vendor DHCP SSoT adapter
(nautobot-ssot-msdhcp, nautobot-ssot-kea, ...) writes through, so the bitemporal
contracts (create = first belief, update = ``amend()`` on drift, the lease
churn-control rule, IPAM ``get_or_create``) live in exactly one place.

A vendor adapter provides only a *source* adapter that parses its config/export
into the vendor-neutral DiffSync models here, plus a Job. It imports:

- ``nautobot_dhcp_models.ssot.base`` -- the vendor-neutral DiffSync models.
- ``nautobot_dhcp_models.ssot.adapter.NautobotAdapter`` -- the target adapter.
- ``nautobot_dhcp_models.ssot.helpers`` -- shared value helpers.

Requires the ``ssot`` extra (``pip install nautobot-dhcp-models[ssot]``) for
``diffsync``. Nothing in the core app imports this subpackage, so installs
without the extra are unaffected.
"""
