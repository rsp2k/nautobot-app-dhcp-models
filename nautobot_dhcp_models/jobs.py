"""Jobs for nautobot_dhcp_models.

``DHCPServerConfigDiff`` compares two DHCP servers' config (e.g. Microsoft vs the
new Kea instance) and reports the migration delta. It's schedulable from the
Nautobot UI, and with ``fail_on_drift`` it marks the JobResult failed when the
configs differ -- the standard trigger for webhooks / Job Hooks / notifications,
so you can be alerted the moment a migrated subnet drifts from its source.
"""

from __future__ import annotations

from nautobot.apps.jobs import BooleanVar, Job, ObjectVar, StringVar, register_jobs

from nautobot_dhcp_models.diff import diff_servers
from nautobot_dhcp_models.models import DHCPServer

name = "DHCP Models"  # noqa: F841 -- Jobs UI grouping label


class ConfigDriftError(Exception):
    """Raised to fail the job when ``fail_on_drift`` is set and configs differ."""


def summarize(diff) -> dict:
    """Reduce a ServerDiff to a plain summary dict (for the JobResult + tests)."""
    return {
        "server_a": diff.server_a,
        "server_b": diff.server_b,
        "added": [s.prefix for s in diff.added],
        "removed": [s.prefix for s in diff.removed],
        "changed": {c.prefix: list(c.fields_changed) for c in diff.changed},
        "unchanged": diff.unchanged_count,
        "server_options_only_a": sorted(f"{c}={v}" for c, v in diff.server_options_only_a),
        "server_options_only_b": sorted(f"{c}={v}" for c, v in diff.server_options_only_b),
        "has_drift": diff.has_drift,
    }


class DHCPServerConfigDiff(Job):
    """Compare two DHCP servers' configuration and report the delta."""

    server_a = ObjectVar(
        model=DHCPServer,
        label="Server A (source / before)",
        description="The reference server, e.g. the Microsoft DHCP server being migrated from.",
    )
    server_b = ObjectVar(
        model=DHCPServer,
        label="Server B (target / after)",
        description="The server to compare against, e.g. the new Kea instance.",
    )
    as_of = StringVar(
        required=False,
        label="As of (ISO 8601, optional)",
        description="Anchor the comparison at a recording-time instant; defaults to current beliefs.",
    )
    fail_on_drift = BooleanVar(
        default=False,
        label="Fail on drift",
        description="Mark this job FAILED when the two configs differ, so JobResult webhooks/notifications fire.",
    )

    class Meta:
        """Job metadata."""

        name = "DHCP Server Config Diff"
        description = "Compare two DHCP servers (e.g. MS vs Kea), subnet by subnet, and report the migration delta."
        has_sensitive_variables = False

    def run(self, server_a, server_b, as_of="", fail_on_drift=False):  # type: ignore[override]
        """Compute and log the config delta between two servers."""
        from django.utils.dateparse import parse_datetime

        anchor = parse_datetime(as_of) if as_of else None
        if as_of and anchor is None:
            self.logger.warning("Could not parse as_of %r; using current beliefs.", as_of)

        diff = diff_servers(server_a, server_b, as_of=anchor)
        summary = summarize(diff)

        self.logger.info(
            "Compared %s -> %s: +%d only on B, -%d only on A, ~%d differ, =%d identical.",
            server_a.name,
            server_b.name,
            len(diff.added),
            len(diff.removed),
            len(diff.changed),
            diff.unchanged_count,
        )
        for s in diff.added:
            self.logger.info("Only on %s: %s", server_b.name, s.prefix, extra={"grouping": "added"})
        for s in diff.removed:
            self.logger.warning("Only on %s: %s", server_a.name, s.prefix, extra={"grouping": "removed"})
        for change in diff.changed:
            for field, before, after in change.rows():
                self.logger.warning(
                    "%s differs in %s: %r -> %r",
                    change.prefix,
                    field,
                    before,
                    after,
                    extra={"grouping": "changed"},
                )
        if diff.server_options_only_a or diff.server_options_only_b:
            self.logger.warning(
                "Server-level options differ: only-A=%s only-B=%s",
                summary["server_options_only_a"],
                summary["server_options_only_b"],
                extra={"grouping": "changed"},
            )

        if not diff.has_drift:
            self.logger.info("Configs match: no drift between %s and %s.", server_a.name, server_b.name)
        elif fail_on_drift:
            raise ConfigDriftError(
                f"{server_a.name} and {server_b.name} configs differ "
                f"(+{len(diff.added)}/-{len(diff.removed)}/~{len(diff.changed)})."
            )

        return summary


jobs = [DHCPServerConfigDiff]
register_jobs(*jobs)
