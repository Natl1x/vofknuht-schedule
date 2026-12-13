"""Shared pytest fixtures for API integration tests."""

import pytest

from main import app as flask_app
from models import init_db


@pytest.fixture
def api_client(tmp_path, monkeypatch):
    """Give each test a fresh SQLite database, isolated from instance/schedule.db."""
    monkeypatch.setitem(flask_app.config, "TESTING", True)
    monkeypatch.setitem(flask_app.config, "DATABASE", str(tmp_path / "schedule.db"))
    monkeypatch.setitem(flask_app.config, "SECRET_KEY", "lab07-test-secret")
    with flask_app.app_context():
        init_db()
    with flask_app.test_client() as client:
        yield client
