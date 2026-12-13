"""Final schedule features and regression checks for lab 09."""

import csv
import os
import subprocess
import sys
from datetime import date
from io import StringIO

import pytest

from main import csv_safe, safe_next_path
from models import get_db
from schedule_dates import visible_week_start


@pytest.mark.parametrize(
    ("today", "expected"),
    (
        (date(2026, 12, 11), date(2026, 12, 7)),
        (date(2026, 12, 12), date(2026, 12, 14)),
        (date(2026, 12, 13), date(2026, 12, 14)),
        (date(2026, 12, 14), date(2026, 12, 14)),
    ),
)
def test_visible_week_moves_forward_on_weekends(today, expected):
    assert visible_week_start(today) == expected


@pytest.mark.parametrize("source", ("=1+1", "+SUM(A1:A2)", "-7", "@name", "  =1"))
def test_csv_safe_blocks_spreadsheet_formulas(source):
    assert csv_safe(source).startswith("'")


@pytest.mark.parametrize("target", ("https://example.com", "//example.com", "/%2Fexample.com", "/\\example.com"))
def test_safe_next_path_rejects_external_targets(target):
    assert safe_next_path(target) is None


def test_schedule_search_and_day_filter(api_client):
    search = api_client.get("/schedule?group=1&q=математика")
    tuesday = api_client.get("/schedule?group=1&day=2")

    assert search.status_code == 200
    assert "Математика" in search.get_data(as_text=True)
    assert "Основи програмування" not in search.get_data(as_text=True)
    assert tuesday.get_data(as_text=True).count('<article id="day-') == 1
    assert "Інформатика" in tuesday.get_data(as_text=True)


def test_csv_export_contains_only_published_lessons(api_client):
    with api_client.application.app_context():
        db = get_db()
        db.execute("UPDATE schedule_entries SET is_published = 0 WHERE id = 1")
        db.commit()

    response = api_client.get("/schedule/1/export.csv")
    missing = api_client.get("/schedule/999/export.csv")
    rows = list(csv.reader(StringIO(response.data.decode("utf-8-sig"))))

    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert rows[0][0:3] == ["Дата", "День", "Пара"]
    assert len(rows) == 4  # header and three published lessons
    assert all("Основи програмування" not in row for row in rows)
    assert missing.status_code == 404


def test_calendar_filename_is_ascii_for_wsgi_servers(api_client):
    response = api_client.get("/schedule/1/calendar.ics")
    assert response.status_code == 200
    assert response.headers["Content-Disposition"] == 'attachment; filename="schedule-1.ics"'


def test_admin_copies_lesson_and_changes_group_publication(api_client):
    login = api_client.post(
        "/api/v1/session",
        json={"email": "admin@vofknuht.local", "password": "admin123"},
    )
    assert login.status_code == 200

    copy_page = api_client.get("/admin/schedule?copy=1")
    copied = api_client.post(
        "/admin/schedule?copy=1",
        data={
            "group_id": 1,
            "subject_id": 1,
            "teacher_id": 2,
            "classroom_id": 1,
            "day_of_week": 5,
            "pair_number": 1,
            "lesson_type": "",
            "subgroup": "",
            "is_published": "on",
        },
    )
    hidden = api_client.post(
        "/admin/schedule/publication", data={"group_id": 1, "action": "hide"}
    )
    unpublished = api_client.get("/api/v1/groups/1/lessons")
    published = api_client.post(
        "/admin/schedule/publication", data={"group_id": 1, "action": "publish"}
    )

    assert copy_page.status_code == 200
    assert "Копіювання пари" in copy_page.get_data(as_text=True)
    assert copied.status_code == 302
    assert hidden.status_code == 302
    assert unpublished.json["lessons"] == []
    assert published.status_code == 302
    assert len(api_client.get("/api/v1/groups/1/lessons").json["lessons"]) == 5


def test_login_next_does_not_redirect_to_other_site(api_client):
    response = api_client.post(
        "/login?next=https://example.com",
        data={"email": "admin@vofknuht.local", "password": "admin123"},
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/admin"


def test_feedback_form_rejects_invalid_data(api_client):
    response = api_client.post(
        "/feedback",
        data={"name": "А", "email": "wrong", "message": "x" * 5001},
    )

    assert response.status_code == 200
    assert "Перевірте ім’я" in response.get_data(as_text=True)
    with api_client.application.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM feedback").fetchone()[0] == 0


def test_production_bootstrap_uses_only_configured_admin(tmp_path):
    database = tmp_path / "production.sqlite"
    environment = os.environ.copy()
    environment.update(
        DATABASE_PATH=str(database),
        UPLOAD_FOLDER=str(tmp_path / "uploads"),
        SEED_DEMO_DATA="0",
        SECRET_KEY="test-production-secret-long-enough-for-validation",
        INITIAL_ADMIN_EMAIL="owner@example.org",
        INITIAL_ADMIN_PASSWORD="long-unique-password",
    )
    result = subprocess.run(
        [sys.executable, "-c", "import main\nfrom models import get_db\n"
         "with main.app.app_context():\n"
         "    print([tuple(row) for row in get_db().execute(\"SELECT email, role FROM users\")])"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "('owner@example.org', 'admin')" in result.stdout
    assert "admin@vofknuht.local" not in result.stdout


def test_production_bootstrap_requires_secrets(tmp_path):
    environment = os.environ.copy()
    environment.update(
        DATABASE_PATH=str(tmp_path / "production.sqlite"),
        SEED_DEMO_DATA="0",
        SECRET_KEY="",
        INITIAL_ADMIN_EMAIL="",
        INITIAL_ADMIN_PASSWORD="",
    )
    result = subprocess.run(
        [sys.executable, "-c", "import main"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "Production requires" in result.stderr


def test_html_form_rejects_missing_csrf_token(api_client, monkeypatch):
    monkeypatch.setitem(api_client.application.config, "CSRF_PROTECTION", True)
    page = api_client.get("/login")
    assert page.status_code == 200
    missing = api_client.post(
        "/login", data={"email": "admin@vofknuht.local", "password": "admin123"}
    )
    assert missing.status_code == 400
    with api_client.session_transaction() as user_session:
        token = user_session["csrf_token"]
    accepted = api_client.post(
        "/login",
        data={"email": "admin@vofknuht.local", "password": "admin123", "csrf_token": token},
    )
    assert accepted.status_code == 302
