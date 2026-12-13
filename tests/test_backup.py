"""Check that SQLite backups are consistent and can be restored."""

import sqlite3
from contextlib import closing

from scripts.backup_db import create_backup
from scripts.restore_db import restore_backup


def test_backup_and_restore_preserve_data(tmp_path):
    database = tmp_path / "schedule.db"
    with closing(sqlite3.connect(database)) as connection:
        with connection:
            connection.execute("CREATE TABLE groups (name TEXT)")
            connection.execute("INSERT INTO groups VALUES ('ІПЗ-21')")

    backup = create_backup(database, tmp_path / "backups", keep=2)
    with closing(sqlite3.connect(database)) as connection:
        with connection:
            connection.execute("DELETE FROM groups")
    restore_backup(backup, database)

    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT name FROM groups").fetchone()[0] == "ІПЗ-21"


def test_backup_rejects_missing_database(tmp_path):
    try:
        create_backup(tmp_path / "missing.db", tmp_path / "backups", keep=2)
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("Відсутня база не має створювати порожню копію")


def test_backup_retains_only_requested_number_of_copies(tmp_path):
    database = tmp_path / "schedule.db"
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("CREATE TABLE groups (name TEXT)")
    backup_dir = tmp_path / "backups"

    first = create_backup(database, backup_dir, keep=1)
    second = create_backup(database, backup_dir, keep=1)

    assert first != second
    assert not first.exists()
    assert list(backup_dir.glob("schedule-*.sqlite")) == [second]
