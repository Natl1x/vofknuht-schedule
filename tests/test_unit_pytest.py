"""Pure schedule formatting and legacy subject parsing checks (lab 07)."""

import pytest

from lesson_fields import split_subject_name
from main import ical_escape


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("Математика", ("Математика", "", "")),
        ("  Основи   програмування  ", ("Основи програмування", "", "")),
        ("Інформатика (лр 2)", ("Інформатика", "lab", "2")),
        ("Фізика (Пр. ІІ)", ("Фізика", "practice", "2")),
        ("Історія (л)", ("Історія", "lecture", "")),
        ("Математика (частина 2)", ("Математика (частина 2)", "", "")),
        ("Фізика (лр 0)", ("Фізика (лр 0)", "", "")),
    ],
)
def test_split_subject_name(source, expected):
    # Arrange: source and expected are supplied by the parameter table.
    actual = split_subject_name(source)  # Act
    assert actual == expected  # Assert


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("", ""),
        ("Аудиторія 203", "Аудиторія 203"),
        ("А;Б,В\\Г\nД", r"А\;Б\,В\\Г\nД"),
    ],
)
def test_ical_escape(source, expected):
    # Arrange: source and expected are supplied by the parameter table.
    actual = ical_escape(source)  # Act
    assert actual == expected  # Assert
