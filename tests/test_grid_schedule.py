"""Dated schedule-table behavior and migration of existing lessons."""

from models import get_db, init_db


def admin_session(client):
    response = client.post(
        "/api/v1/session",
        json={"email": "admin@vofknuht.local", "password": "admin123"},
    )
    assert response.status_code == 200


def grid_data(**extra):
    return {
        "group_id": "1",
        "starts_on": "2027-01-04",
        "ends_on": "2027-01-15",
        "cell_1_1_subject_id": "2",
        "cell_1_1_teacher_id": "3",
        "cell_1_1_classroom_id": "2",
        "cell_1_1_lesson_type": "lab",
        "cell_1_1_subgroup": "",
        "cell_1_1_is_published": "on",
        **extra,
    }


def test_grid_overrides_only_filled_slots_and_respects_dates(api_client):
    admin_session(api_client)
    page = api_client.get("/admin/schedule/grid")
    created = api_client.post("/admin/schedule/grid", data=grid_data())
    selected = api_client.get("/api/v2/groups/1/lessons?week=2027-01-04").json["lessons"]
    later = api_client.get("/api/v2/groups/1/lessons?week=2027-01-18").json["lessons"]
    public_page = api_client.get("/schedule?group=1&week=2027-01-04").get_data(as_text=True)
    csv_file = api_client.get("/schedule/1/export.csv?week=2027-01-04")
    calendar = api_client.get("/schedule/1/calendar.ics?week=2027-01-04")

    assert page.status_code == 200
    assert "Розклад у таблиці" in page.get_data(as_text=True)
    assert created.status_code == 302
    assert len(selected) == len(later) == 4
    assert selected[0]["subject"] == "Математика"
    assert selected[0]["date"] == "2027-01-04"
    assert later[0]["subject"] == "Основи програмування"
    assert "Основи програмування" not in public_page
    assert "Математика" in csv_file.get_data(as_text=True)
    assert "RRULE" not in calendar.get_data(as_text=True)
    assert "DTSTART;TZID=Europe/Kyiv:20270104" in calendar.get_data(as_text=True)


def test_editing_grid_preserves_comments_and_clearing_cell_restores_base(api_client):
    admin_session(api_client)
    two_cells = grid_data(
        cell_2_1_subject_id="1",
        cell_2_1_teacher_id="2",
        cell_2_1_classroom_id="1",
        cell_2_1_lesson_type="",
        cell_2_1_subgroup="",
        cell_2_1_is_published="on",
    )
    assert api_client.post("/admin/schedule/grid", data=two_cells).status_code == 302
    with api_client.application.app_context():
        db = get_db()
        override = db.execute(
            "SELECT id FROM schedule_entries WHERE period_id = 1 AND day_of_week = 2"
        ).fetchone()["id"]
        db.execute(
            "INSERT INTO lesson_comments (schedule_entry_id, teacher_id, body) VALUES (?, 2, 'Взяти зошит')",
            (override,),
        )
        db.commit()

    edited = api_client.post(
        "/admin/schedule/grid?period=1",
        data={key: value for key, value in two_cells.items() if not key.startswith("cell_1_1_")},
    )
    lessons = api_client.get("/api/v2/groups/1/lessons?week=2027-01-04").json["lessons"]

    assert edited.status_code == 302
    assert lessons[0]["subject"] == "Основи програмування"
    assert any(row["id"] == override and row["comment"] == "Взяти зошит" for row in lessons)


def test_grid_rejects_resource_and_period_overlap(api_client):
    admin_session(api_client)
    with api_client.application.app_context():
        db = get_db()
        db.execute("INSERT INTO groups (name, course) VALUES ('ІПЗ-22', 2)")
        db.execute(
            """INSERT INTO schedule_entries
               (group_id, subject_id, teacher_id, classroom_id, day_of_week,
                pair_number, starts_at, ends_at)
               VALUES (2, 1, 3, 2, 1, 1, '08:00', '09:20')"""
        )
        db.commit()

    conflict = api_client.post("/admin/schedule/grid", data=grid_data())
    assert conflict.status_code == 200
    assert "зайняті в групі ІПЗ-22" in conflict.get_data(as_text=True)
    with api_client.application.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM schedule_periods").fetchone()[0] == 0

    safe = grid_data(cell_1_1_teacher_id="2", cell_1_1_classroom_id="1")
    assert api_client.post("/admin/schedule/grid", data=safe).status_code == 302
    overlap = api_client.post(
        "/admin/schedule/grid",
        data={**safe, "starts_on": "2027-01-11", "ends_on": "2027-01-22"},
    )
    assert overlap.status_code == 200
    assert "перетином дат" in overlap.get_data(as_text=True)


def test_midweek_boundaries_and_hidden_override(api_client):
    admin_session(api_client)
    data = grid_data(starts_on="2027-01-06", ends_on="2027-01-12")
    data.pop("cell_1_1_is_published")
    assert api_client.post("/admin/schedule/grid", data=data).status_code == 302

    first_week = api_client.get("/api/v2/groups/1/lessons?week=2027-01-04").json["lessons"]
    second_week = api_client.get("/api/v2/groups/1/lessons?week=2027-01-11").json["lessons"]
    assert len(first_week) == 4
    assert first_week[0]["subject"] == "Основи програмування"
    assert len(second_week) == 3
    assert all(not (row["day_of_week"] == 1 and row["pair_number"] == 1) for row in second_week)


def test_period_entries_are_managed_only_through_grid(api_client):
    admin_session(api_client)
    assert api_client.post("/admin/schedule/grid", data=grid_data()).status_code == 302
    with api_client.application.app_context():
        entry_id = get_db().execute(
            "SELECT id FROM schedule_entries WHERE period_id = 1"
        ).fetchone()["id"]
    assert api_client.patch(
        f"/api/v2/lessons/{entry_id}", json={"subject_id": 1}
    ).status_code == 409
    assert api_client.delete(f"/api/v2/lessons/{entry_id}").status_code == 409
    assert api_client.post(
        "/admin/schedule/grid", data=grid_data(cell_1_1_subject_id="bad")
    ).status_code == 200


def test_parallel_subgroup_lessons_in_base_and_dated_grid(api_client):
    admin_session(api_client)
    base = {
        "group_id": 1, "day_of_week": 5, "pair_number": 4,
        "subject_id": 1, "teacher_id": 2, "classroom_id": 1,
        "lesson_type": "", "subgroup": "1", "is_published": True,
    }
    assert api_client.post("/api/v2/lessons", json=base).status_code == 201
    assert api_client.post("/api/v2/lessons", json={
        **base, "subject_id": 2, "teacher_id": 3, "classroom_id": 2, "subgroup": "2"
    }).status_code == 201
    assert api_client.post("/api/v2/lessons", json={
        **base, "teacher_id": 3, "classroom_id": 2, "subgroup": ""
    }).status_code == 409

    data = {
        "group_id": "1", "starts_on": "2027-01-04", "ends_on": "2027-01-15",
        "cell_1_1_sub1_subject_id": "2", "cell_1_1_sub1_teacher_id": "2",
        "cell_1_1_sub1_classroom_id": "1", "cell_1_1_sub1_is_published": "on",
        "cell_1_1_sub2_subject_id": "1", "cell_1_1_sub2_teacher_id": "3",
        "cell_1_1_sub2_classroom_id": "2", "cell_1_1_sub2_is_published": "on",
    }
    assert api_client.post("/admin/schedule/grid", data=data).status_code == 302
    lessons = api_client.get("/api/v2/groups/1/lessons?week=2027-01-04").json["lessons"]
    parallel = [row for row in lessons if row["day_of_week"] == 1 and row["pair_number"] == 1]
    assert [(row["subgroup"], row["subject"]) for row in parallel] == [
        ("1", "Математика"), ("2", "Основи програмування")
    ]
    assert len([row for row in lessons if row["day_of_week"] == 5 and row["pair_number"] == 4]) == 2
    assert api_client.post("/admin/schedule/grid", data={
        **data, "starts_on": "2027-02-01", "ends_on": "2027-02-12",
        "cell_1_1_sub2_teacher_id": "2",
    }).status_code == 200


def test_period_migration_keeps_lesson_id_and_comment(api_client):
    with api_client.application.app_context():
        db = get_db()
        db.commit()
        db.execute("PRAGMA foreign_keys = OFF")
        db.executescript("""
            DROP TABLE schedule_entries;
            CREATE TABLE schedule_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL REFERENCES groups(id),
                subject_id INTEGER NOT NULL REFERENCES subjects(id),
                teacher_id INTEGER NOT NULL REFERENCES users(id),
                classroom_id INTEGER NOT NULL REFERENCES classrooms(id),
                day_of_week INTEGER NOT NULL,
                pair_number INTEGER NOT NULL,
                starts_at TEXT NOT NULL,
                ends_at TEXT NOT NULL,
                lesson_type TEXT NOT NULL DEFAULT '',
                subgroup TEXT NOT NULL DEFAULT '',
                is_published INTEGER NOT NULL DEFAULT 1,
                UNIQUE(group_id, day_of_week, pair_number)
            );
            INSERT INTO schedule_entries
              (id, group_id, subject_id, teacher_id, classroom_id,
               day_of_week, pair_number, starts_at, ends_at)
            VALUES (51, 1, 1, 2, 1, 1, 1, '08:00', '09:20');
            INSERT INTO lesson_comments (schedule_entry_id, teacher_id, body)
            VALUES (51, 2, 'Зберегти коментар');
        """)
        db.execute("PRAGMA foreign_keys = ON")
        init_db()
        lesson = db.execute("SELECT id, period_id FROM schedule_entries WHERE id = 51").fetchone()
        comment = db.execute("SELECT body FROM lesson_comments WHERE schedule_entry_id = 51").fetchone()
        assert tuple(lesson) == (51, None)
        assert comment["body"] == "Зберегти коментар"
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None


def test_older_subgroup_survives_period_edit(api_client):
    admin_session(api_client)
    data = grid_data(cell_1_1_subgroup="3")
    assert api_client.post("/admin/schedule/grid", data=data).status_code == 302
    page = api_client.get("/admin/schedule/grid?period=1").get_data(as_text=True)
    assert 'name="cell_1_1_sub3_subject_id"' in page
    fields = {key.replace("cell_1_1_", "cell_1_1_sub3_"): value for key, value in data.items()}
    assert api_client.post("/admin/schedule/grid?period=1", data=fields).status_code == 302
    assert api_client.get("/api/v2/groups/1/lessons?week=2027-01-04").json["lessons"][0]["subgroup"] == "3"
