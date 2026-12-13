"""Restore a checked SQLite backup while the web service is stopped."""

import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path


def restore_backup(backup: Path, database: Path) -> None:
    if not backup.is_file():
        raise FileNotFoundError(f"Копію не знайдено: {backup}")
    database.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=database.parent, suffix=".sqlite", delete=False) as file:
        temporary = Path(file.name)

    try:
        with closing(sqlite3.connect(backup.resolve().as_uri() + "?mode=ro", uri=True)) as source:
            if source.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("Резервна копія пошкоджена")
            with closing(sqlite3.connect(temporary)) as target:
                source.backup(target)
        temporary.replace(database)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Використання: python scripts/restore_db.py /backups/schedule-*.sqlite")
    restore_backup(Path(sys.argv[1]), Path(os.environ.get("DATABASE_PATH", "instance/schedule.db")))
    print(f"Базу відновлено з {sys.argv[1]}")
