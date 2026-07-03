"""Bitemporal behavior tests for the DHCP models.

These run on PostgreSQL only. On MySQL the bitemporal columns don't exist (the
0002 migration is a no-op there) so the @skipUnless suites are skipped.
"""

import datetime
import time
import unittest

from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from nautobot.apps.testing import TestCase

from nautobot_dhcp_models import models
from nautobot_dhcp_models.bitemporal import BITEMPORAL_ENABLED, ConcurrentAmendError
from nautobot_dhcp_models.tests import setup_dhcp_fixtures


@unittest.skipUnless(BITEMPORAL_ENABLED, "Bitemporal features require PostgreSQL")
class SequencedAmendTests(TestCase):
    """save() is in-place; amend() rotates the belief log."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)

    def test_first_save_opens_belief_window(self):
        res = models.DHCPReservation.objects.create(
            scope=self.scope, ip_address=self.ip1, mac_address="aa:bb:cc:dd:ee:01"
        )
        res.refresh_from_db()
        self.assertIsNotNone(res.entry_id)
        self.assertIsNone(res.recorded_during.upper)
        self.assertIsNone(res.valid_during.upper)
        self.assertEqual(res.valid_during.lower, res.recorded_during.lower)

    def test_amend_closes_prior_and_creates_successor(self):
        res = models.DHCPReservation.objects.create(
            scope=self.scope, ip_address=self.ip1, mac_address="aa:bb:cc:dd:ee:01"
        )
        original_pk, original_entry = res.pk, res.entry_id

        res.amend(hostname="printer-1")

        self.assertNotEqual(res.pk, original_pk)
        self.assertNotEqual(res.entry_id, original_entry)
        self.assertEqual(res.hostname, "printer-1")

        prior = models.DHCPReservation.all_versions.get(pk=original_pk)
        self.assertIsNotNone(prior.recorded_during.upper)

        current = models.DHCPReservation.objects.filter(scope=self.scope, ip_address=self.ip1)
        self.assertEqual(current.count(), 1)
        self.assertEqual(current.first().pk, res.pk)

    def test_save_does_not_amend(self):
        scope = models.DHCPScope.objects.get(pk=self.scope.pk)
        original_pk = scope.pk
        scope.description = "edited"
        scope.save()
        self.assertEqual(scope.pk, original_pk)
        self.assertEqual(models.DHCPScope.all_versions.filter(server=self.server, prefix=self.prefix).count(), 1)

    def test_history_contains_all_belief_rows(self):
        scope = models.DHCPScope.objects.create(server=self.server, prefix=self.prefix2_extra())
        scope.amend(state="disabled")
        scope.amend(description="decommissioning")
        hist = list(scope.history())
        self.assertEqual(len(hist), 3)
        for earlier, later in zip(hist, hist[1:]):
            self.assertLess(earlier.recorded_during.lower, later.recorded_during.lower)

    def prefix2_extra(self):
        """A third prefix for a fresh scope natural key."""
        from nautobot.ipam.models import Prefix

        return Prefix.objects.create(prefix="10.0.9.0/24", namespace=self.namespace, type="Network", status=self.status)


@unittest.skipUnless(BITEMPORAL_ENABLED, "Bitemporal features require PostgreSQL")
class QuerySetSliceTests(TestCase):
    """.current() / .as_of() slice the belief log correctly."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)

    def test_current_excludes_amended_rows(self):
        self.scope.amend(state="disabled")
        self.scope.amend(description="v3")
        self.assertEqual(models.DHCPScope.objects.filter(server=self.server, prefix=self.prefix).count(), 1)
        self.assertEqual(models.DHCPScope.all_versions.filter(server=self.server, prefix=self.prefix).count(), 3)

    def test_as_of_returns_belief_at_instant(self):
        time.sleep(0.01)
        between = timezone.now()
        time.sleep(0.01)
        self.scope.amend(description="after")
        rows = models.DHCPScope.all_versions.filter(server=self.server, prefix=self.prefix).as_of(between)
        self.assertEqual(rows.count(), 1)
        self.assertNotEqual(rows.first().description, "after")


@unittest.skipUnless(BITEMPORAL_ENABLED, "Bitemporal features require PostgreSQL")
class PartialUniqueIndexTests(TestCase):
    """Many closed-belief rows are fine; two current rows for one natural key are not."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)

    def test_multiple_historical_rows_allowed(self):
        for i in range(5):
            self.scope.amend(description=f"v{i}")
        self.assertEqual(models.DHCPScope.all_versions.filter(server=self.server, prefix=self.prefix).count(), 6)
        self.assertEqual(models.DHCPScope.objects.filter(server=self.server, prefix=self.prefix).count(), 1)

    def test_duplicate_current_belief_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            # A second current scope for the same (server, prefix) violates the
            # partial unique index WHERE upper_inf(recorded_during).
            dup = models.DHCPScope(server=self.server, prefix=self.prefix, name="dup")
            dup.save()


@unittest.skipUnless(BITEMPORAL_ENABLED, "Bitemporal features require PostgreSQL")
class DHCPOptionCoalesceUniquenessTests(TestCase):
    """The COALESCE partial-unique enforces one current value per (parent, code)
    while allowing the same code under different parents."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)
        cls.optdef = models.DHCPOptionDefinition.objects.create(
            code=6, name="domain-name-servers", space="dhcp4", data_type="ipv4-address"
        )

    def test_same_code_same_parent_rejected(self):
        models.DHCPOption.objects.create(scope=self.scope, option_definition=self.optdef, value="10.0.0.1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            models.DHCPOption.objects.create(scope=self.scope, option_definition=self.optdef, value="10.0.0.2")

    def test_same_code_different_parents_allowed(self):
        models.DHCPOption.objects.create(scope=self.scope, option_definition=self.optdef, value="10.0.0.1")
        # Same option code, different scope parent -> allowed.
        models.DHCPOption.objects.create(scope=self.scope2, option_definition=self.optdef, value="10.0.1.1")
        # Same option code, a server-level parent (different parent column) -> allowed.
        models.DHCPOption.objects.create(server=self.server, option_definition=self.optdef, value="8.8.8.8")
        self.assertEqual(models.DHCPOption.objects.filter(option_definition=self.optdef).count(), 3)

    def test_exactly_one_parent_enforced(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            # Two parents set -> CheckConstraint violation.
            models.DHCPOption.objects.create(
                scope=self.scope, server=self.server, option_definition=self.optdef, value="x"
            )

    def test_amended_option_does_not_block_new_current(self):
        opt = models.DHCPOption.objects.create(scope=self.scope, option_definition=self.optdef, value="10.0.0.1")
        opt.amend(value="10.0.0.2")
        # Prior is closed; a single current remains.
        self.assertEqual(
            models.DHCPOption.all_versions.filter(scope=self.scope, option_definition=self.optdef).count(), 2
        )
        self.assertEqual(models.DHCPOption.objects.filter(scope=self.scope, option_definition=self.optdef).count(), 1)


@unittest.skipUnless(BITEMPORAL_ENABLED, "Bitemporal features require PostgreSQL")
class DHCPLeaseChurnControlTests(TestCase):
    """Renewal -> in-place save(); new holder -> amend(). Each address keeps an
    occupancy timeline, and wire-time queries resolve the right holder."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)

    def _range(self, lower, upper):
        from psycopg2.extras import DateTimeTZRange

        return DateTimeTZRange(lower=lower, upper=upper, bounds="[)")

    def test_renewal_is_in_place_new_holder_is_amend(self):
        t0 = timezone.now()
        t1 = t0 + datetime.timedelta(hours=1)
        t2 = t0 + datetime.timedelta(hours=2)
        t3 = t0 + datetime.timedelta(hours=3)

        lease = models.DHCPLease.objects.create(
            scope=self.scope,
            ip_address="10.0.0.50",
            mac_address="aa:bb:cc:00:00:01",
            lease_state="active",
            starts=t0,
            expires=t1,
            valid_during=self._range(t0, t1),
        )
        original_pk = lease.pk

        # Renewal: same client, window extends. In-place save() -> one belief row.
        lease.expires = t2
        lease.valid_during = self._range(t0, t2)
        lease.save()
        self.assertEqual(lease.pk, original_pk)
        self.assertEqual(models.DHCPLease.all_versions.filter(scope=self.scope, ip_address="10.0.0.50").count(), 1)

        # New holder: different MAC -> amend() opens a fresh belief.
        lease.amend(mac_address="aa:bb:cc:00:00:02", valid_during=self._range(t2, t3))
        self.assertEqual(models.DHCPLease.all_versions.filter(scope=self.scope, ip_address="10.0.0.50").count(), 2)
        self.assertEqual(models.DHCPLease.objects.filter(scope=self.scope, ip_address="10.0.0.50").count(), 1)

    def test_for_wire_time_resolves_holder(self):
        t0 = timezone.now()
        t1 = t0 + datetime.timedelta(hours=1)
        t2 = t0 + datetime.timedelta(hours=2)

        lease = models.DHCPLease.objects.create(
            scope=self.scope,
            ip_address="10.0.0.60",
            mac_address="aa:bb:cc:00:00:0a",
            lease_state="active",
            valid_during=self._range(t0, t1),
        )
        lease.amend(mac_address="aa:bb:cc:00:00:0b", valid_during=self._range(t1, t2))

        first_holder = t0 + datetime.timedelta(minutes=30)
        second_holder = t1 + datetime.timedelta(minutes=30)

        held_first = models.DHCPLease.all_versions.for_wire_time(first_holder).filter(ip_address="10.0.0.60")
        held_second = models.DHCPLease.all_versions.for_wire_time(second_holder).filter(ip_address="10.0.0.60")
        self.assertEqual(held_first.count(), 1)
        self.assertEqual(held_first.first().mac_address, "aa:bb:cc:00:00:0a")
        self.assertEqual(held_second.count(), 1)
        self.assertEqual(held_second.first().mac_address, "aa:bb:cc:00:00:0b")

    def test_active_helper_filters_state(self):
        models.DHCPLease.objects.create(scope=self.scope, ip_address="10.0.0.70", lease_state="active")
        models.DHCPLease.objects.create(scope=self.scope, ip_address="10.0.0.71", lease_state="expired")
        self.assertEqual(models.DHCPLease.objects.active().count(), 1)


@unittest.skipUnless(BITEMPORAL_ENABLED, "Bitemporal features require PostgreSQL")
class AmendConcurrencyTests(TestCase):
    """amend() detects a concurrently-closed prior row and raises rather than corrupt."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)

    def test_amend_on_already_closed_prior_raises(self):
        from psycopg2.extras import DateTimeTZRange

        res = models.DHCPReservation.objects.create(
            scope=self.scope, ip_address=self.ip1, mac_address="aa:bb:cc:dd:ee:99"
        )
        models.DHCPReservation.all_versions.filter(pk=res.pk).update(
            recorded_during=DateTimeTZRange(lower=res.recorded_during.lower, upper=timezone.now(), bounds="[)")
        )
        with self.assertRaises(ConcurrentAmendError):
            res.amend(hostname="late")


@unittest.skipUnless(BITEMPORAL_ENABLED, "Bitemporal features require PostgreSQL")
class AmendRobustnessTests(TestCase):
    """Hamilton H-2/H-4a: amend() is a no-op when nothing changes, and restores
    ``self`` cleanly when the successor fails validation."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)

    def test_noop_amend_creates_no_belief_row(self):
        res = models.DHCPReservation.objects.create(
            scope=self.scope, ip_address=self.ip1, mac_address="aa:bb:cc:dd:ee:01", hostname="printer"
        )
        original_pk = res.pk
        res.amend(hostname="printer")  # identical -> no-op
        self.assertEqual(res.pk, original_pk)
        self.assertEqual(models.DHCPReservation.all_versions.filter(scope=self.scope, ip_address=self.ip1).count(), 1)

    def test_amend_rejects_system_managed_keys(self):
        import uuid

        res = models.DHCPReservation.objects.create(
            scope=self.scope, ip_address=self.ip1, mac_address="aa:bb:cc:dd:ee:03"
        )
        for managed in ("entry_id", "recorded_during", "pk"):
            with self.assertRaises(ValueError):
                res.amend(**{managed: uuid.uuid4()})

    def test_failed_amend_leaves_self_and_db_intact(self):
        from django.core.exceptions import ValidationError
        from nautobot.ipam.models import IPAddress, Prefix

        Prefix.objects.create(prefix="2001:db8::/64", namespace=self.namespace, type="Network", status=self.status)
        v6 = IPAddress.objects.create(address="2001:db8::1/128", namespace=self.namespace, status=self.status)

        res = models.DHCPReservation.objects.create(
            scope=self.scope, ip_address=self.ip1, mac_address="aa:bb:cc:dd:ee:02"
        )
        original_pk, original_entry, original_ip = res.pk, res.entry_id, res.ip_address

        # amend to an IPv6 address with a v4-only identifier (client-id) -> clean()
        # rejects it inside _sequenced_amend (an IPv6 reservation must use
        # duid/flex-id/hw-address).
        with self.assertRaises(ValidationError):
            res.amend(ip_address=v6, identifier_type="client-id")

        # self must be restored to the pre-amend state, not a poisoned pk-less row.
        self.assertEqual(res.pk, original_pk)
        self.assertEqual(res.entry_id, original_entry)
        self.assertEqual(res.ip_address, original_ip)
        self.assertFalse(res._state.adding)
        # The prior belief is still the single current row; nothing was closed.
        rows = models.DHCPReservation.all_versions.filter(scope=self.scope, ip_address=self.ip1)
        self.assertEqual(rows.count(), 1)
        self.assertIsNone(rows.first().recorded_during.upper)
        # And the restored instance still saves in place without minting a row.
        res.hostname = "ok"
        res.save()
        self.assertEqual(res.pk, original_pk)


@unittest.skipUnless(BITEMPORAL_ENABLED, "Bitemporal features require PostgreSQL")
class ManagerAndQuerySetTests(TestCase):
    """Default manager is current-only; all_versions is unfiltered; restrict() works."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)

    def test_all_versions_present_on_every_bitemporal_model(self):
        for model in (
            models.DHCPSharedNetwork,
            models.DHCPScope,
            models.DHCPPool,
            models.DHCPExclusion,
            models.DHCPReservation,
            models.DHCPClientClass,
            models.DHCPOption,
            models.DHCPLease,
        ):
            self.assertTrue(hasattr(model, "all_versions"), msg=f"{model.__name__} needs all_versions")

    def test_restrict_is_available(self):
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.create(username="restricttest")
        restricted = models.DHCPScope.objects.all().restrict(user, "view")
        self.assertIsNotNone(restricted)
        # The lease custom queryset must also be restrictable.
        self.assertIsNotNone(models.DHCPLease.objects.all().restrict(user, "view"))


@unittest.skipUnless(BITEMPORAL_ENABLED, "Bitemporal features require PostgreSQL")
class FilterSetAcceptsAsOfTests(TestCase):
    """Bitemporal FilterSets declare ?as_of so strict-mode validation doesn't 400."""

    def test_as_of_passes_validation(self):
        from nautobot_dhcp_models.filters import DHCPScopeFilterSet

        fs = DHCPScopeFilterSet(data={"as_of": "2026-06-27T12:00:00Z"})
        self.assertTrue(fs.is_valid(), msg=f"FilterSet rejected as_of: {fs.errors}")


class BackendConsistencyTests(TestCase):
    """Runs on every backend: the constant and field presence track the engine."""

    def test_constant_matches_backend(self):
        self.assertEqual(BITEMPORAL_ENABLED, connection.vendor == "postgresql")

    def test_field_presence_matches_backend(self):
        names = {f.name for f in models.DHCPScope._meta.get_fields()}
        for field in ("valid_during", "recorded_during", "entry_id"):
            if BITEMPORAL_ENABLED:
                self.assertIn(field, names)
            else:
                self.assertNotIn(field, names)


@unittest.skipUnless(BITEMPORAL_ENABLED, "Bitemporal features require PostgreSQL")
class AmendReparentsChildrenTests(TestCase):
    """amend() rotates the parent pk; its children must follow to the successor belief."""

    @classmethod
    def setUpTestData(cls):
        setup_dhcp_fixtures(cls)

    def test_scope_amend_carries_children_to_successor(self):
        pool = models.DHCPPool.objects.create(scope=self.scope, start_address="10.0.0.20", end_address="10.0.0.30")
        models.DHCPReservation.objects.create(scope=self.scope, ip_address=self.ip1, mac_address="aa:bb:cc:dd:ee:22")
        old_pk = self.scope.pk

        scope = models.DHCPScope.objects.get(pk=old_pk)
        scope.amend(description="capacity note")
        self.assertNotEqual(scope.pk, old_pk)  # pk rotated onto the successor

        # Children now hang off the successor belief, not the superseded one.
        self.assertEqual(scope.pools.count(), 1)
        self.assertEqual(scope.reservations.count(), 1)
        pool.refresh_from_db()
        self.assertEqual(pool.scope_id, scope.pk)
        self.assertEqual(models.DHCPPool.objects.filter(scope_id=old_pk).count(), 0)

    def test_shared_network_amend_carries_scopes(self):
        sn = models.DHCPSharedNetwork.objects.create(server=self.server, name="campus")
        member = models.DHCPScope.objects.get(pk=self.scope2.pk)
        member.amend(shared_network=sn)  # scope2 joins the shared network

        old_sn_pk = sn.pk
        sn = models.DHCPSharedNetwork.objects.get(pk=old_sn_pk)
        self.assertEqual(sn.scopes.count(), 1)
        sn.amend(description="renamed link")
        self.assertNotEqual(sn.pk, old_sn_pk)
        self.assertEqual(sn.scopes.count(), 1)  # member scope followed the successor

    def test_amend_leaves_superseded_child_history_untouched(self):
        # A child with its own belief history keeps that history; only the current
        # child belief is repointed, superseded child rows are left alone.
        res = models.DHCPReservation.objects.create(
            scope=self.scope, ip_address=self.ip1, mac_address="aa:bb:cc:dd:ee:33"
        )
        res.amend(hostname="host-a")  # child now has 2 belief rows (1 superseded, 1 current)
        old_scope_pk = self.scope.pk

        scope = models.DHCPScope.objects.get(pk=old_scope_pk)
        scope.amend(description="drift")

        # current reservation belief followed the scope; total belief rows preserved.
        self.assertEqual(scope.reservations.count(), 1)
        self.assertEqual(models.DHCPReservation.all_versions.filter(ip_address=self.ip1).count(), 2)
