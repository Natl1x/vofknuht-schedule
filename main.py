"""Вебзастосунок для перегляду та адміністрування розкладу ВоФК НУХТ."""

import csv
import hmac
import os
import secrets
import sqlite3
import subprocess
from datetime import UTC, date, datetime, time, timedelta
from functools import wraps
from io import StringIO
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from flask import (
    Flask,
    Response,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from api import TIMES, api
from api import error as api_error
from lesson_fields import LESSON_TYPES, SUBGROUPS, split_subject_name
from models import get_db, init_app
from schedule_dates import requested_week, visible_week_start
from schedule_service import effective_entry_ids, group_slot_conflict, overlapping_period, resource_conflict

app = Flask(__name__)
production_mode = os.environ.get("SEED_DEMO_DATA", "1") == "0"
if production_mode and (
    len(os.environ.get("SECRET_KEY", "")) < 32
    or "@" not in os.environ.get("INITIAL_ADMIN_EMAIL", "")
    or len(os.environ.get("INITIAL_ADMIN_PASSWORD", "")) < 12
):
    raise RuntimeError(
        "Production requires SECRET_KEY (32+ chars), INITIAL_ADMIN_EMAIL "
        "and INITIAL_ADMIN_PASSWORD (12+ chars)"
    )
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "change-this-demo-secret-before-production"),
    DATABASE=os.environ.get(
        "DATABASE_PATH", str(Path(app.root_path) / "instance" / "schedule.db")
    ),
    UPLOAD_FOLDER=os.environ.get(
        "UPLOAD_FOLDER", str(Path(app.root_path) / "instance" / "uploads")
    ),
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
    SEED_DEMO_DATA=not production_mode,
    INITIAL_ADMIN_EMAIL=os.environ.get("INITIAL_ADMIN_EMAIL", ""),
    INITIAL_ADMIN_PASSWORD=os.environ.get("INITIAL_ADMIN_PASSWORD", ""),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "0") == "1",
    CSRF_PROTECTION=True,
)
app.register_blueprint(api)
init_app(app)
Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

DAYS = {1: "Понеділок", 2: "Вівторок", 3: "Середа", 4: "Четвер", 5: "П’ятниця"}
NAVIGATION = (("schedule", "Розклад"), ("feedback", "Відгуки"))


@app.before_request
def load_logged_in_user():
    if (
        app.config["CSRF_PROTECTION"]
        and request.method == "POST"
        and not request.path.startswith("/api/")
    ):
        # API clients send JSON; browser forms carry a per-session CSRF token.
        supplied = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not hmac.compare_digest(supplied, expected):
            abort(
                400,
                description="Недійсний токен форми. Оновіть сторінку й повторіть дію.",
            )
    if request.endpoint == "health":
        g.user = None
        return
    user_id = session.get("user_id")
    g.user = (
        get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if user_id
        else None
    )


@app.context_processor
def shared_context():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return {
        "navigation": NAVIGATION,
        "days": DAYS,
        "lesson_types": LESSON_TYPES,
        "subgroups": SUBGROUPS,
        "csrf_token": session["csrf_token"],
    }


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Увійдіть, щоб продовжити.", "error")
                return redirect(url_for("login", next=request.path))
            if g.user["role"] != role:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def safe_next_path(value):
    """Accept only a local path for the post-login redirect."""
    decoded = unquote(value or "")
    parsed = urlsplit(value or "")
    if (
        not decoded.startswith("/")
        or decoded.startswith("//")
        or "\\" in decoded
        or any(character in decoded for character in "\r\n")
        or parsed.scheme
        or parsed.netloc
    ):
        return None
    return value


def schedule_query(where="", params=()):
    return (
        get_db()
        .execute(
            """SELECT e.*, gr.name AS group_name, s.name AS subject_name, u.full_name AS teacher_name,
                  c.name AS classroom_name, lc.body AS comment
           FROM schedule_entries e JOIN groups gr ON gr.id = e.group_id
           JOIN subjects s ON s.id = e.subject_id JOIN users u ON u.id = e.teacher_id
           JOIN classrooms c ON c.id = e.classroom_id
           LEFT JOIN lesson_comments lc ON lc.schedule_entry_id = e.id AND lc.teacher_id = e.teacher_id """
            + where
            + " ORDER BY e.day_of_week, e.pair_number, e.subgroup",
            params,
        )
        .fetchall()
    )


def schedule_for_group_week(group_id, week_start):
    ids = effective_entry_ids(get_db(), group_id, week_start)
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    return schedule_query(f"WHERE e.id IN ({placeholders})", ids)


@app.route("/")
def home():
    """Головний маршрут веде безпосередньо до вибору розкладу."""
    return redirect(url_for("schedule"))


@app.route("/schedule")
def schedule():
    groups = get_db().execute("SELECT * FROM groups ORDER BY name").fetchall()
    group_id = request.args.get("group", type=int)
    if group_id and not any(group["id"] == group_id for group in groups):
        group_id = None
    search = request.args.get("q", "").strip()[:80]
    selected_day = request.args.get("day", type=int)
    if selected_day not in DAYS:
        selected_day = None
    week_start = requested_week(request.args.get("week"))
    entries = schedule_for_group_week(group_id, week_start) if group_id else []
    if search:
        needle = search.casefold()
        entries = [
            entry
            for entry in entries
            if any(
                needle in str(entry[key] or "").casefold()
                for key in ("subject_name", "teacher_name", "classroom_name", "comment")
            )
        ]
    schedule_days = []
    if group_id:
        for day_number, day_name in DAYS.items():
            if selected_day and day_number != selected_day:
                continue
            day_entries = [
                entry for entry in entries if entry["day_of_week"] == day_number
            ]
            schedule_days.append(
                {
                    "name": day_name,
                    "date": week_start + timedelta(days=day_number - 1),
                    "entries": day_entries,
                }
            )
    return render_template(
        "schedule.html",
        entries=entries,
        schedule_days=schedule_days,
        groups=groups,
        selected_group=group_id,
        selected_day=selected_day,
        search=search,
        week_start=week_start,
        week_end=week_start + timedelta(days=4),
        previous_week=week_start - timedelta(days=7),
        next_week=week_start + timedelta(days=7),
        today=date.today(),
    )


def ical_escape(value):
    """Екранує текст відповідно до формату iCalendar."""
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def csv_safe(value):
    """Prevent spreadsheet software from interpreting exported text as a formula."""
    text = str(value or "")
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def recognize_schedule_photo(image_path):
    """Повертає текст із фото через локальний Tesseract, якщо він доступний."""
    default_tessdata_dir = Path(app.root_path) / "instance" / "tessdata"
    trained_data_dir = Path(os.environ.get("TESSDATA_DIR", str(default_tessdata_dir)))
    command = ["tesseract", str(image_path), "stdout"]
    if trained_data_dir.is_dir():
        command.extend(("--tessdata-dir", str(trained_data_dir)))
    command.extend(("-l", "ukr", "--psm", "6"))
    try:
        result = subprocess.run(
            command, check=True, capture_output=True, text=True, timeout=45
        )
        return result.stdout.strip()
    except (
        FileNotFoundError,
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
    ):
        return ""


@app.route("/schedule/<int:group_id>/calendar.ics")
def calendar_export(group_id):
    """Віддає опублікований розклад групи як файл для календарних застосунків."""
    group = (
        get_db().execute("SELECT * FROM groups WHERE id = ?", (group_id,)).fetchone()
    )
    if group is None:
        abort(404)
    monday = requested_week(request.args.get("week"))
    entries = schedule_for_group_week(group_id, monday)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//VoFK NUHT//Schedule//UK",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:" + ical_escape("Розклад " + group["name"]),
    ]
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    for entry in entries:
        lesson_date = monday + timedelta(days=entry["day_of_week"] - 1)
        starts = datetime.combine(
            lesson_date, time.fromisoformat(entry["starts_at"])
        ).strftime("%Y%m%dT%H%M%S")
        ends = datetime.combine(
            lesson_date, time.fromisoformat(entry["ends_at"])
        ).strftime("%Y%m%dT%H%M%S")
        description = (
            f"Викладач: {entry['teacher_name']}\nАудиторія: {entry['classroom_name']}"
        )
        if entry["comment"]:
            description += f"\nКоментар: {entry['comment']}"
        description += f"\nГрупа: {group['name']}\n{SUBGROUPS[entry['subgroup']]}"
        if entry["lesson_type"]:
            description += f"\nТип заняття: {LESSON_TYPES[entry['lesson_type']]}"
        lines.extend(
            (
                "BEGIN:VEVENT",
                f"UID:vofknuht-{entry['id']}-{lesson_date.isoformat()}@schedule.local",
                f"DTSTAMP:{stamp}",
                f"DTSTART;TZID=Europe/Kyiv:{starts}",
                f"DTEND;TZID=Europe/Kyiv:{ends}",
                f"SUMMARY:{ical_escape(entry['subject_name'])}",
                f"LOCATION:{ical_escape(entry['classroom_name'])}",
                f"DESCRIPTION:{ical_escape(description)}",
                "END:VEVENT",
            )
        )
    lines.append("END:VCALENDAR")
    return Response(
        "\r\n".join(lines) + "\r\n",
        mimetype="text/calendar",
        headers={
            "Content-Disposition": f'attachment; filename="schedule-{group_id}.ics"'
        },
    )


@app.get("/schedule/<int:group_id>/export.csv")
def csv_export(group_id):
    """Download the published weekly timetable as a UTF-8 CSV file."""
    group = get_db().execute(
        "SELECT name FROM groups WHERE id = ?", (group_id,)
    ).fetchone()
    if group is None:
        abort(404)
    monday = requested_week(request.args.get("week"))
    entries = schedule_for_group_week(group_id, monday)
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        (
            "Дата", "День", "Пара", "Час", "Предмет", "Тип",
            "Підгрупа", "Викладач", "Аудиторія", "Коментар",
        )
    )
    for entry in entries:
        writer.writerow(
            (
                (monday + timedelta(days=entry["day_of_week"] - 1)).isoformat(),
                DAYS[entry["day_of_week"]],
                entry["pair_number"],
                f"{entry['starts_at']}–{entry['ends_at']}",
                csv_safe(entry["subject_name"]),
                LESSON_TYPES[entry["lesson_type"]],
                SUBGROUPS[entry["subgroup"]],
                csv_safe(entry["teacher_name"]),
                csv_safe(entry["classroom_name"]),
                csv_safe(entry["comment"]),
            )
        )
    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="schedule-{group_id}.csv"'
        },
    )


@app.route("/feedback", methods=("GET", "POST"))
def feedback():
    if request.method == "POST":
        name, email, message = (
            request.form.get(key, "").strip() for key in ("name", "email", "message")
        )
        if (
            len(name) < 2
            or len(name) > 100
            or "@" not in email
            or len(email) > 254
            or not message
            or len(message) > 5000
        ):
            flash("Перевірте ім’я, email і довжину повідомлення.", "error")
        else:
            db = get_db()
            db.execute(
                "INSERT INTO feedback (name, email, message) VALUES (?, ?, ?)",
                (name, email, message),
            )
            db.commit()
            flash("Дякуємо! Відгук збережено.", "success")
            return redirect(url_for("feedback"))
    return render_template(
        "feedback.html",
        feedbacks=get_db()
        .execute("SELECT * FROM feedback ORDER BY created_at DESC")
        .fetchall(),
    )


@app.route("/login", methods=("GET", "POST"))
def login():
    if request.method == "POST":
        user = (
            get_db()
            .execute(
                "SELECT * FROM users WHERE email = ?",
                (request.form.get("email", "").strip().lower(),),
            )
            .fetchone()
        )
        if user and check_password_hash(
            user["password_hash"], request.form.get("password", "")
        ):
            session.clear()
            session["user_id"] = user["id"]
            return redirect(
                safe_next_path(request.args.get("next"))
                or (
                    url_for("admin")
                    if user["role"] == "admin"
                    else url_for("teacher_dashboard")
                )
            )
        flash("Невірний email або пароль.", "error")
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    flash("Ви вийшли з облікового запису.", "success")
    return redirect(url_for("schedule"))


@app.route("/teacher")
@role_required("teacher")
def teacher_dashboard():
    week_start = requested_week(request.args.get("week"))
    db = get_db()
    ids = [
        entry_id
        for group in db.execute("SELECT id FROM groups")
        for entry_id in effective_entry_ids(db, group["id"], week_start, published_only=False)
    ]
    lessons = (
        schedule_query(
            f"WHERE e.teacher_id = ? AND e.id IN ({','.join('?' for _ in ids)})",
            (g.user["id"], *ids),
        ) if ids else []
    )
    return render_template(
        "teacher_dashboard.html",
        lessons=lessons,
        week_start=week_start,
        week_end=week_start + timedelta(days=4),
        previous_week=week_start - timedelta(days=7),
        next_week=week_start + timedelta(days=7),
    )


@app.post("/teacher/lessons/<int:lesson_id>/comment")
@role_required("teacher")
def save_comment(lesson_id):
    body = request.form.get("body", "").strip()
    lesson = (
        get_db()
        .execute(
            "SELECT id FROM schedule_entries WHERE id = ? AND teacher_id = ?",
            (lesson_id, g.user["id"]),
        )
        .fetchone()
    )
    if lesson is None:
        abort(403)
    if not body:
        flash("Коментар не може бути порожнім.", "error")
    else:
        db = get_db()
        db.execute(
            """INSERT INTO lesson_comments (schedule_entry_id, teacher_id, body) VALUES (?, ?, ?)
            ON CONFLICT(schedule_entry_id, teacher_id) DO UPDATE SET body = excluded.body, updated_at = CURRENT_TIMESTAMP""",
            (lesson_id, g.user["id"], body),
        )
        db.commit()
        flash("Коментар до пари збережено.", "success")
    return redirect(url_for("teacher_dashboard", week=request.form.get("week")))


@app.post("/teacher/lessons/<int:lesson_id>/comment/delete")
@role_required("teacher")
def delete_comment(lesson_id):
    db = get_db()
    db.execute(
        "DELETE FROM lesson_comments WHERE schedule_entry_id = ? AND teacher_id = ?",
        (lesson_id, g.user["id"]),
    )
    db.commit()
    flash("Коментар видалено.", "success")
    return redirect(url_for("teacher_dashboard", week=request.form.get("week")))


@app.route("/admin")
@role_required("admin")
def admin():
    db = get_db()
    counts = {
        name: db.execute(f"SELECT COUNT(*) AS count FROM {name}").fetchone()["count"]
        for name in (
            "groups",
            "subjects",
            "classrooms",
            "schedule_entries",
            "feedback",
        )
    }
    counts["teachers"] = db.execute("SELECT count(*) FROM users WHERE role = 'teacher'").fetchone()[0]
    return render_template("admin.html", counts=counts)


@app.route("/admin/teachers", methods=("GET", "POST"))
@role_required("admin")
def admin_teachers():
    if request.method == "POST":
        name, email, password = (
            request.form.get(key, "").strip()
            for key in ("full_name", "email", "password")
        )
        role = request.form.get("role", "teacher")
        if not name or not email or len(password) < 6 or role not in {"teacher", "admin"}:
            flash("Вкажіть ім’я, email, роль і пароль щонайменше з 6 символів.", "error")
        else:
            try:
                db = get_db()
                db.execute(
                    "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                    (name, email.lower(), generate_password_hash(password), role),
                )
                db.commit()
                flash("Акаунт адміністратора створено." if role == "admin" else "Акаунт викладача створено.", "success")
            except sqlite3.IntegrityError:
                flash("Такий email уже зареєстровано.", "error")
        return redirect(url_for("admin_teachers"))
    return render_template(
        "admin_teachers.html",
        teachers=get_db()
        .execute("SELECT * FROM users ORDER BY role, full_name")
        .fetchall(),
    )


@app.post("/admin/teachers/<int:user_id>/delete")
@role_required("admin")
def delete_teacher(user_id):
    try:
        db = get_db()
        db.execute("DELETE FROM users WHERE id = ? AND role = 'teacher'", (user_id,))
        db.commit()
        flash("Викладача видалено.", "success")
    except sqlite3.IntegrityError:
        flash("Не можна видалити викладача, закріпленого за парами.", "error")
    return redirect(url_for("admin_teachers"))


@app.route("/admin/catalog/<kind>", methods=("GET", "POST"))
@role_required("admin")
def admin_catalog(kind):
    titles = {"groups": "Групи", "subjects": "Предмети", "classrooms": "Аудиторії"}
    if kind not in titles:
        abort(404)
    if request.method == "POST":
        name, course = (
            request.form.get("name", "").strip(),
            request.form.get("course", type=int),
        )
        if kind == "subjects":
            name, _, _ = split_subject_name(name)
            if any(
                row["name"].casefold() == name.casefold()
                for row in get_db().execute("SELECT name FROM subjects")
            ):
                flash(
                    "Ця дисципліна вже є. Тип заняття та підгрупу оберіть у розкладі.",
                    "error",
                )
                return redirect(url_for("admin_catalog", kind=kind))
        if not name or (kind == "groups" and course not in (1, 2, 3, 4)):
            flash("Перевірте введені дані.", "error")
        else:
            try:
                db = get_db()
                if kind == "groups":
                    db.execute(
                        "INSERT INTO groups (name, course) VALUES (?, ?)",
                        (name, course),
                    )
                else:
                    db.execute(f"INSERT INTO {kind} (name) VALUES (?)", (name,))
                db.commit()
                flash("Запис додано.", "success")
            except sqlite3.IntegrityError:
                flash("Такий запис уже існує.", "error")
        return redirect(url_for("admin_catalog", kind=kind))
    return render_template(
        "admin_catalog.html",
        kind=kind,
        title=titles[kind],
        rows=get_db().execute(f"SELECT * FROM {kind} ORDER BY name").fetchall(),
    )


@app.post("/admin/catalog/<kind>/<int:row_id>/delete")
@role_required("admin")
def delete_catalog(kind, row_id):
    if kind not in {"groups", "subjects", "classrooms"}:
        abort(404)
    try:
        db = get_db()
        db.execute(f"DELETE FROM {kind} WHERE id = ?", (row_id,))
        db.commit()
        flash("Запис видалено.", "success")
    except sqlite3.IntegrityError:
        flash("Не можна видалити запис, який використовується в розкладі.", "error")
    return redirect(url_for("admin_catalog", kind=kind))


@app.route("/admin/schedule", methods=("GET", "POST"))
@app.route("/admin/schedule/<int:entry_id>", methods=("GET", "POST"))
@role_required("admin")
def admin_schedule(entry_id=None):
    db = get_db()
    entry = (
        db.execute(
            "SELECT * FROM schedule_entries WHERE id = ? AND period_id IS NULL", (entry_id,)
        ).fetchone()
        if entry_id
        else None
    )
    if entry_id and entry is None:
        abort(404)
    copy_id = request.args.get("copy", type=int) if entry_id is None else None
    copied_entry = (
        db.execute("SELECT * FROM schedule_entries WHERE id = ? AND period_id IS NULL", (copy_id,)).fetchone()
        if copy_id
        else None
    )
    if copy_id and copied_entry is None:
        abort(404)
    if request.method == "POST":
        values = tuple(
            request.form.get(key, type=int)
            for key in (
                "group_id",
                "subject_id",
                "teacher_id",
                "classroom_id",
                "day_of_week",
                "pair_number",
            )
        )
        lesson_type = request.form.get("lesson_type", "")
        subgroup = request.form.get("subgroup", "")
        try:
            if lesson_type not in LESSON_TYPES or subgroup not in SUBGROUPS:
                raise ValueError("Оберіть коректний тип заняття та підгрупу.")
            if group_slot_conflict(db, values[0], values[4], values[5], subgroup, exclude_id=entry_id):
                raise ValueError("Конфлікт: у цей час уже є пара для всієї групи або цієї підгрупи.")
            payload = (
                values
                + TIMES[values[5]]
                + (1 if request.form.get("is_published") else 0, lesson_type, subgroup)
            )
            if entry:
                db.execute(
                    "UPDATE schedule_entries SET group_id=?, subject_id=?, teacher_id=?, classroom_id=?, day_of_week=?, pair_number=?, starts_at=?, ends_at=?, is_published=?, lesson_type=?, subgroup=? WHERE id=?",
                    payload + (entry_id,),
                )
            else:
                db.execute(
                    "INSERT INTO schedule_entries (group_id, subject_id, teacher_id, classroom_id, day_of_week, pair_number, starts_at, ends_at, is_published, lesson_type, subgroup) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    payload,
                )
            db.commit()
            flash("Пару збережено.", "success")
            return redirect(url_for("admin_schedule"))
        except ValueError as error:
            flash(str(error), "error")
        except (sqlite3.IntegrityError, KeyError, TypeError):
            flash(
                "Конфлікт або некоректні дані: група, викладач чи аудиторія вже зайняті.",
                "error",
            )
    data = {
        "groups": db.execute("SELECT * FROM groups ORDER BY name").fetchall(),
        "subjects": db.execute("SELECT * FROM subjects ORDER BY name").fetchall(),
        "teachers": db.execute(
            "SELECT * FROM users WHERE role = 'teacher' ORDER BY full_name"
        ).fetchall(),
        "classrooms": db.execute("SELECT * FROM classrooms ORDER BY name").fetchall(),
    }
    return render_template(
        "admin_schedule.html",
        entries=schedule_query("WHERE e.period_id IS NULL"),
        entry=entry,
        form_entry=entry or copied_entry,
        is_copy=copied_entry is not None,
        **data,
    )


def grid_cell_values(form):
    """Read all non-empty cells of the weekly table without writing to the DB."""
    cells = {}
    for day_number in DAYS:
        for pair_number in TIMES:
            for fixed_subgroup in SUBGROUPS:
                prefix = f"cell_{day_number}_{pair_number}_" + (f"sub{fixed_subgroup}_" if fixed_subgroup else "")
                raw_subject = form.get(prefix + "subject_id", "")
                if not raw_subject:
                    continue
                subgroup = fixed_subgroup or form.get(prefix + "subgroup", "")
                cells[(day_number, pair_number, subgroup)] = {
                    "subject_id": form.get(prefix + "subject_id", type=int),
                    "teacher_id": form.get(prefix + "teacher_id", type=int),
                    "classroom_id": form.get(prefix + "classroom_id", type=int),
                    "lesson_type": form.get(prefix + "lesson_type", ""),
                    "subgroup": subgroup,
                    "is_published": int(prefix + "is_published" in form),
                }
    return cells


def grid_error(db, group_id, starts_on, ends_on, period_id, cells):
    """Return the first problem with a period or its filled cells."""
    if db.execute("SELECT 1 FROM groups WHERE id = ?", (group_id,)).fetchone() is None:
        return "Оберіть навчальну групу."
    try:
        start, end = date.fromisoformat(starts_on), date.fromisoformat(ends_on)
    except (TypeError, ValueError):
        return "Оберіть коректні дати початку й завершення."
    if start > end or (end - start).days > 366:
        return "Кінець періоду має бути після початку; максимум — один рік."
    if overlapping_period(db, group_id, starts_on, ends_on, period_id):
        return "Для групи вже існує період із перетином дат. Відредагуйте його або змініть дати."
    if not cells:
        return "Заповніть хоча б одну клітинку таблиці."
    for (day_number, pair_number, subgroup), cell in cells.items():
        slot = [item for (day, pair, _), item in cells.items() if day == day_number and pair == pair_number]
        if subgroup == "" and len(slot) > 1:
            return f"{DAYS[day_number]}, {pair_number} пара: оберіть заняття для всієї групи або для підгруп."
        if len(slot) > 1 and any(
            other is not cell and (other["teacher_id"] == cell["teacher_id"] or other["classroom_id"] == cell["classroom_id"])
            for other in slot
        ):
            return f"{DAYS[day_number]}, {pair_number} пара: підгрупам потрібні різні викладачі й аудиторії."
        if cell["lesson_type"] not in LESSON_TYPES or cell["subgroup"] not in SUBGROUPS:
            return f"{DAYS[day_number]}, {pair_number} пара: перевірте тип і підгрупу."
        for table, key, extra in (
            ("subjects", "subject_id", ""),
            ("users", "teacher_id", " AND role = 'teacher'"),
            ("classrooms", "classroom_id", ""),
        ):
            if db.execute(f"SELECT 1 FROM {table} WHERE id = ?" + extra, (cell[key],)).fetchone() is None:
                return f"{DAYS[day_number]}, {pair_number} пара: оберіть предмет, викладача й аудиторію."
        replaced = {key[2] for key in cells if key[:2] == (day_number, pair_number)}
        for base in db.execute(
            """SELECT subgroup, teacher_id, classroom_id FROM schedule_entries
               WHERE group_id=? AND day_of_week=? AND pair_number=? AND period_id IS NULL""",
            (group_id, day_number, pair_number),
        ):
            if "" in replaced or base["subgroup"] == "" or base["subgroup"] in replaced:
                continue
            if base["teacher_id"] == cell["teacher_id"] or base["classroom_id"] == cell["classroom_id"]:
                return f"{DAYS[day_number]}, {pair_number} пара: викладач або аудиторія зайняті іншою підгрупою."
        first_date = start + timedelta(days=(day_number - 1 - start.weekday()) % 7)
        current_date = first_date
        while current_date <= end:
            conflict = resource_conflict(
                db, group_id, current_date, pair_number,
                cell["teacher_id"], cell["classroom_id"],
            )
            if conflict:
                return (
                    f"{current_date.strftime('%d.%m.%Y')}, {pair_number} пара: "
                    f"викладач або аудиторія зайняті в групі {conflict['group_name']}."
                )
            current_date += timedelta(days=7)
    return None


@app.route("/admin/schedule/grid", methods=("GET", "POST"))
@role_required("admin")
def admin_schedule_grid():
    """Create or edit a dated weekly overlay using a day-by-pair table."""
    db = get_db()
    groups = db.execute("SELECT * FROM groups ORDER BY name").fetchall()
    period_id = request.values.get("period", type=int)
    period = db.execute("SELECT * FROM schedule_periods WHERE id = ?", (period_id,)).fetchone() if period_id else None
    if period_id and period is None:
        abort(404)
    group_id = (
        request.form.get("group_id", type=int)
        if request.method == "POST"
        else (period["group_id"] if period else request.args.get("group", type=int))
    )
    if not group_id and groups:
        group_id = groups[0]["id"]
    monday = visible_week_start()
    starts_on = request.form.get("starts_on") if request.method == "POST" else (
        period["starts_on"] if period else monday.isoformat()
    )
    ends_on = request.form.get("ends_on") if request.method == "POST" else (
        period["ends_on"] if period else (monday + timedelta(days=27)).isoformat()
    )
    if request.method == "POST":
        if period and group_id != period["group_id"]:
            issue = "Не можна змінити групу вже створеного періоду."
        else:
            cells = grid_cell_values(request.form)
            issue = grid_error(db, group_id, starts_on, ends_on, period_id, cells)
        if issue:
            flash(issue, "error")
        else:
            try:
                with db:
                    if period:
                        db.execute(
                            "UPDATE schedule_periods SET starts_on = ?, ends_on = ? WHERE id = ?",
                            (starts_on, ends_on, period_id),
                        )
                    else:
                        period_id = db.execute(
                            "INSERT INTO schedule_periods (group_id, starts_on, ends_on) VALUES (?, ?, ?)",
                            (group_id, starts_on, ends_on),
                        ).lastrowid
                    old_cells = {
                        (row["day_of_week"], row["pair_number"], row["subgroup"]): row["id"]
                        for row in db.execute(
                            "SELECT id, day_of_week, pair_number, subgroup FROM schedule_entries WHERE period_id = ?",
                            (period_id,),
                        )
                    }
                    for (day_number, pair_number, subgroup), cell in cells.items():
                        payload = (
                            group_id, cell["subject_id"], cell["teacher_id"], cell["classroom_id"],
                            day_number, pair_number, *TIMES[pair_number],
                            cell["lesson_type"], cell["subgroup"], cell["is_published"],
                        )
                        old_id = old_cells.pop((day_number, pair_number, subgroup), None)
                        if old_id:
                            db.execute(
                                """UPDATE schedule_entries SET group_id=?, subject_id=?, teacher_id=?,
                                   classroom_id=?, day_of_week=?, pair_number=?, starts_at=?, ends_at=?,
                                   lesson_type=?, subgroup=?, is_published=? WHERE id=?""",
                                payload + (old_id,),
                            )
                        else:
                            db.execute(
                                """INSERT INTO schedule_entries
                                   (group_id, subject_id, teacher_id, classroom_id, day_of_week,
                                    pair_number, starts_at, ends_at, lesson_type, subgroup, is_published, period_id)
                                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                payload + (period_id,),
                            )
                    for old_id in old_cells.values():
                        db.execute("DELETE FROM schedule_entries WHERE id = ?", (old_id,))
                flash("Таблицю розкладу збережено.", "success")
                return redirect(url_for("admin_schedule_grid", period=period_id))
            except sqlite3.IntegrityError:
                flash("Не вдалося зберегти таблицю: перевірте конфлікти пар і дані.", "error")
        cell_data = {
            (day_number, pair_number, subgroup): {
                key: request.form.get(f"cell_{day_number}_{pair_number}_" + (f"sub{subgroup}_" if subgroup else "") + key, "")
                for key in ("subject_id", "teacher_id", "classroom_id", "lesson_type")
            } | {"subgroup": subgroup, "is_published": f"cell_{day_number}_{pair_number}_" + (f"sub{subgroup}_" if subgroup else "") + "is_published" in request.form}
            for day_number in DAYS for pair_number in TIMES for subgroup in SUBGROUPS if request.form.get(
                f"cell_{day_number}_{pair_number}_" + (f"sub{subgroup}_" if subgroup else "") + "subject_id"
            )
        }
    else:
        cell_data = {
            (row["day_of_week"], row["pair_number"], row["subgroup"]): dict(row)
            for row in db.execute("SELECT * FROM schedule_entries WHERE period_id = ?", (period_id,))
        } if period else {}
    periods = db.execute(
        "SELECT * FROM schedule_periods WHERE group_id = ? ORDER BY starts_on DESC", (group_id,)
    ).fetchall() if group_id else []
    return render_template(
        "admin_schedule_grid.html", groups=groups, group_id=group_id,
        starts_on=starts_on, ends_on=ends_on, period=period,
        periods=periods, cell_data=cell_data, pair_times=TIMES,
        subjects=db.execute("SELECT * FROM subjects ORDER BY name").fetchall(),
        teachers=db.execute("SELECT * FROM users WHERE role='teacher' ORDER BY full_name").fetchall(),
        classrooms=db.execute("SELECT * FROM classrooms ORDER BY name").fetchall(),
    )


@app.post("/admin/schedule/grid/<int:period_id>/delete")
@role_required("admin")
def delete_schedule_period(period_id):
    db = get_db()
    period = db.execute("SELECT group_id FROM schedule_periods WHERE id = ?", (period_id,)).fetchone()
    if period is None:
        abort(404)
    with db:
        db.execute("DELETE FROM schedule_entries WHERE period_id = ?", (period_id,))
        db.execute("DELETE FROM schedule_periods WHERE id = ?", (period_id,))
    flash("Період розкладу видалено; базові пари знову діють.", "success")
    return redirect(url_for("admin_schedule_grid", group=period["group_id"]))


@app.post("/admin/schedule/publication")
@role_required("admin")
def set_group_publication():
    """Publish or hide every lesson belonging to one selected group."""
    group_id = request.form.get("group_id", type=int)
    action = request.form.get("action")
    if action not in {"publish", "hide"} or not group_id:
        flash("Оберіть групу та дію для публікації.", "error")
        return redirect(url_for("admin_schedule"))
    db = get_db()
    group = db.execute("SELECT name FROM groups WHERE id = ?", (group_id,)).fetchone()
    if group is None:
        flash("Групу не знайдено.", "error")
        return redirect(url_for("admin_schedule"))
    published = int(action == "publish")
    changed = db.execute(
        "UPDATE schedule_entries SET is_published = ? WHERE group_id = ? AND is_published != ?",
        (published, group_id, published),
    ).rowcount
    db.commit()
    verb = "опубліковано" if published else "приховано"
    flash(f"Для групи {group['name']} {verb} пар: {changed}.", "success")
    return redirect(url_for("admin_schedule"))


@app.post("/admin/schedule/<int:entry_id>/delete")
@role_required("admin")
def delete_schedule(entry_id):
    db = get_db()
    deleted = db.execute("DELETE FROM schedule_entries WHERE id = ? AND period_id IS NULL", (entry_id,))
    if not deleted.rowcount:
        abort(404)
    db.commit()
    flash("Пару видалено.", "success")
    return redirect(url_for("admin_schedule"))


@app.route("/admin/feedback")
@role_required("admin")
def admin_feedback():
    return render_template(
        "admin_feedback.html",
        feedbacks=get_db()
        .execute("SELECT * FROM feedback ORDER BY created_at DESC")
        .fetchall(),
    )


@app.post("/admin/feedback/<int:feedback_id>/edit")
@role_required("admin")
def edit_feedback(feedback_id):
    message = request.form.get("message", "").strip()
    if not 1 <= len(message) <= 5000:
        flash("Введіть від 1 до 5000 символів.", "error")
    else:
        db = get_db()
        with db:
            if not db.execute("UPDATE feedback SET message=? WHERE id=?", (message, feedback_id)).rowcount:
                abort(404)
        flash("Зміни до відгуку збережено.", "success")
    return redirect(url_for("admin_feedback"))


@app.post("/admin/feedback/<int:feedback_id>/delete")
@role_required("admin")
def delete_feedback(feedback_id):
    db = get_db()
    db.execute("DELETE FROM feedback WHERE id = ?", (feedback_id,))
    db.commit()
    flash("Відгук видалено.", "success")
    return redirect(url_for("admin_feedback"))


@app.route("/admin/import", methods=("GET", "POST"))
@role_required("admin")
def admin_import():
    """Приймає оригінал фото розкладу для наступного етапу розпізнавання."""
    if request.method == "POST":
        image = request.files.get("schedule_photo")
        allowed_extensions = {"png", "jpg", "jpeg", "webp"}
        extension = (
            image.filename.rsplit(".", 1)[-1].lower()
            if image and "." in image.filename
            else ""
        )
        if image is None or not image.filename or extension not in allowed_extensions:
            flash("Оберіть зображення у форматі PNG, JPG або WEBP.", "error")
        else:
            original_name = secure_filename(image.filename)
            stored_name = f"{uuid4().hex}.{extension}"
            image_path = Path(app.config["UPLOAD_FOLDER"]) / stored_name
            image.save(image_path)
            ocr_text = recognize_schedule_photo(image_path)
            db = get_db()
            db.execute(
                "INSERT INTO schedule_imports (original_name, stored_name, ocr_text) VALUES (?, ?, ?)",
                (original_name, stored_name, ocr_text),
            )
            db.commit()
            flash(
                "Фото збережено й текст розпізнано. Перевірте результат перед створенням пар.",
                "success",
            )
        return redirect(url_for("admin_import"))
    imports = (
        get_db()
        .execute("SELECT * FROM schedule_imports ORDER BY created_at DESC")
        .fetchall()
    )
    return render_template("admin_import.html", imports=imports)


@app.errorhandler(403)
def forbidden(_error):
    if request.path.startswith("/api/"):
        return api_error("Недостатньо прав.", 403)
    return render_template(
        "error.html",
        title="Доступ заборонено",
        message="У вас немає прав для цієї сторінки.",
    ), 403


@app.errorhandler(404)
def not_found(_error):
    if request.path.startswith("/api/"):
        return api_error("Маршрут не знайдено.", 404)
    return render_template("404.html"), 404


@app.errorhandler(405)
def method_not_allowed(_error):
    if request.path.startswith("/api/"):
        return api_error("Метод не підтримується.", 405)
    return render_template(
        "error.html", title="Метод не підтримується", message="Спробуйте іншу дію."
    ), 405


@app.errorhandler(500)
def server_error(_error):
    if request.path.startswith("/api/"):
        return api_error("Внутрішня помилка сервера.", 500)
    return render_template(
        "error.html", title="Помилка сервера", message="Спробуйте пізніше."
    ), 500


@app.get("/apidocs/")
def api_docs():
    return render_template("apidocs.html")


@app.get("/openapi.json")
def openapi_spec():
    return Response(
        (Path(app.root_path) / "docs" / "openapi.json").read_text(encoding="utf-8"),
        mimetype="application/json",
    )


@app.get("/health")
def health():
    """Confirm that both Flask and the initialized SQLite database are usable."""
    try:
        get_db().execute("SELECT COUNT(*) FROM groups").fetchone()
    except sqlite3.Error:
        return {"status": "unhealthy", "database": "unavailable"}, 503
    return {"status": "healthy", "database": "connected"}


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
