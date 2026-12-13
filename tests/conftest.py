"""Shared pytest fixtures for API integration tests."""

import atexit
import os
import tempfile

import pytest

# main initializes its database while being imported. Redirect that first
# initialization as well as all per-test requests away from the working DB.
_import_db_dir = tempfile.TemporaryDirectory(prefix="schedule-pytest-import-")
atexit.register(_import_db_dir.cleanup)
os.environ["DATABASE_PATH"] = os.path.join(_import_db_dir.name, "import.db")

from main import app as flask_app
from models import init_db


@pytest.fixture
def api_client(tmp_path, monkeypatch):
    """Give each test a fresh SQLite database, isolated from instance/schedule.db."""
    monkeypatch.setitem(flask_app.config, "TESTING", True)
    monkeypatch.setitem(flask_app.config, "DATABASE", str(tmp_path / "schedule.db"))
    monkeypatch.setitem(flask_app.config, "SECRET_KEY", "lab07-test-secret")
    monkeypatch.setitem(flask_app.config, "CSRF_PROTECTION", False)
    with flask_app.app_context():
        init_db()
    with flask_app.test_client() as client:
        yield client
