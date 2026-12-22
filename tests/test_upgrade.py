"""Backward compatibility: a database (and a backup file) from the previous version migrates without changing any balance."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures" / "legacy_v2_sample.sqlite3"
EXPECTED = json.loads((HERE / "fixtures" / "legacy_v2_expected.json").read_text())


def run(args, db, tmp, project=None):
    project = Path(project or HERE.parent)
    env = dict(os.environ, SQLITE_PATH=str(db), BACKUP_DIR=str(Path(tmp) / "backups"), DJANGO_SETTINGS_MODULE="config.settings")
    out = subprocess.run([sys.executable, str(project / "tests" / "tools.py")] + args, cwd=project, env=env,
                         capture_output=True, text=True, timeout=300)
    if out.returncode:
        raise AssertionError(out.stderr[-3000:])
    return json.loads(out.stdout.strip().splitlines()[-1])


class UpgradeTests(SimpleTestCase):
    def check(self, got):
        for key in ("cashiers", "accounts", "custody", "kpis", "students", "ledger_closing"):
            self.assertEqual(got[key], EXPECTED[key], key)
        self.assertEqual(got["students_without_section"], 0)
        # cash tills + bank/wallet boxes + the main safe; their total = the old cashier + account balances
        old_total = sum(float(v) for v in EXPECTED["cashiers"].values()) + sum(float(v) for v in EXPECTED["accounts"].values())
        self.assertAlmostEqual(float(got["cashbox_total"]), old_total, places=2)
        self.assertIn("safe", got["sections"])

    def test_migrate_old_database_keeps_every_balance(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "old.sqlite3"
            shutil.copyfile(FIXTURE, db)
            self.check(run(["migrate"], db, tmp))

    def test_restore_old_backup_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "fresh.sqlite3"
            self.check(run(["restore", str(FIXTURE)], db, tmp))


def _foreign_build(db, consistent_names=False):
    """Simulate a database used with another trial build: extra table/column, and migration records that this
    version either orders differently (the real user error) or shares by name without the same schema."""
    import sqlite3
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE core_learningsection (id integer primary key autoincrement, name varchar(50))")
    con.execute("INSERT INTO core_learningsection(name) VALUES ('Arabic')")
    con.execute("ALTER TABLE students_student ADD COLUMN section_id bigint NULL")
    if consistent_names:
        rows = [("core", "0008_phase3_sections_cashboxes"), ("students", "0007_phase3_section"),
                ("finance", "0006_phase3_cashboxes"), ("core", "0009_phase3_backfill"),
                ("finance", "0007_phase3_backfill"), ("students", "0008_backfill_section"),
                ("students", "0009_section_required")]
    else:
        rows = [("students", "0007_phase3_section"), ("students", "0008_backfill_section"),
                ("finance", "0006_cashbox_trial")]
    con.executemany("INSERT INTO django_migrations(app, name, applied) VALUES (?, ?, datetime('now'))", rows)
    con.commit()
    con.close()


class ForeignHistoryUpgradeTests(UpgradeTests):
    """`migrate` repairs a database whose history came from another build, keeping every balance."""

    def test_migrate_old_database_keeps_every_balance(self):
        for consistent in (False, True):
            with self.subTest(consistent_names=consistent), tempfile.TemporaryDirectory() as tmp:
                db = Path(tmp) / "old.sqlite3"
                shutil.copyfile(FIXTURE, db)
                _foreign_build(db, consistent)
                self.check(run(["migrate"], db, tmp))
                self.assertTrue(list((Path(tmp) / "backups" / "pre_upgrade").glob("*.sqlite3")))
                # second run: nothing left to repair
                self.check(run(["migrate"], db, tmp))

    def test_restore_old_backup_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad_backup.sqlite3"
            shutil.copyfile(FIXTURE, bad)
            _foreign_build(bad)
            self.check(run(["restore", str(bad)], Path(tmp) / "fresh.sqlite3", tmp))


STRAY = """from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0007_backfill_terms")]
    operations = [
        migrations.CreateModel(name="LearningSection", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
            ("name", models.CharField(max_length=50))]),
    ]
"""


class LeftoverBuildUpgradeTests(SimpleTestCase):
    """The ZIP unpacked over a folder of another trial build: its migration files are still in the code and its
    tables are in the database without matching records (the user's real case:
    "Applying core.0008_learning_sections... table core_useraccess already exists")."""

    def make(self, tmp, record_stray):
        import sqlite3
        project = Path(tmp) / "proj"
        shutil.copytree(HERE.parent, project, ignore=shutil.ignore_patterns("__pycache__", "data", "backups", "*.zip"))
        (project / "data").mkdir()
        (project / "core" / "migrations" / "0008_learning_sections.py").write_text(STRAY)
        (project / "students" / "migrations" / "0007_section_trial.py").write_text(
            STRAY.replace('"core", "0007_backfill_terms"', '"students", "0006_backfill_term1"').replace("LearningSection", "Trial"))
        db = Path(tmp) / "real.sqlite3"
        shutil.copyfile(FIXTURE, db)
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE core_useraccess (id integer primary key autoincrement, user_id integer, x text)")
        con.execute("INSERT INTO core_useraccess(user_id, x) VALUES (1, 'trial')")
        con.execute("CREATE TABLE core_section (id integer primary key autoincrement, name varchar(20))")
        con.execute("ALTER TABLE finance_payment ADD COLUMN cashbox_id bigint NULL")
        if record_stray:
            con.execute("INSERT INTO django_migrations(app, name, applied) VALUES ('students', '0007_section_trial', datetime('now'))")
            con.execute("CREATE TABLE students_trial (id integer primary key autoincrement, name varchar(50))")
        con.commit()
        con.close()
        return project, db

    def test_leftover_files_and_tables(self):
        for record_stray in (False, True):
            with self.subTest(record_stray=record_stray), tempfile.TemporaryDirectory() as tmp:
                project, db = self.make(tmp, record_stray)
                UpgradeTests.check(self, run(["migrate"], db, tmp, project))
                self.assertFalse((project / "core" / "migrations" / "0008_learning_sections.py").exists())
                self.assertTrue(list((Path(tmp) / "backups" / "stray_migrations").rglob("0008_learning_sections.py")))
                UpgradeTests.check(self, run(["migrate"], db, tmp, project))


class ManifestTests(SimpleTestCase):
    def test_every_shipped_migration_is_listed(self):
        """migrate moves unlisted migration files away: a new migration must be added to EXPECTED_MIGRATIONS."""
        from core.upgrade_repair import EXPECTED_MIGRATIONS
        for app, names in EXPECTED_MIGRATIONS.items():
            on_disk = {f.stem for f in (HERE.parent / app / "migrations").glob("*.py") if f.stem != "__init__"}
            self.assertEqual(on_disk, names, app)
