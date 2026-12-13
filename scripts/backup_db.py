"""Create a consistent SQLite backup and retain the newest BACKUP_KEEP copies."""

import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path


def create_backup(database: Path, backup_dir: Path, keep: int) -> Path:
    if keep < 1:
        raise ValueError("BACKUP_KEEP має бути не менше 1")
    if not database.is_file():
        raise FileNotFoundError(f"Базу даних не знайдено: {database}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    target = backup_dir / f"schedule-{stamp}.sqlite"
    try:
        with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(target)) as copy:
                source.backup(copy)
                if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise sqlite3.DatabaseError("Резервна копія пошкоджена")
    except Exception:
        target.unlink(missing_ok=True)
        raise

    for old in sorted(backup_dir.glob("schedule-*.sqlite"))[:-keep]:
        old.unlink()
    return target


if __name__ == "__main__":
    database_path = Path(os.environ.get("DATABASE_PATH", "instance/schedule.db"))
    backups_path = Path(os.environ.get("BACKUP_DIR", "instance/backups"))
    retained = int(os.environ.get("BACKUP_KEEP", "7"))
    print(f"Створено копію: {create_backup(database_path, backups_path, retained)}")
