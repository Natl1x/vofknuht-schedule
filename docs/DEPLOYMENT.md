# Розгортання

## PythonAnywhere — поточне публічне розгортання

Сайт працює за адресою [https://natl1x.pythonanywhere.com/](https://natl1x.pythonanywhere.com/). Використано Python 3.13, Flask/WSGI, HTTPS і SQLite. Налаштування вебзастосунку в акаунті `natl1x`:

| Параметр | Значення |
| --- | --- |
| Source directory | `/home/natl1x/vofknuht-schedule` |
| WSGI-файл | `/var/www/natl1x_pythonanywhere_com_wsgi.py` |
| Static mapping | `/static/` → `/home/natl1x/vofknuht-schedule/static/` |
| Виробнича БД | `/home/natl1x/vofknuht-schedule/instance/schedule-live.db` |
| Секретні налаштування | `instance/config.json` на PythonAnywhere; файл не додається до Git |

WSGI-файл читає JSON-конфігурацію перед імпортом `main:app`. У ній задано секретний ключ, початкові облікові дані, `SEED_DEMO_DATA=0`, `SESSION_COOKIE_SECURE=1`, шлях до БД й часовий пояс `Europe/Kyiv`. Старі локальні паролі на сервер не перенесено. На сервері використовується Flask, доступний у системному Python 3.13 PythonAnywhere; окремий virtualenv наразі не налаштований.

Після зміни коду завантажте змінені файли до source directory через Files або Bash-консоль PythonAnywhere та натисніть **Reload** на вкладці Web. Локальний Git-репозиторій не синхронізується із сервером автоматично. Після оновлення перевірте `/health`, сторінку групи, `/schedule/1/export.csv`, `/schedule/1/calendar.ics` і вхід адміністратора.

Перед змінами БД зробіть узгоджену копію в Bash-консолі PythonAnywhere:

```bash
cd /home/natl1x/vofknuht-schedule
DATABASE_PATH=/home/natl1x/vofknuht-schedule/instance/schedule-live.db \
BACKUP_DIR=/home/natl1x/vofknuht-schedule/instance/backups \
python3.13 scripts/backup_db.py
```

Початкова копія вже збережена в `instance/backups/schedule-initial.sqlite`. Просте копіювання відкритого SQLite-файлу може бути неузгодженим. PythonAnywhere показує для цього безкоштовного вебзастосунку дату продовження **13.01.2027**; перевіряйте її на вкладці Web і вчасно продовжуйте роботу сайту. Українську модель Tesseract завантажено, але OCR на публічному сервері окремо не перевірявся.

## Docker Compose на власному сервері

Для альтернативного розгортання потрібен сервер з Docker Engine і Docker Compose, постійним сховищем та доступом до HTTP/HTTPS.

## Підготовка

```bash
git clone https://github.com/Natl1x/vofknuht-schedule.git
cd vofknuht-schedule
cp .env.production.example .env
python3 -c 'import secrets; print(secrets.token_hex(32))'
```

У `.env` вставте випадковий `SECRET_KEY`, власний `INITIAL_ADMIN_EMAIL` і довгий унікальний `INITIAL_ADMIN_PASSWORD`. Залиште `SEED_DEMO_DATA=0`. Для прямого HTTP-тесту встановіть `SESSION_COOKIE_SECURE=0`; для HTTPS використовуйте `1`. Не зберігайте `.env` у Git і не публікуйте пароль. Значення початкового адміністратора застосовуються лише до порожньої БД.

```bash
docker compose up -d --build
docker compose ps
curl -f http://127.0.0.1:8080/health
```

Compose запускає Nginx на `HTTP_PORT` (типово 8080), Gunicorn/Flask та named volumes для бази й резервних копій. Для публічного домену поставте перед портом 8080 HTTPS reverse proxy з дійсним TLS-сертифікатом, відкрийте 80/443 і закрийте прямий доступ до 8080 з інтернету. Проксі має передавати `Host` і `X-Forwarded-Proto`. Перевірте `https://ВАШ-ДОМЕН/health`, вибір групи, вхід адміністратора, створення й публікацію тестової пари, CSV і календар.

## Обслуговування

```bash
docker compose logs --tail=100 web
docker compose exec web python scripts/backup_db.py
docker compose --profile backup up -d
```

Профіль `backup` робить щоденну узгоджену копію SQLite у `schedule_backups`; `BACKUP_KEEP` задає кількість збережених копій. Для відновлення зупиніть сервіси, що користуються БД, та виконайте інструкцію в [README](../README.md#контейнери--лабораторна-робота-8). Оновлення коду: `git pull`, потім `docker compose up -d --build`; перед оновленням створіть копію БД.

## Перевірки перед публікацією

- `SEED_DEMO_DATA=0`, секретний ключ і пароль не збігаються з прикладами;
- HTTPS працює, cookie має `Secure`, доступ до порту застосунку обмежений;
- адміністративні сторінки вимагають входу, а викладач не може змінювати чужі заняття;
- резервне копіювання виконується, відновлення перевірене на копії;
- `docker compose ps` показує здорові `web` і `nginx`.

HTML-форми використовують токен CSRF, який перевіряється сервером. Демонстраційний режим з `.env.example` призначений лише для локального запуску.
