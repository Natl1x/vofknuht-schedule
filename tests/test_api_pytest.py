"""API integration checks against a separate SQLite database (lab 07)."""


def test_groups_and_published_schedule(api_client):
    # Arrange: the fixture seeds one group and four published lessons.
    groups = api_client.get("/api/v1/groups")  # Act
    lessons = api_client.get("/api/v2/groups/1/lessons")

    assert groups.status_code == 200  # Assert
    assert groups.json["groups"][0]["name"] == "ІПЗ-21"
    assert lessons.status_code == 200
    assert len(lessons.json["lessons"]) == 4
    assert "date" in lessons.json["lessons"][0]


def test_unknown_group_returns_json_404(api_client):
    # Arrange: group 999 is absent from the fresh fixture database.
    response = api_client.get("/api/v1/groups/999/lessons")  # Act

    assert response.status_code == 404  # Assert
    assert response.json["error"]["status"] == 404


def test_feedback_creation_and_invalid_payload(api_client):
    # Arrange: prepare one valid and one invalid feedback payload.
    valid = {"name": "Марія", "email": "m@example.com", "message": "Уточніть пару"}
    created = api_client.post("/api/v2/feedback", json=valid)  # Act
    rejected = api_client.post(
        "/api/v2/feedback", json={**valid, "message": " "}
    )
    listed = api_client.get("/api/v2/feedback")

    assert created.status_code == 201  # Assert
    assert rejected.status_code == 400
    assert rejected.json["error"]["status"] == 400
    assert len(listed.json["feedback"]) == 1
    assert listed.json["feedback"][0]["message"] == valid["message"]
    assert "email" not in listed.json["feedback"][0]


def test_lesson_creation_requires_admin(api_client):
    # Arrange: an anonymous client attempts a protected write.
    response = api_client.post("/api/v1/lessons", json={})  # Act

    assert response.status_code == 401  # Assert
    assert response.json["error"]["status"] == 401


def test_health_checks_the_database(api_client):
    # Arrange: the fixture has initialized the temporary database.
    response = api_client.get("/health")  # Act

    assert response.status_code == 200  # Assert
    assert response.json == {"status": "healthy", "database": "connected"}


def test_health_reports_unavailable_database(api_client, tmp_path, monkeypatch):
    # Arrange: point the app at a database path whose parent does not exist.
    with api_client.session_transaction() as session:
        session["user_id"] = 1
    monkeypatch.setitem(
        api_client.application.config,
        "DATABASE",
        str(tmp_path / "missing" / "schedule.db"),
    )
    response = api_client.get("/health")  # Act

    assert response.status_code == 503  # Assert
    assert response.json["status"] == "unhealthy"
