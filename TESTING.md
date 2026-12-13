# Тестування — лабораторна робота №7

## Запуск

Із кореня репозиторію:

```bash
uv sync --dev
uv run pytest -v
uv run pytest -q --cov=api --cov=lesson_fields --cov=main --cov=models --cov-report=term
```

Після активації `.venv` достатньо команди `pytest`. Налаштування пошуку тестів
містяться в `pytest.ini`. Pytest запускає як нові сценарії, так і наявні тести
`unittest` у директорії `tests/`.

## Модульні тести

Тести в `tests/test_unit_pytest.py` викликають функції без бази даних і HTTP.
Кожен параметр таблиці є окремим тестом; сценарії оформлено за схемою
Arrange → Act → Assert.

| Функція | Сценарії | Очікуваний результат |
| --- | --- | --- |
| `split_subject_name` | Звичайна назва й зайві пробіли | Назва зберігається, пробіли нормалізуються |
| `split_subject_name` | Лабораторна, практична і лекція | Виділяються тип заняття та підгрупа |
| `split_subject_name` | Невідомий суфікс і підгрупа `0` | Початкова назва не обрізається |
| `ical_escape` | Порожній і звичайний рядки | Значення лишаються коректними |
| `ical_escape` | `;`, `,`, `\\` і новий рядок | Службові символи екрануються для iCalendar |

Разом: **10 параметризованих модульних сценаріїв**.

## Інтеграційні тести API

Fixture `api_client` у `tests/conftest.py` створює для кожного тесту нову БД
SQLite в `tmp_path`, викликає `init_db()` і надає тестовий клієнт Flask.
Шлях до тимчасової БД задається також до імпорту `main.py`, який ініціалізує
базу відразу. Робоча `instance/schedule.db` не використовується цими тестами.

| Тест | Запит | Очікування |
| --- | --- | --- |
| `test_groups_and_published_schedule` | `GET /api/v1/groups`, `GET /api/v2/groups/1/lessons` | `200`, тестова група й чотири пари з датами |
| `test_unknown_group_returns_json_404` | `GET /api/v1/groups/999/lessons` | `404` і JSON-помилка |
| `test_feedback_creation_and_invalid_payload` | `POST /api/v2/feedback`, `GET /api/v2/feedback` | `201` для коректного відгуку, `400` для порожнього повідомлення, у списку лише один запис без email |
| `test_lesson_creation_requires_admin` | `POST /api/v1/lessons` без входу | `401` і JSON-помилка |
| `test_health_checks_the_database` | `GET /health` зі справною БД | `200` і стан `healthy` |
| `test_health_reports_unavailable_database` | `GET /health` без доступної БД | `503` і стан `unhealthy` |

У `tests/test_backup.py` є ще три інтеграційні сценарії: копіювання та
відновлення SQLite зі збереженням запису, відмова створювати копію неіснуючої
бази й ротація старих копій. Вони використовують лише тимчасові файли.

Наявні тести `unittest` додатково перевіряють ролі, CRUD, конфлікти розкладу,
коментарі викладачів і міграцію старих даних.

## Результат

Команда `uv run pytest -q --cov=api --cov=lesson_fields --cov=main --cov=models --cov-report=term`
завершилася результатом **31 passed**, загальне покриття чотирьох модулів —
**84%** (`api.py` — 84%, `lesson_fields.py` — 100%, `main.py` — 79%,
`models.py` — 97%). Покриття показує виконані рядки, а не доводить відсутність
помилок.

![Фактичний вивід pytest і звіт покриття](lab-reports/screenshots/lab07-pytest-coverage.png)
