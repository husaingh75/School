"""Safe upgrade of a database whose migration history does not match this version.

Why: a database that was used with another (trial) build of the system can carry migration records that this
version does not know, or that were applied in a different order, e.g.
    InconsistentMigrationHistory: Migration students.0008_backfill_section is applied before its dependency
    core.0009_phase3_backfill
Django then refuses to migrate. `python manage.py migrate` (see core/management/commands/migrate.py) detects this
and repairs the database automatically, SQLite only:

1. a full copy of the database is kept in backups/pre_upgrade/;
2. a clean database is built with the schema of the last version before phase 3 (core 0007, students 0006,
   finance 0005) and every row of every table/column that both databases share is copied over unchanged
   (students, receivables, expenses, cashiers, transfers, advances, users, roles, settings...);
3. the normal phase-3 migrations then run on it (sections, cashboxes, backfills), exactly as for a clean upgrade.

Tables/columns that only the other build had are not copied; the command prints them with their row counts and
the backup keeps them. Nothing is written to the real file until the copy is complete and checked.
"""
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.db import connections
from django.db.migrations.exceptions import InconsistentMigrationHistory
from django.db.migrations.loader import MigrationLoader

OUR_APPS = ("core", "students", "finance", "reports")
# the last migrations of the version before phase 3: the clean base the data is copied into
BASE_TARGETS = {"core": "0007_backfill_terms", "students": "0006_backfill_term1",
                "finance": "0005_backfill_payment_term", "reports": "0002_alter_reportaccess_options"}


# every migration file this version ships; anything else in a migrations folder was left by another build
# (the ZIP was unpacked over an old folder) and would be applied on top of this version
EXPECTED_MIGRATIONS = {
    "core": {"0001_initial", "0002_paymentmethod_is_cash_cashier_expenseitem", "0003_mark_existing_cash_method",
             "0004_accessright_paymentmethod_opening_balance", "0005_grant_new_permissions",
             "0006_terms_bus_appearance", "0007_backfill_terms", "0008_phase3_sections_cashboxes",
<<<<<<< HEAD
             "0009_phase3_backfill", "0010_phase4_required_fields_rollover", "0011_phase5_themes_fonts",
             "0012_login_lockout_receipt_delete",
             "0013_site_icon", "0014_userpreference_dash_layout"},
    "students": {"0001_initial", "0002_student_bus_start_date", "0003_fill_bus_start_date",
                 "0004_alter_student_status", "0005_terms_bus_appearance", "0006_backfill_term1",
                 "0007_phase3_section", "0008_backfill_section", "0009_section_required",
                 "0010_phase4_term_ledgers", "0011_phase5_bus_discount", "0012_student_admission_date"},
=======
             "0009_phase3_backfill", "0010_phase4_required_fields_rollover", "0011_phase5_themes_fonts"},
    "students": {"0001_initial", "0002_student_bus_start_date", "0003_fill_bus_start_date",
                 "0004_alter_student_status", "0005_terms_bus_appearance", "0006_backfill_term1",
                 "0007_phase3_section", "0008_backfill_section", "0009_section_required",
                 "0010_phase4_term_ledgers", "0011_phase5_bus_discount"},
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    "finance": {"0001_initial", "0002_expense_cashier_expense_item_cashiertransfer",
                "0003_alter_receiptbook_collector_advance_expense_advance_and_more", "0004_terms_bus_appearance",
                "0005_backfill_payment_term", "0006_phase3_cashboxes", "0007_phase3_backfill"},
    "reports": {"0001_initial", "0002_alter_reportaccess_options"},
}


class RepairError(Exception):
    pass


def quarantine_stray_migrations(stdout=None):
    """Move migration files that do not belong to this version out of the code (to backups/stray_migrations/).
    Returns the list of moved files."""
    from django.apps import apps
    say = (stdout.write if stdout else print)
    moved = []
    dest_root = Path(settings.BACKUP_DIR) / "stray_migrations" / f"{datetime.now():%Y%m%d_%H%M%S}"
    for app, names in EXPECTED_MIGRATIONS.items():
        folder = Path(apps.get_app_config(app).path) / "migrations"
        if not folder.is_dir():
            continue
        for f in sorted(folder.iterdir()):
            if not f.is_file() or f.suffix not in (".py", ".pyc") or f.stem == "__init__" or f.stem in names:
                continue
            dest = dest_root / app
            dest.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(dest / f.name))
            moved.append(f"{app}/migrations/{f.name}")
            stem = f.stem
            for pyc in (folder / "__pycache__").glob(f"{stem}.*.pyc"):
                pyc.unlink(missing_ok=True)
    if moved:
        say("  files from another build removed from the migrations folders (kept in " + str(dest_root) + "):")
        for m in moved:
            say(f"    - {m}")
    return moved


def _applied(connection):
    with connection.cursor() as c:
        tables = connection.introspection.table_names(c)
        if "django_migrations" not in tables:
            return set()
        c.execute("SELECT app, name FROM django_migrations")
        return set(c.fetchall())


def diagnose(alias="default"):
    """Return a list of human readable problems (empty = the normal migrate can run)."""
    connection = connections[alias]
    applied = _applied(connection)
    if not applied:
        return []
    loader = MigrationLoader(connection, ignore_no_migrations=True)
    problems = []
    unknown = sorted(f"{a}.{n}" for a, n in applied if a in OUR_APPS and (a, n) not in loader.disk_migrations)
    if unknown:
        problems.append("migrations recorded in the database that this version does not have: " + ", ".join(unknown))
    try:
        loader.check_consistent_history(connection)
    except InconsistentMigrationHistory as e:
        problems.append(str(e))
    if problems:
        return problems
    # tables/columns that the pending migrations would create already exist (left by another build)
    from django.db.migrations import operations as ops
    from django.db.migrations.executor import MigrationExecutor
    executor = MigrationExecutor(connection)
    plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
    with connection.cursor() as c:
        tables = set(connection.introspection.table_names(c))
        cols = {}
        for mig, backwards in plan:
            if backwards or mig.app_label not in OUR_APPS:
                continue
            for op in mig.operations:
                if isinstance(op, ops.CreateModel):
                    t = (op.options.get("db_table") or f"{mig.app_label}_{op.name_lower}")
                    if op.options.get("managed", True) and t in tables:
                        problems.append(f"{mig.app_label}.{mig.name}: table {t} already exists")
                elif isinstance(op, ops.AddField) and not getattr(op.field, "many_to_many", False):
                    t = f"{mig.app_label}_{op.model_name_lower}"
                    if t in tables:
                        if t not in cols:
                            cols[t] = {d.name for d in connection.introspection.get_table_description(c, t)}
                        col = op.field.db_column or (f"{op.name}_id" if op.field.is_relation else op.name)
                        if col in cols[t]:
                            problems.append(f"{mig.app_label}.{mig.name}: column {t}.{col} already exists")
    if problems:
        return problems
    # same names, but was the schema really created by *these* migrations? (another build may reuse the names)
    nodes = [(a, n) for a, n in applied if (a, n) in loader.graph.nodes]
    state = loader.project_state(nodes, at_end=True)
    with connection.cursor() as c:
        tables = set(connection.introspection.table_names(c))
        for (app, _m), model in state.models.items():
            if app not in OUR_APPS or not model.options.get("managed", True) or model.options.get("proxy"):
                continue
            table = model.options.get("db_table") or f"{app}_{model.name_lower}"
            if table not in tables:
                problems.append(f"table {table} is missing")
                continue
            cols = {d.name for d in connection.introspection.get_table_description(c, table)}
            for name, field in model.fields.items():
                if getattr(field, "many_to_many", False):
                    continue
                col = field.db_column or (f"{name}_id" if field.is_relation else name)
                if col not in cols:
                    problems.append(f"column {table}.{col} is missing")
    return problems


def _columns(con, schema, table):
    return [(r[1], r[3], r[4], r[5]) for r in con.execute(f'PRAGMA {schema}.table_info("{table}")')]  # name, notnull, default, pk


def _tables(con, schema):
    return [r[0] for r in con.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]


def _build_base(path: Path):
    """Create an empty database at `path` with the pre-phase-3 schema."""
    from django.db.migrations.executor import MigrationExecutor
    alias = "upgrade_base"
    cfg = dict(connections["default"].settings_dict)
    cfg["NAME"] = str(path)
    connections.settings[alias] = cfg
    try:
        conn = connections[alias]
        executor = MigrationExecutor(conn)
        targets = []
        for app in executor.loader.migrated_apps:
            if app in BASE_TARGETS:
                targets.append((app, BASE_TARGETS[app]))
            else:
                targets += [leaf for leaf in executor.loader.graph.leaf_nodes(app)]
        executor.migrate(targets)
        conn.close()
    finally:
        connections.settings.pop(alias, None)
        try:
            del connections[alias]
        except (AttributeError, KeyError):
            pass


def repair(stdout=None, alias="default"):
    """Rebuild the SQLite database as described above. Returns the backup path."""
    say = (stdout.write if stdout else print)
    if not connections[alias].vendor == "sqlite":
        raise RepairError("Automatic repair works with SQLite only. Restore a database from before the trial build, "
                          "then run migrate again.")
    db = Path(connections[alias].settings_dict["NAME"])
    connections.close_all()
    stamp = f"{datetime.now():%Y%m%d_%H%M%S}"
    bdir = Path(settings.BACKUP_DIR) / "pre_upgrade"
    bdir.mkdir(parents=True, exist_ok=True)
    backup = bdir / f"school_before_upgrade_{stamp}.sqlite3"
    src = sqlite3.connect(db)
    dst = sqlite3.connect(backup)
    with dst:
        src.backup(dst)
    src.close(); dst.close()
    say(f"  backup of the current database: {backup}")

    new = db.with_name(f".{db.stem}_upgrade_{stamp}.sqlite3")
    new.unlink(missing_ok=True)
    try:
        _build_base(new)
        con = sqlite3.connect(new, isolation_level=None)
        con.execute("PRAGMA foreign_keys=OFF")
        con.execute("ATTACH DATABASE ? AS old", (str(backup),))
        con.execute("BEGIN")
        old_tables = set(_tables(con, "old"))
        new_tables = _tables(con, "main")
        skipped = []
        for t in new_tables:
            if t == "django_migrations":
                continue
            con.execute(f'DELETE FROM main."{t}"')  # rows created by data migrations on the empty base
            if t not in old_tables:
                continue
            ncols = _columns(con, "main", t)
            ocols = {c[0] for c in _columns(con, "old", t)}
            common = [c[0] for c in ncols if c[0] in ocols]
            missing = [c[0] for c in ncols if c[0] not in ocols and c[1] and c[2] is None and not c[3]]
            if missing:
                raise RepairError(f"table {t} has no column(s) {', '.join(missing)} in the old database")
            cl = ", ".join(f'"{c}"' for c in common)
            con.execute(f'INSERT INTO main."{t}" ({cl}) SELECT {cl} FROM old."{t}"')
            extra = sorted(ocols - {c[0] for c in ncols})
            if extra:
                skipped.append(f"{t}: column(s) {', '.join(extra)}")
        for t in sorted(old_tables - set(new_tables)):
            n = con.execute(f'SELECT COUNT(*) FROM old."{t}"').fetchone()[0]
            skipped.append(f"{t}: table ({n} rows)")
        # keep id counters (ids are never reused)
        if "sqlite_sequence" in {r[0] for r in con.execute("SELECT name FROM old.sqlite_master")}:
            con.execute("DELETE FROM main.sqlite_sequence")
            for t in new_tables:
                if t in old_tables:
                    row = con.execute("SELECT seq FROM old.sqlite_sequence WHERE name=?", (t,)).fetchone()
                    mx = con.execute(f'SELECT MAX(rowid) FROM main."{t}"').fetchone()[0] or 0
                    seq = max(mx, row[0] if row else 0)
                    if seq:
                        con.execute("INSERT INTO main.sqlite_sequence(name, seq) VALUES (?, ?)", (t, seq))
        bad = con.execute("PRAGMA main.foreign_key_check").fetchall()
        if bad:
            raise RepairError(f"{len(bad)} row(s) point to missing records (first: table {bad[0][0]}, row {bad[0][1]})")
        con.execute("COMMIT")
        con.execute("DETACH DATABASE old")
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RepairError("the rebuilt database failed the integrity check")
        con.close()
        shutil.copyfile(new, db)
        for ext in ("-wal", "-shm"):
            Path(str(db) + ext).unlink(missing_ok=True)
    finally:
        new.unlink(missing_ok=True)
        for ext in ("-wal", "-shm", "-journal"):
            Path(str(new) + ext).unlink(missing_ok=True)
    if skipped:
        say("  not copied (only the other build used them; they stay in the backup):")
        for s in skipped:
            say(f"    - {s}")
    return backup
