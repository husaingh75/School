"""Database backup / restore.
SQLite: consistent online copy via the sqlite3 backup API (safe while the app runs).
Other engines: use pg_dump / mysqldump (see README) - the UI shows a hint instead."""
import shutil, sqlite3, tempfile
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.db import connections

REQUIRED_TABLES = {"core_schoolsettings", "students_student", "finance_payment"}


def is_sqlite():
    return settings.DATABASES["default"]["ENGINE"].endswith("sqlite3")


def db_path() -> Path:
    return Path(settings.DATABASES["default"]["NAME"])


def make_backup(dest_dir: Path | None = None) -> Path:
    dest_dir = Path(dest_dir or settings.BACKUP_DIR)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"school_backup_{datetime.now():%Y%m%d_%H%M%S}.sqlite3"
    src = sqlite3.connect(db_path())
    dst = sqlite3.connect(dest)
    with dst:
        src.backup(dst)
    src.close(); dst.close()
    return dest


def validate_backup(path: Path):
    """Raise ValueError if the file is not a healthy backup of this application."""
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        ok = con.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        con.close()
    except sqlite3.DatabaseError as e:
        raise ValueError(f"Not a valid SQLite database: {e}")
    if ok != "ok":
        raise ValueError("Backup file failed the integrity check.")
    if not REQUIRED_TABLES <= tables:
        raise ValueError("This file is not a backup of this system.")


def restore_backup(uploaded_file) -> Path:
    """Validate upload, keep a safety copy of the current DB, then swap the file."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".sqlite3") as tmp:
        for chunk in uploaded_file.chunks():
            tmp.write(chunk)
    tmp_path = Path(tmp.name)
    try:
        validate_backup(tmp_path)
        safety = make_backup(Path(settings.BACKUP_DIR) / "pre_restore")
        connections.close_all()
        shutil.copyfile(tmp_path, db_path())
        for ext in ("-wal", "-shm"):
            Path(str(db_path()) + ext).unlink(missing_ok=True)
        # a backup taken before an upgrade lacks newer tables/columns (terms, bus number...): bring it up to date
        from django.core.management import call_command
        call_command("migrate", verbosity=0, interactive=False)
        from . import appearance
        appearance.invalidate()
        return safety
    finally:
        tmp_path.unlink(missing_ok=True)


def auto_backup(keep=14):
    """One automatic copy per day in backups/auto, keeping the newest `keep` files."""
    from datetime import date
    dest = Path(settings.BACKUP_DIR) / "auto"
    if list(dest.glob(f"school_backup_{date.today():%Y%m%d}_*.sqlite3")):
        return None
    path = make_backup(dest)
    for old in sorted(dest.glob("school_backup_*.sqlite3"), reverse=True)[max(keep, 1):]:
        old.unlink(missing_ok=True)
    return path
