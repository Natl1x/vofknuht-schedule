"""Find the effective timetable and detect conflicts across dated overrides."""

from datetime import timedelta


def active_period(db, group_id, lesson_date):
    return db.execute(
        """SELECT id FROM schedule_periods
           WHERE group_id = ? AND starts_on <= ? AND ends_on >= ?
           ORDER BY id DESC LIMIT 1""",
        (group_id, lesson_date.isoformat(), lesson_date.isoformat()),
    ).fetchone()


def effective_entry_ids(db, group_id, week_start, *, published_only=True):
    """Overlay filled period cells on the group's default weekly lessons."""
    selected = []
    for day_number in range(1, 6):
        lesson_date = week_start + timedelta(days=day_number - 1)
        rows = db.execute(
            """SELECT id, pair_number, subgroup, is_published FROM schedule_entries
               WHERE group_id = ? AND period_id IS NULL AND day_of_week = ?""",
            (group_id, day_number),
        ).fetchall()
        by_slot = {(row["pair_number"], row["subgroup"]): row for row in rows}
        period = active_period(db, group_id, lesson_date)
        if period:
            overrides = db.execute(
                """SELECT id, pair_number, subgroup, is_published FROM schedule_entries
                   WHERE period_id = ? AND day_of_week = ?""",
                (period["id"], day_number),
            ).fetchall()
            for row in overrides:
                pair, subgroup = row["pair_number"], row["subgroup"]
                if not subgroup:
                    by_slot = {key: value for key, value in by_slot.items() if key[0] != pair}
                else:
                    by_slot.pop((pair, ""), None)
                by_slot[(pair, subgroup)] = row
        selected.extend(
            row["id"]
            for _, row in sorted(by_slot.items())
            if not published_only or row["is_published"]
        )
    return selected


def overlapping_period(db, group_id, starts_on, ends_on, exclude_id=None):
    return db.execute(
        """SELECT id FROM schedule_periods WHERE group_id = ?
           AND starts_on <= ? AND ends_on >= ? AND (? IS NULL OR id != ?)
           LIMIT 1""",
        (group_id, ends_on, starts_on, exclude_id, exclude_id),
    ).fetchone()


def group_slot_conflict(db, group_id, day, pair, subgroup, *, period_id=None, exclude_id=None):
    """A whole-group lesson cannot share a slot with subgroup lessons."""
    return db.execute(
        """SELECT id FROM schedule_entries WHERE group_id=? AND day_of_week=? AND pair_number=?
           AND period_id IS ? AND (? IS NULL OR id != ?)
           AND (subgroup=? OR subgroup='' OR ?='') LIMIT 1""",
        (group_id, day, pair, period_id, exclude_id, exclude_id, subgroup, subgroup),
    ).fetchone()


def resource_conflict(db, group_id, lesson_date, pair_number, teacher_id, classroom_id):
    """Return an effective lesson in another group using this teacher or room."""
    day = lesson_date.isoformat()
    return db.execute(
        """SELECT e.id, gr.name AS group_name FROM schedule_entries e
           JOIN groups gr ON gr.id = e.group_id
           WHERE e.group_id != ? AND e.day_of_week = ? AND e.pair_number = ?
             AND (e.teacher_id = ? OR e.classroom_id = ?)
             AND (
                (e.period_id IS NOT NULL AND EXISTS (
                    SELECT 1 FROM schedule_periods p WHERE p.id = e.period_id
                      AND p.starts_on <= ? AND p.ends_on >= ?
                ))
                OR (e.period_id IS NULL AND NOT EXISTS (
                    SELECT 1 FROM schedule_entries replacement
                    JOIN schedule_periods p ON p.id = replacement.period_id
                    WHERE replacement.group_id = e.group_id
                      AND replacement.day_of_week = e.day_of_week
                      AND replacement.pair_number = e.pair_number
                      AND (replacement.subgroup = e.subgroup OR replacement.subgroup = '' OR e.subgroup = '')
                      AND p.starts_on <= ? AND p.ends_on >= ?
                ))
             )
           LIMIT 1""",
        (
            group_id, lesson_date.weekday() + 1, pair_number,
            teacher_id, classroom_id, day, day, day, day,
        ),
    ).fetchone()
