"""Re-attach scope children orphaned by a pre-fix bitemporal amend.

A bitemporal ``amend()`` rotates the scope's pk onto the successor belief; before the
SSoT update path re-parented on amend, any scope amended after its children existed
left those children (pools, exclusions, leases, reservations, options) hard-FK'd to the
now-superseded belief -- invisible to the current scope. This one-shot command finds
every superseded scope belief that still holds current children and moves them to the
current belief of the same (server, prefix). Idempotent: a clean store repairs nothing.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from nautobot_dhcp_models.ssot.nautobot import reparent_scope_children


class Command(BaseCommand):
    """Move orphaned scope children onto their current scope belief."""

    help = "Re-attach scope children left on superseded scope beliefs by a pre-fix amend."

    def add_arguments(self, parser):
        """Register the ``--dry-run`` flag."""
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would move without writing.",
        )

    def handle(self, *args, **options):
        """Walk superseded scope beliefs and re-attach their current children."""
        from nautobot_dhcp_models.models import DHCPScope

        dry_run = options["dry_run"]
        moved_total = 0
        scopes = 0
        with transaction.atomic():
            for prior in DHCPScope.all_versions.all():
                if prior.recorded_during.upper is None:
                    continue  # a current belief; nothing to move off it
                current = DHCPScope.objects.filter(server_id=prior.server_id, prefix_id=prior.prefix_id).first()
                if current is None or current.pk == prior.pk:
                    continue
                if dry_run:
                    from nautobot_dhcp_models.models import (
                        DHCPDelegatedPrefixReservation,
                        DHCPExclusion,
                        DHCPLease,
                        DHCPOption,
                        DHCPPool,
                        DHCPPrefixDelegationPool,
                        DHCPReservation,
                    )

                    n = sum(
                        m.objects.filter(scope_id=prior.pk).count()
                        for m in (
                            DHCPPool,
                            DHCPExclusion,
                            DHCPReservation,
                            DHCPOption,
                            DHCPLease,
                            DHCPPrefixDelegationPool,
                            DHCPDelegatedPrefixReservation,
                        )
                    )
                else:
                    n = reparent_scope_children(prior.pk, current.pk)
                if n:
                    scopes += 1
                    moved_total += n
            if dry_run:
                transaction.set_rollback(True)

        verb = "would move" if dry_run else "moved"
        self.stdout.write(self.style.SUCCESS(f"{verb} {moved_total} child row(s) across {scopes} scope(s)."))
