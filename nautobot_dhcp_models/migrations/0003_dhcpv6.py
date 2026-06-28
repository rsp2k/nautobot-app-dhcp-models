"""Migration 0003 -- DHCPv6 + prefix delegation.

Two layers, mirroring how 0001 (plain tables) relates to 0002 (bitemporal):

1. **Portable base layer** (both backends, database + state):
   - Additive ``AddField``s for the DHCPv6 fields on existing models (scope v6/PD
     operational fields, reservation ``duid``, lease ``lease_type``/
     ``prefix_length``/``preferred_lifetime``/``iaid``, the 7th ``pd_pool``
     option parent). All nullable/blank, so MySQL-safe.
   - ``CreateModel`` for the two new PD models in pre-bitemporal shape (plain
     tables + ``unique_together``).
   - Swap the ``dhcpoption_exactly_one_parent`` CHECK constraint for the 7-parent
     version.

2. **Bitemporal layer** (``SeparateDatabaseAndState``, appended last):
   - ``database_operations``: Postgres-only ``RunPython`` that adds
     ``valid_during``/``recorded_during``/``entry_id`` to the two new tables,
     drops their plain unique, installs the partial-unique index + GiST
     exclusion -- and rebuilds DHCPOption's partial-unique + GiST so the
     COALESCE list includes the new ``pd_pool_id`` parent.
   - ``state_operations``: gated on ``BITEMPORAL_ENABLED`` -- ``AddField`` the
     three range/uuid columns to the two new models and clear their
     ``unique_together`` so the state graph matches the real Postgres model.

On MySQL the whole bitemporal layer is a no-op and the new tables keep their
plain ``unique_together`` from the base layer.
"""

import django.core.serializers.json
import django.core.validators
from django.db import migrations, models
import django.db.models.deletion
import nautobot.core.models.fields
import nautobot.extras.models.mixins
import nautobot.ipam.fields
import uuid

from nautobot_dhcp_models.bitemporal import BITEMPORAL_ENABLED, schema_editor_is_postgres

APP_PREFIX = "nautobot_dhcp_models_"

# Same sentinel rationale as 0002: COALESCE nullable parent FKs to a value that a
# real uuid4 PK structurally cannot equal (its version nibble is always '4'), so
# Postgres' "NULLs are distinct" doesn't defeat the one-current-value-per-parent rule.
SENTINEL = "'00000000-0000-0000-0000-000000000000'::uuid"

# DHCPOption now has a 7th nullable parent (pd_pool). The partial-unique index and
# GiST exclusion from 0002 must be rebuilt to COALESCE this column too.
_OPTION_PARENT_COLS = (
    "server_id",
    "shared_network_id",
    "scope_id",
    "pool_id",
    "pd_pool_id",
    "reservation_id",
    "client_class_id",
)
_OPTION_EXPRS = [f"(COALESCE({col}, {SENTINEL}))" for col in _OPTION_PARENT_COLS] + ["option_definition_id"]
# The 0002-era expression list (no pd_pool) -- used to rebuild on reverse.
_OPTION_EXPRS_PRE_V6 = [
    f"(COALESCE({col}, {SENTINEL}))" for col in _OPTION_PARENT_COLS if col != "pd_pool_id"
] + ["option_definition_id"]

# New bitemporal tables introduced here. (table, unique_cols_to_drop, index_exprs).
# Both have all-scalar natural keys, so the index expressions are bare columns
# (no COALESCE sentinel needed, unlike dhcpoption).
V6_BITEMPORAL_TABLES = [
    (
        "dhcpprefixdelegationpool",
        ["scope_id", "prefix", "prefix_length", "delegated_length"],
        ["scope_id", "prefix", "prefix_length", "delegated_length"],
    ),
    (
        "dhcpdelegatedprefixreservation",
        ["scope_id", "delegated_prefix", "delegated_prefix_length"],
        ["scope_id", "delegated_prefix", "delegated_prefix_length"],
    ),
]


def _rebuild_option_indexes(cursor, exprs):
    """Drop and recreate DHCPOption's partial-unique index + GiST exclusion with ``exprs``."""
    table = APP_PREFIX + "dhcpoption"
    cursor.execute("DROP INDEX IF EXISTS dhcpoption_current_unique;")
    cursor.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS dhcpoption_no_belief_overlap;")
    index_cols = ", ".join(exprs)
    cursor.execute(
        f"""
        CREATE UNIQUE INDEX IF NOT EXISTS dhcpoption_current_unique
            ON {table} ({index_cols})
            WHERE upper_inf(recorded_during);
        """
    )
    gist_expressions = ", ".join(f"{e} WITH =" for e in exprs)
    cursor.execute(
        f"""
        ALTER TABLE {table}
            ADD CONSTRAINT dhcpoption_no_belief_overlap
            EXCLUDE USING gist (
                {gist_expressions},
                recorded_during WITH &&
            ) WHERE (upper_inf(recorded_during));
        """
    )


def _apply_bitemporal_to_table(cursor, short, drop_cols, index_exprs):
    """Add bitemporal columns + partial-unique + GiST to one freshly-created table.

    Identical per-table logic to 0002's loop. The backfill is a no-op here (the
    table was just created empty) but is kept for re-run safety.
    """
    table = APP_PREFIX + short
    cursor.execute(
        f"""
        ALTER TABLE {table}
            ADD COLUMN IF NOT EXISTS valid_during    tstzrange,
            ADD COLUMN IF NOT EXISTS recorded_during tstzrange,
            ADD COLUMN IF NOT EXISTS entry_id        uuid;
        """
    )
    cursor.execute(
        f"""
        UPDATE {table}
        SET valid_during    = tstzrange(COALESCE(created, now()), NULL, '[)'),
            recorded_during = tstzrange(COALESCE(created, now()), NULL, '[)'),
            entry_id        = gen_random_uuid()
        WHERE valid_during IS NULL OR recorded_during IS NULL OR entry_id IS NULL;
        """
    )
    cursor.execute(
        f"""
        ALTER TABLE {table}
            ALTER COLUMN valid_during    SET NOT NULL,
            ALTER COLUMN recorded_during SET NOT NULL,
            ALTER COLUMN entry_id        SET NOT NULL;
        """
    )
    if drop_cols:
        cols_array_sql = "ARRAY[" + ", ".join(f"'{c}'" for c in drop_cols) + "]::text[]"
        cursor.execute(
            f"""
            DO $$
            DECLARE
                con_name text;
            BEGIN
                FOR con_name IN
                    SELECT c.conname
                    FROM pg_constraint c
                    JOIN pg_class t ON t.oid = c.conrelid
                    WHERE t.relname = '{table}'
                      AND c.contype = 'u'
                      AND (
                        SELECT array_agg(a.attname::text ORDER BY a.attname::text)
                        FROM unnest(c.conkey) AS k(attnum)
                        JOIN pg_attribute a
                          ON a.attrelid = c.conrelid AND a.attnum = k.attnum
                      ) = (
                        SELECT array_agg(x ORDER BY x)
                        FROM unnest({cols_array_sql}) AS x
                      )
                LOOP
                    EXECUTE format('ALTER TABLE {table} DROP CONSTRAINT %I', con_name);
                END LOOP;
            END$$;
            """
        )
    index_cols = ", ".join(index_exprs)
    cursor.execute(
        f"""
        CREATE UNIQUE INDEX IF NOT EXISTS {short}_current_unique
            ON {table} ({index_cols})
            WHERE upper_inf(recorded_during);
        """
    )
    gist_expressions = ", ".join(f"{e} WITH =" for e in index_exprs)
    cursor.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {short}_no_belief_overlap;")
    cursor.execute(
        f"""
        ALTER TABLE {table}
            ADD CONSTRAINT {short}_no_belief_overlap
            EXCLUDE USING gist (
                {gist_expressions},
                recorded_during WITH &&
            ) WHERE (upper_inf(recorded_during));
        """
    )


def apply_v6_bitemporal(apps, schema_editor):
    """Bitemporalize the two new PD tables and widen DHCPOption's indexes for pd_pool."""
    if not schema_editor_is_postgres(schema_editor):
        return
    cursor = schema_editor.connection.cursor()
    # btree_gist already installed by 0002; IF NOT EXISTS keeps this safe on re-run.
    cursor.execute("CREATE EXTENSION IF NOT EXISTS btree_gist;")
    for short, drop_cols, index_exprs in V6_BITEMPORAL_TABLES:
        _apply_bitemporal_to_table(cursor, short, drop_cols, index_exprs)
    _rebuild_option_indexes(cursor, _OPTION_EXPRS)


def unapply_v6_bitemporal(apps, schema_editor):
    """Reverse: restore DHCPOption's pre-v6 indexes, tear down the two PD tables' bitemporality.

    Lossy in the same way as 0002's reverse: superseded belief rows on the new
    tables are deleted so the plain UNIQUE can be restored, AND every DHCPOption
    attached to a pd_pool is deleted. The latter is mandatory: rolling back the
    pd_pool feature drops the column those options hang off, and the pre-v6 option
    index (no pd_pool in its COALESCE list) would collapse two current pd_pool
    options onto an all-sentinel key and fail with a duplicate-key error. Back up
    before reversing if that history matters.
    """
    if not schema_editor_is_postgres(schema_editor):
        return
    cursor = schema_editor.connection.cursor()
    # pd_pool_id column still exists here (the base-layer AddField reverses after
    # this block). Delete pd_pool-attached options BEFORE rebuilding the pre-v6
    # indexes, else current pd_pool options collide under the sentinel-collapsed key.
    cursor.execute(f"DELETE FROM {APP_PREFIX}dhcpoption WHERE pd_pool_id IS NOT NULL;")
    cursor.execute("SET CONSTRAINTS ALL IMMEDIATE;")
    _rebuild_option_indexes(cursor, _OPTION_EXPRS_PRE_V6)
    for short, drop_cols, _index_exprs in V6_BITEMPORAL_TABLES:
        table = APP_PREFIX + short
        cursor.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {short}_no_belief_overlap;")
        cursor.execute(f"DROP INDEX IF EXISTS {short}_current_unique;")
        if drop_cols:
            cursor.execute(f"DELETE FROM {table} WHERE NOT upper_inf(recorded_during);")
            # The DELETE queues deferred FK trigger events; Postgres forbids a
            # subsequent ALTER TABLE on a table that still has pending triggers.
            # Force them to fire now so the column-drop DDL below can proceed.
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE;")
            nk_cols = ", ".join(drop_cols)
            cursor.execute(f"ALTER TABLE {table} ADD CONSTRAINT {short}_natural_unique UNIQUE ({nk_cols});")
        cursor.execute(
            f"""
            ALTER TABLE {table}
                DROP COLUMN IF EXISTS valid_during,
                DROP COLUMN IF EXISTS recorded_during,
                DROP COLUMN IF EXISTS entry_id;
            """
        )


def _v6_state_operations():
    """State-only AddField of the bitemporal columns + clear unique_together (Postgres only)."""
    if not BITEMPORAL_ENABLED:
        return []

    import uuid as _uuid

    from django.contrib.postgres.fields import DateTimeRangeField
    from django.db import models as _m

    from nautobot_dhcp_models.bitemporal import _open_belief_window

    field_defs = [
        (
            "valid_during",
            DateTimeRangeField(
                default=_open_belief_window,
                help_text="Wall-clock window when the fact was true in the world.",
            ),
        ),
        (
            "recorded_during",
            DateTimeRangeField(
                default=_open_belief_window,
                help_text="Window during which this row was Nautobot's current belief.",
            ),
        ),
        (
            "entry_id",
            _m.UUIDField(
                default=_uuid.uuid4,
                editable=False,
                help_text="Stable identifier for this specific belief row (distinct from id).",
            ),
        ),
    ]

    ops = []
    for model_name in ("dhcpprefixdelegationpool", "dhcpdelegatedprefixreservation"):
        for fname, fval in field_defs:
            ops.append(migrations.AddField(model_name=model_name, name=fname, field=fval))
        ops.append(migrations.AlterUniqueTogether(name=model_name, unique_together=set()))
    return ops


class Migration(migrations.Migration):
    """DHCPv6 + prefix-delegation: additive fields, two PD models, pd_pool option parent."""

    dependencies = [
        ("extras", "0132_approval_workflow_seed_data"),
        ("nautobot_dhcp_models", "0002_bitemporal"),
    ]

    operations = [
        migrations.CreateModel(
            name="DHCPDelegatedPrefixReservation",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False, unique=True)),
                ("created", models.DateTimeField(auto_now_add=True, null=True)),
                ("last_updated", models.DateTimeField(auto_now=True, null=True)),
                ("_custom_field_data", models.JSONField(blank=True, default=dict, encoder=django.core.serializers.json.DjangoJSONEncoder)),
                ("delegated_prefix", nautobot.ipam.fields.VarbinaryIPField(db_index=True)),
                ("delegated_prefix_length", models.PositiveSmallIntegerField(validators=[django.core.validators.MinValueValidator(0), django.core.validators.MaxValueValidator(128)])),
                ("identifier_type", models.CharField(default="duid", max_length=20)),
                ("duid", models.CharField(blank=True, max_length=255)),
                ("mac_address", models.CharField(blank=True, max_length=17)),
                ("client_id", models.CharField(blank=True, max_length=255)),
                ("hostname", models.CharField(blank=True, max_length=255)),
                ("excluded_prefix", nautobot.ipam.fields.VarbinaryIPField(blank=True, db_index=True, null=True)),
                ("excluded_prefix_length", models.PositiveSmallIntegerField(blank=True, null=True, validators=[django.core.validators.MinValueValidator(0), django.core.validators.MaxValueValidator(128)])),
                ("family", models.PositiveSmallIntegerField(db_index=True, default=6, editable=False)),
                ("description", models.TextField(blank=True)),
            ],
            options={
                "verbose_name": "DHCP Delegated Prefix Reservation",
                "verbose_name_plural": "DHCP Delegated Prefix Reservations",
                "ordering": ("scope", "delegated_prefix", "delegated_prefix_length"),
            },
            bases=(nautobot.extras.models.mixins.DataComplianceModelMixin, nautobot.extras.models.mixins.DynamicGroupMixin, nautobot.extras.models.mixins.NotesMixin, models.Model),
        ),
        migrations.CreateModel(
            name="DHCPPrefixDelegationPool",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False, unique=True)),
                ("created", models.DateTimeField(auto_now_add=True, null=True)),
                ("last_updated", models.DateTimeField(auto_now=True, null=True)),
                ("_custom_field_data", models.JSONField(blank=True, default=dict, encoder=django.core.serializers.json.DjangoJSONEncoder)),
                ("prefix", nautobot.ipam.fields.VarbinaryIPField(db_index=True)),
                ("prefix_length", models.PositiveSmallIntegerField(validators=[django.core.validators.MinValueValidator(0), django.core.validators.MaxValueValidator(128)])),
                ("delegated_length", models.PositiveSmallIntegerField(validators=[django.core.validators.MinValueValidator(0), django.core.validators.MaxValueValidator(128)])),
                ("excluded_prefix", nautobot.ipam.fields.VarbinaryIPField(blank=True, db_index=True, null=True)),
                ("excluded_prefix_length", models.PositiveSmallIntegerField(blank=True, null=True, validators=[django.core.validators.MinValueValidator(0), django.core.validators.MaxValueValidator(128)])),
                ("family", models.PositiveSmallIntegerField(db_index=True, default=6, editable=False)),
                ("description", models.TextField(blank=True)),
            ],
            options={
                "verbose_name": "DHCP Prefix Delegation Pool",
                "verbose_name_plural": "DHCP Prefix Delegation Pools",
                "ordering": ("scope", "prefix", "prefix_length"),
            },
            bases=(nautobot.extras.models.mixins.DataComplianceModelMixin, nautobot.extras.models.mixins.DynamicGroupMixin, nautobot.extras.models.mixins.NotesMixin, models.Model),
        ),
        migrations.RemoveConstraint(
            model_name="dhcpoption",
            name="dhcpoption_exactly_one_parent",
        ),
        migrations.AddField(
            model_name="dhcplease",
            name="iaid",
            field=models.CharField(blank=True, max_length=32),
        ),
        migrations.AddField(
            model_name="dhcplease",
            name="lease_type",
            field=models.CharField(db_index=True, default="na", max_length=4),
        ),
        migrations.AddField(
            model_name="dhcplease",
            name="preferred_lifetime",
            field=models.PositiveIntegerField(blank=True, null=True, validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(4294967295)]),
        ),
        migrations.AddField(
            model_name="dhcplease",
            name="prefix_length",
            field=models.PositiveSmallIntegerField(blank=True, null=True, validators=[django.core.validators.MinValueValidator(0), django.core.validators.MaxValueValidator(128)]),
        ),
        migrations.AddField(
            model_name="dhcpreservation",
            name="duid",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="dhcpscope",
            name="allocator",
            field=models.CharField(blank=True, max_length=16),
        ),
        migrations.AddField(
            model_name="dhcpscope",
            name="interface",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="dhcpscope",
            name="interface_id",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="dhcpscope",
            name="pd_allocator",
            field=models.CharField(blank=True, max_length=16),
        ),
        migrations.AddField(
            model_name="dhcpscope",
            name="preferred_lifetime",
            field=models.PositiveIntegerField(blank=True, null=True, validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(4294967295)]),
        ),
        migrations.AddField(
            model_name="dhcpscope",
            name="rapid_commit",
            field=models.BooleanField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="dhcpscope",
            name="relay_addresses",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="dhcpscope",
            name="reservations_in_subnet",
            field=models.BooleanField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="dhcpscope",
            name="reservations_out_of_pool",
            field=models.BooleanField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="dhcpprefixdelegationpool",
            name="client_class",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="pd_pools", to="nautobot_dhcp_models.dhcpclientclass"),
        ),
        migrations.AddField(
            model_name="dhcpprefixdelegationpool",
            name="scope",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="pd_pools", to="nautobot_dhcp_models.dhcpscope"),
        ),
        migrations.AddField(
            model_name="dhcpprefixdelegationpool",
            name="tags",
            field=nautobot.core.models.fields.TagsField(through="extras.TaggedItem", to="extras.Tag"),
        ),
        migrations.AddField(
            model_name="dhcpdelegatedprefixreservation",
            name="scope",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="delegated_prefix_reservations", to="nautobot_dhcp_models.dhcpscope"),
        ),
        migrations.AddField(
            model_name="dhcpdelegatedprefixreservation",
            name="tags",
            field=nautobot.core.models.fields.TagsField(through="extras.TaggedItem", to="extras.Tag"),
        ),
        # pd_pool must exist on dhcpoption BEFORE the CHECK constraint references it.
        # (The autodetector doesn't track Q-expression field deps, so it emitted the
        # constraint ahead of this column; reordered by hand.)
        migrations.AddField(
            model_name="dhcpoption",
            name="pd_pool",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="options", to="nautobot_dhcp_models.dhcpprefixdelegationpool"),
        ),
        migrations.AddConstraint(
            model_name="dhcpoption",
            constraint=models.CheckConstraint(check=models.Q(models.Q(("client_class__isnull", True), ("pd_pool__isnull", True), ("pool__isnull", True), ("reservation__isnull", True), ("scope__isnull", True), ("server__isnull", False), ("shared_network__isnull", True)), models.Q(("client_class__isnull", True), ("pd_pool__isnull", True), ("pool__isnull", True), ("reservation__isnull", True), ("scope__isnull", True), ("server__isnull", True), ("shared_network__isnull", False)), models.Q(("client_class__isnull", True), ("pd_pool__isnull", True), ("pool__isnull", True), ("reservation__isnull", True), ("scope__isnull", False), ("server__isnull", True), ("shared_network__isnull", True)), models.Q(("client_class__isnull", True), ("pd_pool__isnull", True), ("pool__isnull", False), ("reservation__isnull", True), ("scope__isnull", True), ("server__isnull", True), ("shared_network__isnull", True)), models.Q(("client_class__isnull", True), ("pd_pool__isnull", False), ("pool__isnull", True), ("reservation__isnull", True), ("scope__isnull", True), ("server__isnull", True), ("shared_network__isnull", True)), models.Q(("client_class__isnull", True), ("pd_pool__isnull", True), ("pool__isnull", True), ("reservation__isnull", False), ("scope__isnull", True), ("server__isnull", True), ("shared_network__isnull", True)), models.Q(("client_class__isnull", False), ("pd_pool__isnull", True), ("pool__isnull", True), ("reservation__isnull", True), ("scope__isnull", True), ("server__isnull", True), ("shared_network__isnull", True)), _connector="OR"), name="dhcpoption_exactly_one_parent"),
        ),
        migrations.AlterUniqueTogether(
            name="dhcpprefixdelegationpool",
            unique_together={("scope", "prefix", "prefix_length", "delegated_length")},
        ),
        migrations.AlterUniqueTogether(
            name="dhcpdelegatedprefixreservation",
            unique_together={("scope", "delegated_prefix", "delegated_prefix_length")},
        ),
        # Bitemporal layer: Postgres-only DB ops + (gated) state ops so the two new
        # PD tables get the belief-log machinery and DHCPOption's indexes widen for pd_pool.
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(apply_v6_bitemporal, reverse_code=unapply_v6_bitemporal),
            ],
            state_operations=_v6_state_operations(),
        ),
    ]
