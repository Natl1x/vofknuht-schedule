# Інструкція розробника

## Локальне середовище

Потрібен Python 3.13+, `uv` і, для OCR, Tesseract із мовою `ukr`.

```bash
git clone https://github.com/Natl1x/vofknuht-schedule.git
cd vofknuht-schedule
uv sync --dev
uv run python main.py
```

Сервер доступний на `http://127.0.0.1:5000`; перший запуск створить `instance/schedule.db` з демонстраційними даними. Під час розробки змінну `DATABASE_PATH` можна встановити на окремий файл, щоб не змінювати робочу БД. Для production налаштування використовуйте [інструкцію розгортання](DEPLOYMENT.md).

## Організація коду

Маршрути HTML і авторизація — `main.py`, JSON API — `api.py`, дати навчального тижня — `schedule_dates.py`, накладання пар і перевірка зайнятості — `schedule_service.py`, SQLite та міграція — `models.py`, схема — `schema.sql`. Серверні шаблони — `templates/`, клієнтські стилі й скрипти — `static/`. Нові поля БД додавайте як до `schema.sql`, так і до міграції `init_db()` для вже створеної бази. Перед зміною обов'язково зробіть резервну копію.

## Тести та API

```bash
uv run pytest -q
uv run pytest -q --cov=api --cov=lesson_fields --cov=main --cov=models --cov=schedule_dates --cov-report=term
```

Тести використовують окремі тимчасові SQLite-бази. `docs/openapi.json` описує JSON API, `docs/postman_collection.json` містить готові запити. Приклад:

```bash
curl http://127.0.0.1:5000/api/v2/groups
curl http://127.0.0.1:5000/api/v2/groups/1/lessons
curl 'http://127.0.0.1:5000/api/v2/groups/1/lessons?week=2027-01-04'
```

Для браузерних POST-форм потрібен прихований `csrf_token`, який надає контекст шаблону. JSON API має власну перевірку даних і ролей. Додаючи публічний експорт, обмежуйте його опублікованими парами. У CSV будь-який текст із БД пропускайте через `csv_safe()`.

`POST /admin/schedule/grid` зберігає таблицю в транзакції. Таблиця без предмета в клітинці залишає базовий запис; заповнена клітинка створює запис з `period_id`. Міграція старої БД перебудовує `schedule_entries`, зберігаючи ідентифікатори пар і зв'язки коментарів. Перед розгортанням перевірте міграцію на копії робочої БД.

## Перевірка перед комітом

Запустіть тести, перевірте `git diff --check`, відкрийте сторінки на широкому й вузькому екранах та перегляньте `CHANGELOG.md`. Не комітьте `.env`, `instance/*.db` або завантажені фото.
