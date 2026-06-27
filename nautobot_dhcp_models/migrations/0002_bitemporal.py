"""Migration 0002 -- turn on bitemporality for the synced-fact DHCP models.

Postgres-only. On MySQL this migration is a no-op (recorded as applied with no
schema changes); MySQL deployments keep the non-bitemporal schema from 0001.

For each bitemporal table this migration (on Postgres):

1. Adds ``valid_during``, ``recorded_during`` (``tstzrange``) and ``entry_id``
   (``uuid``) columns.
2. Backfills existing rows to the open belief window ``[created, +inf)`` with a
   fresh ``entry_id`` (a no-op on a fresh install, meaningful on a re-run).
3. Drops the prior ``UNIQUE`` natural-key constraint (it would reject every
   successor row after an amend).
4. Installs a partial unique index ``WHERE upper_inf(recorded_during)`` so at
   most one current-belief row per natural key exists (the predicate matches the
   ORM's ``recorded_during__upper_inf`` filter so the planner can use the index).
5. Installs a GiST exclusion constraint (requires ``btree_gist``) forbidding
   overlapping current-belief windows for the same natural key.

``DHCPOption`` is special: its natural key includes six NULLABLE parent FKs
(exactly one is set per row). Postgres treats NULLs as distinct in a unique
index, so a bare index would not enforce "one current value per (parent, code)".
We ``COALESCE`` each nullable FK to a sentinel UUID inside both the partial
unique index and the GiST exclusion so the constraint behaves as intended.
"""

from django.core.exceptions import ImproperlyConfigured
from django.db import migrations
from django.db.utils import ProgrammingError

from nautobot_dhcp_models.bitemporal import BITEMPORAL_ENABLED, schema_editor_is_postgres

APP_PREFIX = "nautobot_dhcp_models_"

# Sentinel used to COALESCE DHCPOption's nullable parent FKs in the unique/exclusion
# expressions (Postgres treats NULLs as distinct). Safe because (a) it is only ever an
# index *expression* value, never stored as an FK, and (b) Nautobot PKs are uuid4, whose
# version nibble is always '4', so a real row structurally cannot have the nil UUID as its
# PK and collide (Hamilton L-1). Do not hand-create parent rows with the nil PK.
SENTINEL = "'00000000-0000-0000-0000-000000000000'::uuid"

# COALESCE expressions for DHCPOption's nullable parent FKs.
_OPTION_PARENT_COLS = (
    "server_id",
    "shared_network_id",
    "scope_id",
    "pool_id",
    "reservation_id",
    "client_class_id",
)
_OPTION_EXPRS = [f"(COALESCE({col}, {SENTINEL}))" for col in _OPTION_PARENT_COLS] + ["option_definition_id"]


# (table, unique_cols_to_drop, index_exprs)
#   unique_cols_to_drop -- columns of the prior unique_together constraint to
#       drop (empty when the table never had one, e.g. dhcpoption).
#   index_exprs -- SQL fragments used for the partial unique index columns and
#       the GiST "<expr> WITH =" elements. Bare column names for simple tables;
#       parenthesized COALESCE expressions for dhcpoption.
BITEMPORAL_TABLES = [
    ("dhcpsharednetwork", ["server_id", "name"], ["server_id", "name"]),
    ("dhcpscope", ["server_id", "prefix_id"], ["server_id", "prefix_id"]),
    ("dhcppool", ["scope_id", "start_address", "end_address"], ["scope_id", "start_address", "end_address"]),
    ("dhcpexclusion", ["scope_id", "start_address", "end_address"], ["scope_id", "start_address", "end_address"]),
    ("dhcpreservation", ["scope_id", "ip_address_id"], ["scope_id", "ip_address_id"]),
    ("dhcpclientclass", ["server_id", "name"], ["server_id", "name"]),
    ("dhcplease", ["scope_id", "ip_address"], ["scope_id", "ip_address"]),
    ("dhcpoption", [], _OPTION_EXPRS),
]

# Bitemporal models for state_operations (Django model name + old unique_together).
STATE_MODELS = [
    ("dhcpsharednetwork", {("server", "name")}),
    ("dhcpscope", {("server", "prefix")}),
    ("dhcppool", {("scope", "start_address", "end_address")}),
    ("dhcpexclusion", {("scope", "start_address", "end_address")}),
    ("dhcpreservation", {("scope", "ip_address")}),
    ("dhcpclientclass", {("server", "name")}),
    ("dhcplease", {("scope", "ip_address")}),
    ("dhcpoption", set()),
]


def apply_bitemporal(apps, schema_editor):
    """Add columns, backfill, drop old uniques, install partial-unique + exclusion."""
    if not schema_editor_is_postgres(schema_editor):
        return

    cursor = schema_editor.connection.cursor()
    # btree_gist is required for the scalar-equality operators in the GiST
    # exclusion constraints. On managed Postgres (RDS/Cloud SQL) CREATE EXTENSION
    # needs an elevated role; fail early with an actionable message rather than
    # letting a bare permission error surface mid-migration (Hamilton M-2).
    try:
        cursor.execute("CREATE EXTENSION IF NOT EXISTS btree_gist;")
    except ProgrammingError as exc:
        raise ImproperlyConfigured(
            "nautobot_dhcp_models migration 0002 needs the PostgreSQL 'btree_gist' "
            "extension, but the migration role lacks privilege to create it. Have a "
            "superuser run `CREATE EXTENSION btree_gist;` in the Nautobot database once, "
            "then re-run migrations."
        ) from exc

    for short, drop_cols, index_exprs in BITEMPORAL_TABLES:
        table = APP_PREFIX + short

        # 1. Add columns (nullable so the backfill can run).
        cursor.execute(
            f"""
            ALTER TABLE {table}
                ADD COLUMN IF NOT EXISTS valid_during    tstzrange,
                ADD COLUMN IF NOT EXISTS recorded_during tstzrange,
                ADD COLUMN IF NOT EXISTS entry_id        uuid;
            """
        )

        # 2. Backfill. Each existing row becomes the current belief for its key.
        cursor.execute(
            f"""
            UPDATE {table}
            SET valid_during    = tstzrange(COALESCE(created, now()), NULL, '[)'),
                recorded_during = tstzrange(COALESCE(created, now()), NULL, '[)'),
                entry_id        = gen_random_uuid()
            WHERE valid_during IS NULL OR recorded_during IS NULL OR entry_id IS NULL;
            """
        )

        # 3. Tighten to NOT NULL.
        cursor.execute(
            f"""
            ALTER TABLE {table}
                ALTER COLUMN valid_during    SET NOT NULL,
                ALTER COLUMN recorded_during SET NOT NULL,
                ALTER COLUMN entry_id        SET NOT NULL;
            """
        )

        # 4. Drop the prior unique constraint on the natural key (if any). Query
        # pg_constraint by column set rather than name (Django names vary).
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

        # 5. Partial unique index -- at most one current belief per natural key.
        # The predicate uses upper_inf(recorded_during) (not "upper(...) IS NULL")
        # so it matches the ORM's `recorded_during__upper_inf=True` filter exactly,
        # letting the planner use this index for the default "current beliefs"
        # manager query instead of a scan (Hamilton M-1; acute on the lease table).
        index_cols = ", ".join(index_exprs)
        cursor.execute(
            f"""
            CREATE UNIQUE INDEX IF NOT EXISTS {short}_current_unique
                ON {table} ({index_cols})
                WHERE upper_inf(recorded_during);
            """
        )

        # 6. GiST exclusion -- no two current-belief rows for the same natural
        # key may overlap in recorded_during. DROP-then-ADD for idempotency.
        # NOTE (Hamilton nit): for *current* rows this is functionally redundant
        # with the partial-unique above -- all current rows share an open
        # [_, +inf) recorded_during so any same-key pair necessarily overlaps.
        # Kept as intentional defense-in-depth (and to match the reference
        # pattern). If lease-write throughput ever bottlenecks, this exclusion
        # (two index maintenances per write) is the first thing to drop.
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

    # H-4b: wire-time lookups (DHCPLease.for_wire_time -> valid_during @> t) are a
    # documented query path on the highest-volume table; without this GiST index
    # they sequentially scan the entire lease belief log. DROP-then-CREATE keeps
    # the migration idempotent on retry.
    cursor.execute("DROP INDEX IF EXISTS dhcplease_valid_during_gist;")
    cursor.execute(f"CREATE INDEX dhcplease_valid_during_gist ON {APP_PREFIX}dhcplease USING gist (valid_during);")


def unapply_bitemporal(apps, schema_editor):
    """Reverse: drop new constraints/indexes/columns, restore the prior unique.

    WARNING -- this reverse is LOSSY BY NECESSITY (Hamilton H-1). Once amends have
    run, each bitemporal table legitimately holds multiple rows per natural key
    (the current belief plus every superseded one). The pre-bitemporal schema's
    plain ``UNIQUE(natural key)`` cannot coexist with those, so before restoring
    it we DELETE every superseded belief row (``not upper_inf(recorded_during)``),
    collapsing the table to current beliefs only. Rolling 0002 back therefore
    DESTROYS the belief history. Back up first if that history matters.
    """
    if not schema_editor_is_postgres(schema_editor):
        return

    cursor = schema_editor.connection.cursor()
    cursor.execute("DROP INDEX IF EXISTS dhcplease_valid_during_gist;")
    for short, drop_cols, _index_exprs in BITEMPORAL_TABLES:
        table = APP_PREFIX + short
        cursor.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {short}_no_belief_overlap;")
        cursor.execute(f"DROP INDEX IF EXISTS {short}_current_unique;")
        if drop_cols:
            # Collapse to current beliefs so the plain UNIQUE can be restored.
            # This is the lossy step described in the docstring.
            cursor.execute(f"DELETE FROM {table} WHERE NOT upper_inf(recorded_during);")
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


def _build_state_operations():
    """Build state_operations -- only on Postgres (where the model declares the fields)."""
    if not BITEMPORAL_ENABLED:
        return []

    import uuid as _uuid

    from django.contrib.postgres.fields import DateTimeRangeField
    from django.db import models as _m

    from nautobot_dhcp_models.bitemporal import _open_belief_window

    # Field kwargs must match the model declarations in bitemporal.py exactly
    # (incl. help_text) so the autodetector sees no drift (Hamilton L-4).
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
    for model_name, _old_unique in STATE_MODELS:
        for fname, fval in field_defs:
            ops.append(migrations.AddField(model_name=model_name, name=fname, field=fval))
        ops.append(migrations.AlterUniqueTogether(name=model_name, unique_together=set()))

    return ops


class Migration(migrations.Migration):
    """Flip on bitemporality across all synced-fact DHCP tables."""

    dependencies = [
        ("nautobot_dhcp_models", "0001_initial"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(apply_bitemporal, reverse_code=unapply_bitemporal),
            ],
            state_operations=_build_state_operations(),
        ),
    ]
